"""Scambi tra amici: scambi possibili, proposte, controproposte e accordo.

Come funziona una proposta:
- chi propone sceglie le carte che dà, quelle che vorrebbe ricevere e un eventuale conguaglio
  in euro; tocca all'altro rispondere: accettare, rifiutare o fare una controproposta (che
  cambia carte e conguaglio e ripassa la palla). Chi aspetta la risposta può annullare.
- le carte si indicano come (carta, lingua, condizione facoltativa, quantità). Quelle che dai
  devono essere nel tuo portafoglio già quando proponi; quelle dell'altro si controllano
  quando è lui ad accettare. Le copie gradate (slab) non si scambiano da qui.
- all'accordo il portafoglio di tutti e due si aggiorna da solo: le carte date diventano una
  vendita (piattaforma "scambio"), quelle ricevute un acquisto nuovo, con la stessa condizione
  della copia che arriva.

Prezzi all'accordo: ogni carta vale il prezzo di mercato del giorno. Per ognuno dei due:
- le carte ricevute entrano nel portafoglio al loro valore di oggi, quindi senza guadagno né
  perdita latente per il solo fatto di averle ricevute;
- le carte date sono una vendita che incassa il valore delle carte ricevute meno il conguaglio
  pagato (o più quello ricevuto): è lì che si vede se lo scambio è andato bene o male;
divisi tra le carte in proporzione al loro valore. Il risultato (realizzato + latente) è così
valore ricevuto - costo delle carte date - conguaglio pagato, qualunque sia lo scambio. Se il
conguaglio pagato supera il valore ricevuto la vendita non può incassare meno di zero: la
parte che manca si aggiunge al costo delle carte ricevute, e la perdita resta.
Se non si conosce il prezzo di ciò che si riceve, lo scambio vale come alla pari: il valore
delle carte date più il conguaglio pagato. Se non si conosce nessuno dei due prezzi, le carte
date escono al loro costo (nessun guadagno né perdita) e le ricevute prendono quel costo.

L'app non gestisce pagamenti né spedizioni: registra solo l'accordo e lo storico.
"""

from collections import defaultdict
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.api.accesso import utente_corrente
from app.api.amicizie import PersonaAmica, _persona
from app.api.carte import get_db
from app.api.fiera import Doppione, _cercati, _doppioni
from app.api.portafoglio import _prezzi_di_riferimento, controlla_lingua_della_carta
from app.api.profili import Contesto
from app.db.modelli import (
    STATI_SCAMBIO_APERTI,
    Carta,
    CartaScambio,
    EventoScambio,
    PosizionePortafoglio,
    Scambio,
    Utente,
    Vendita,
)
from app.domain.regole import regole
from app.inviti import ci_sono_blocchi, sono_amici
from app.nome_utente import normalizza
from app.notifiche.amici import avvisa, nome_di
from app.notifiche.push import InviaPush, get_invia_push
from app.portafoglio.calcolo import CONDIZIONE_IPOTIZZATA, condizione_foil

router = APIRouter(prefix="/api/scambi", tags=["scambi"])

MAX_CARTE_PER_PARTE = 20
MAX_COPIE_PER_VOCE = 50
MAX_CONGUAGLIO = Decimal("100000")
# Proposte aperte tra le stesse due persone: oltre è spam.
MAX_APERTI_PER_COPPIA = 5
CENT = Decimal("0.01")
NON_TROVATO = "Scambio non trovato."


# ---------- dati in ingresso ----------


class VoceProposta(BaseModel):
    carta_id: int
    lingua: str = Field(max_length=10)
    condizione: str | None = Field(default=None, max_length=10)  # None = qualsiasi
    foil: bool = False
    quantita: int = Field(default=1, ge=1, le=MAX_COPIE_PER_VOCE)

    @field_validator("condizione")
    @classmethod
    def _condizione(cls, condizione: str | None) -> str | None:
        if condizione is not None and condizione not in {
            c.codice for c in regole().condizioni if c.attiva
        }:
            raise ValueError(f"Condizione non riconosciuta: {condizione}.")
        return condizione


class DatiProposta(BaseModel):
    do: list[VoceProposta] = Field(default_factory=list, max_length=MAX_CARTE_PER_PARTE)
    ricevo: list[VoceProposta] = Field(default_factory=list, max_length=MAX_CARTE_PER_PARTE)
    # Dal punto di vista di chi propone: > 0 lo paghi tu, < 0 lo ricevi tu.
    conguaglio: Decimal = Field(
        default=Decimal("0"), ge=-MAX_CONGUAGLIO, le=MAX_CONGUAGLIO, decimal_places=2
    )
    nota: str | None = Field(default=None, max_length=500)

    @field_validator("nota")
    @classmethod
    def _nota(cls, nota: str | None) -> str | None:
        return (nota or "").strip() or None

    @model_validator(mode="after")
    def _qualcosa(self):
        if not self.do and not self.ricevo:
            raise ValueError("Scegli almeno una carta da dare o da ricevere.")
        if not self.do and self.conguaglio <= 0:
            raise ValueError("Se non dai carte, offri almeno un conguaglio.")
        if not self.ricevo and self.conguaglio >= 0:
            raise ValueError("Se non ricevi carte, chiedi almeno un conguaglio.")
        return self


class DatiNuovoScambio(DatiProposta):
    username: str = Field(max_length=40)


# ---------- risposte ----------


class CartaInScambio(BaseModel):
    carta_id: int
    codice: str
    nome: str
    rarita: str | None
    immagine_url: str | None
    set_nome: str
    lingua: str
    condizione: str | None
    foil: bool = False
    quantita: int
    # Prezzo di mercato per copia: di oggi se lo scambio è aperto, del giorno dell'accordo dopo.
    valore_unitario: Decimal | None


class Evento(BaseModel):
    azione: str
    mio: bool
    creato_il: datetime


class VistaScambio(BaseModel):
    id: int
    stato: str
    altro: PersonaAmica
    tocca_a_me: bool
    posso_annullare: bool
    do: list[CartaInScambio]
    ricevo: list[CartaInScambio]
    conguaglio: Decimal  # > 0 lo paghi tu, < 0 lo ricevi tu
    valore_do: Decimal
    valore_ricevo: Decimal
    nota: str | None
    creato_il: datetime
    aggiornato_il: datetime
    concluso_il: datetime | None
    eventi: list[Evento]
    # Cosa manca adesso dal TUO portafoglio per poter concludere (solo per scambi aperti).
    problemi: list[str]


class ElencoScambi(BaseModel):
    da_rispondere: int
    in_corso: list[VistaScambio]
    storico: list[VistaScambio]


class ScambiPossibili(BaseModel):
    altro: PersonaAmica
    suoi_doppioni_visibili: bool
    sua_wishlist_visibile: bool
    # Suoi doppioni che sono nella tua wishlist.
    da_lui: list[Doppione]
    # Tuoi doppioni che sono nella sua wishlist (serve che ti mostri la wishlist).
    da_te: list[Doppione]


# ---------- aiuti ----------


def _amico(db: Session, io: Utente, username: str) -> Utente:
    altro = db.scalar(
        select(Utente).where(Utente.username == normalizza(username), Utente.attivo.is_(True))
    )
    if altro is None or altro.id == io.id or ci_sono_blocchi(db, io.id, altro.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Utente non trovato.")
    if not sono_amici(db, io.id, altro.id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Gli scambi si propongono solo agli amici.")
    return altro


def _altro_di(scambio: Scambio, io: Utente) -> Utente:
    return scambio.destinatario if scambio.proponente_id == io.id else scambio.proponente


def _scambio_mio(db: Session, scambio_id: int, io: Utente) -> Scambio:
    scambio = db.scalar(
        select(Scambio)
        .where(Scambio.id == scambio_id)
        .options(
            joinedload(Scambio.carte).joinedload(CartaScambio.carta).joinedload(Carta.set_carte)
        )
    )
    if scambio is None or io.id not in (scambio.proponente_id, scambio.destinatario_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, NON_TROVATO)
    return scambio


def _aperto(scambio: Scambio) -> None:
    if scambio.stato not in STATI_SCAMBIO_APERTI:
        raise HTTPException(status.HTTP_409_CONFLICT, "Questo scambio è già chiuso.")


def _posizioni_libere(
    db: Session, utente_id: int, carta_id: int, lingua: str, condizione: str | None, foil: bool
) -> list[tuple[PosizionePortafoglio, int]]:
    """Le posizioni con copie rimaste (non gradate) di quella carta e lingua, foil o normali, le
    più vecchie prima; con la condizione indicata, solo quella."""
    query = (
        select(PosizionePortafoglio)
        .where(
            PosizionePortafoglio.utente_id == utente_id,
            PosizionePortafoglio.carta_id == carta_id,
            PosizionePortafoglio.lingua == lingua,
            PosizionePortafoglio.societa_grading.is_(None),
            PosizionePortafoglio.foil.is_(foil),
        )
        .options(joinedload(PosizionePortafoglio.vendite))
        .order_by(PosizionePortafoglio.creato_il, PosizionePortafoglio.id)
    )
    if condizione == CONDIZIONE_IPOTIZZATA:
        # Condizione non indicata nel portafoglio: vale Near Mint, come per i prezzi.
        query = query.where(
            or_(
                PosizionePortafoglio.condizione == condizione,
                PosizionePortafoglio.condizione.is_(None),
            )
        )
    elif condizione is not None:
        query = query.where(PosizionePortafoglio.condizione == condizione)
    libere = []
    for p in db.scalars(query).unique():
        rimaste = p.quantita - sum(v.quantita for v in p.vendite)
        if rimaste > 0:
            libere.append((p, rimaste))
    return libere


def _mancanti(db: Session, utente_id: int, voci) -> list[str]:
    """Per ogni carta che `utente_id` dovrebbe dare, cosa gli manca. Vuoto = tutto a posto."""
    richieste: dict[tuple, int] = defaultdict(int)
    nomi: dict[tuple, str] = {}
    for v in voci:
        chiave = (v.carta_id, v.lingua, v.condizione, v.foil)
        richieste[chiave] += v.quantita
        nomi[chiave] = v.carta.nome if getattr(v, "carta", None) else f"carta {v.carta_id}"
    problemi = []
    for (carta_id, lingua, condizione, foil), quante in richieste.items():
        ha = sum(n for _, n in _posizioni_libere(db, utente_id, carta_id, lingua, condizione, foil))
        if ha < quante:
            dove = f" {condizione}" if condizione else ""
            if foil:
                dove += " foil"
            problemi.append(
                f"{nomi[(carta_id, lingua, condizione, foil)]} ({lingua.upper()}{dove}): "
                f"servono {quante} copie, ce ne sono {ha}"
            )
    return problemi


def _imposta(db: Session, scambio: Scambio, io: Utente, altro: Utente, dati: DatiProposta):
    """Mette nello scambio le carte e il conguaglio della proposta di `io`."""
    voci = [(io.id, v) for v in dati.do] + [(altro.id, v) for v in dati.ricevo]
    carte = {
        c.id: c
        for c in db.scalars(
            select(Carta)
            .where(Carta.id.in_({v.carta_id for _, v in voci}))
            .options(joinedload(Carta.set_carte))
        )
    }
    scambio.carte.clear()
    db.flush()
    for da_id, v in voci:
        carta = carte.get(v.carta_id)
        if carta is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Carta non trovata.")
        if carta.tipo != "carta":
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "Da qui si scambiano solo carte singole."
            )
        if v.foil and not carta.foil_a_parte:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Questa carta non ha una versione foil a parte.",
            )
        try:
            controlla_lingua_della_carta(carta, v.lingua)
        except ValueError as errore:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(errore)) from None
        scambio.carte.append(
            CartaScambio(
                da_utente_id=da_id,
                carta=carta,
                carta_id=carta.id,
                lingua=v.lingua,
                condizione=v.condizione,
                foil=v.foil,
                quantita=v.quantita,
            )
        )
    if dati.conguaglio > 0:
        scambio.conguaglio, scambio.conguaglio_da_id = dati.conguaglio, io.id
    elif dati.conguaglio < 0:
        scambio.conguaglio, scambio.conguaglio_da_id = -dati.conguaglio, altro.id
    else:
        scambio.conguaglio, scambio.conguaglio_da_id = Decimal("0"), None
    scambio.nota = dati.nota
    # Le carte che dai devono esserci già adesso.
    problemi = _mancanti(db, io.id, [c for c in scambio.carte if c.da_utente_id == io.id])
    if problemi:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Nel tuo portafoglio mancano: " + "; ".join(problemi) + "."
        )


def _valori_di_oggi(db: Session, carte: list[CartaScambio]) -> dict[int, Decimal | None]:
    def chiave(c: CartaScambio):
        condizione = c.condizione or CONDIZIONE_IPOTIZZATA
        return (c.carta_id, c.lingua, condizione_foil(condizione) if c.foil else condizione)

    prezzi = _prezzi_di_riferimento(db, {chiave(c) for c in carte})
    risultato = {}
    for c in carte:
        prezzo = prezzi.get(chiave(c))
        risultato[c.id] = prezzo.valore if prezzo else None
    return risultato


def _evento(scambio: Scambio, utente: Utente, azione: str) -> None:
    scambio.eventi.append(EventoScambio(utente_id=utente.id, azione=azione))


def _avvisa(
    db: Session,
    destinatario: Utente,
    mittente: Utente,
    titolo: str,
    scambio: Scambio,
    invia: InviaPush,
    testo: str = "Apri lo scambio per vedere carte e conguaglio.",
):
    """Campanella e push all'altro. Gli avvisi dello stesso scambio non ancora letti si
    sostituiscono (in campanella e sul telefono) con l'ultima novità, invece di accumularsi;
    scambi diversi restano notifiche separate."""
    titolo = titolo.format(nome=nome_di(mittente))
    avvisa(
        db,
        destinatario.id,
        "scambio",
        titolo,
        testo,
        f"/scambi#scambio-{scambio.id}",
        gruppo=f"scambio:{scambio.id}",
        testo_gruppo=lambda _n: (titolo, testo),
        invia=invia,
    )


def _vista(db: Session, scambio: Scambio, io: Utente) -> VistaScambio:
    altro = _altro_di(scambio, io)
    aperto = scambio.stato in STATI_SCAMBIO_APERTI
    valori = (
        _valori_di_oggi(db, scambio.carte)
        if aperto
        else {c.id: c.valore_unitario for c in scambio.carte}
    )

    def voce(c: CartaScambio) -> CartaInScambio:
        return CartaInScambio(
            carta_id=c.carta_id,
            codice=c.carta.codice,
            nome=c.carta.nome,
            rarita=c.carta.rarita,
            immagine_url=c.carta.immagine_url,
            set_nome=c.carta.set_carte.nome,
            lingua=c.lingua,
            condizione=c.condizione,
            foil=c.foil,
            quantita=c.quantita,
            valore_unitario=valori.get(c.id),
        )

    mie = [c for c in scambio.carte if c.da_utente_id == io.id]
    sue = [c for c in scambio.carte if c.da_utente_id != io.id]

    def totale(carte: list[CartaScambio]) -> Decimal:
        return sum(((valori.get(c.id) or Decimal("0")) * c.quantita for c in carte), Decimal("0"))

    if scambio.conguaglio_da_id is None:
        conguaglio = Decimal("0")
    else:
        conguaglio = (
            scambio.conguaglio if scambio.conguaglio_da_id == io.id else -scambio.conguaglio
        )
    return VistaScambio(
        id=scambio.id,
        stato=scambio.stato,
        altro=_persona(altro),
        tocca_a_me=aperto and scambio.turno_id == io.id,
        posso_annullare=aperto and scambio.turno_id != io.id,
        do=[voce(c) for c in mie],
        ricevo=[voce(c) for c in sue],
        conguaglio=conguaglio,
        valore_do=totale(mie),
        valore_ricevo=totale(sue),
        nota=scambio.nota,
        creato_il=scambio.creato_il,
        aggiornato_il=scambio.aggiornato_il,
        concluso_il=scambio.concluso_il,
        eventi=[
            Evento(azione=e.azione, mio=e.utente_id == io.id, creato_il=e.creato_il)
            for e in scambio.eventi
        ],
        problemi=_mancanti(db, io.id, mie) if aperto else [],
    )


def _ripartisci(totale: Decimal, carte: list[CartaScambio]) -> dict[int, Decimal]:
    """Divide `totale` tra le carte in proporzione al valore (o alle copie, se nessuna ha un
    prezzo). Restituisce il prezzo per copia di ogni carta, al centesimo."""
    if not carte:
        return {}
    pesi = {c.id: (c.valore_unitario or Decimal("0")) * c.quantita for c in carte}
    somma = sum(pesi.values(), Decimal("0"))
    if somma == 0:
        pesi = {c.id: Decimal(c.quantita) for c in carte}
        somma = sum(pesi.values(), Decimal("0"))
    return {
        c.id: (totale * pesi[c.id] / somma / c.quantita).quantize(CENT, ROUND_HALF_UP)
        for c in carte
    }


def _valore(carte: list[CartaScambio]) -> Decimal:
    return sum(((c.valore_unitario or Decimal("0")) * c.quantita for c in carte), Decimal("0"))


def _importi(date_: list[CartaScambio], ricevute: list[CartaScambio], pagato: Decimal):
    """Per una parte dello scambio: (incasso delle carte date, costo delle carte ricevute).

    `pagato` è il conguaglio che quella parte paga (negativo se lo riceve).
    """
    valore_ricevuto = _valore(ricevute)
    if ricevute and valore_ricevuto == 0:
        # Nessun prezzo per ciò che arriva: si considera uno scambio alla pari.
        valore_ricevuto = max(_valore(date_) + pagato, Decimal("0"))
    incasso = max(valore_ricevuto - pagato, Decimal("0"))
    # La vendita non incassa meno di zero: quello che manca resta come costo delle carte ricevute
    mancante = incasso - (valore_ricevuto - pagato)
    return incasso, valore_ricevuto + mancante


def _concludi(db: Session, scambio: Scambio) -> None:
    """Esegue l'accordo sui due portafogli. Chiamato con lo scambio aperto e già controllato."""
    oggi = date.today()
    valori = _valori_di_oggi(db, scambio.carte)
    for c in scambio.carte:
        c.valore_unitario = valori[c.id]
    parti = (scambio.proponente, scambio.destinatario)

    def conti(chi: Utente):
        """Carte date, carte ricevute e conguaglio pagato (negativo se ricevuto) da `chi`."""
        altro = parti[1] if chi is parti[0] else parti[0]
        date_ = [c for c in scambio.carte if c.da_utente_id == chi.id]
        ricevute = [c for c in scambio.carte if c.da_utente_id == altro.id]
        if scambio.conguaglio_da_id == chi.id:
            pagato = scambio.conguaglio
        elif scambio.conguaglio_da_id == altro.id:
            pagato = -scambio.conguaglio
        else:
            pagato = Decimal("0")
        nota = f"Scambio con @{altro.username}" if altro.username else "Scambio tra amici"
        return date_, ricevute, pagato, nota

    # Copie che arrivano a chi riceve, carta per carta: (quante, condizione della copia data).
    arrivi: dict[int, list[tuple[int, str | None]]] = defaultdict(list)
    # Senza prezzi da nessuna parte i conti si fanno sul costo delle carte date.
    costo_ceduto: dict[int, Decimal] = defaultdict(Decimal)

    def senza_prezzi(date_: list[CartaScambio], ricevute: list[CartaScambio]) -> bool:
        return bool(date_ and ricevute) and _valore(date_) == 0 and _valore(ricevute) == 0

    # 1. Chi dà: una vendita per ogni posizione da cui escono le copie (le più vecchie prima).
    for chi in parti:
        date_, ricevute, pagato, nota = conti(chi)
        incasso, _ = _importi(date_, ricevute, pagato)
        prezzi_vendita = _ripartisci(incasso, date_)
        al_costo = senza_prezzi(date_, ricevute)
        for c in date_:
            da_prendere = c.quantita
            for posizione, libere in _posizioni_libere(
                db, chi.id, c.carta_id, c.lingua, c.condizione, c.foil
            ):
                n = min(libere, da_prendere)
                costo_ceduto[chi.id] += posizione.costo_unitario * n
                db.add(
                    Vendita(
                        posizione=posizione,
                        quantita=n,
                        prezzo_unitario=posizione.costo_unitario
                        if al_costo
                        else prezzi_vendita[c.id],
                        data_vendita=oggi,
                        piattaforma="scambio",
                        note=nota,
                    )
                )
                arrivi[c.id].append((n, posizione.condizione))
                da_prendere -= n
                if da_prendere == 0:
                    break
            db.flush()

    # 2. Chi riceve: un acquisto nuovo, nella condizione vera della copia che arriva.
    for chi in parti:
        date_, ricevute, pagato, nota = conti(chi)
        _, costo = _importi(date_, ricevute, pagato)
        if senza_prezzi(date_, ricevute):
            costo = max(costo_ceduto[chi.id] + pagato, Decimal("0"))
        costi = _ripartisci(costo, ricevute)
        for c in ricevute:
            for n, condizione in arrivi[c.id]:
                db.add(
                    PosizionePortafoglio(
                        utente_id=chi.id,
                        carta_id=c.carta_id,
                        quantita=n,
                        lingua=c.lingua,
                        condizione=condizione,
                        foil=c.foil,
                        costo_unitario=costi[c.id],
                        data_acquisto=oggi,
                        note=nota,
                    )
                )


# ---------- API ----------


@router.get("", response_model=ElencoScambi)
def elenco(io: Annotated[Utente, Depends(utente_corrente)], db: Session = Depends(get_db)):
    """I tuoi scambi: prima quelli in corso (quelli a cui devi rispondere in cima), poi lo
    storico dei conclusi, dal più recente."""
    scambi = db.scalars(
        select(Scambio)
        .where(or_(Scambio.proponente_id == io.id, Scambio.destinatario_id == io.id))
        .options(
            joinedload(Scambio.carte).joinedload(CartaScambio.carta).joinedload(Carta.set_carte)
        )
        .order_by(Scambio.aggiornato_il.desc(), Scambio.id.desc())
    ).unique()
    viste = [_vista(db, s, io) for s in scambi]
    in_corso = [v for v in viste if v.stato in STATI_SCAMBIO_APERTI]
    in_corso.sort(key=lambda v: not v.tocca_a_me)  # stabile: resta l'ordine per data
    return ElencoScambi(
        da_rispondere=sum(v.tocca_a_me for v in in_corso),
        in_corso=in_corso,
        storico=[v for v in viste if v.stato not in STATI_SCAMBIO_APERTI],
    )


@router.get("/possibili/{username}", response_model=ScambiPossibili)
def possibili(
    username: str,
    io: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    """Cosa potete scambiarvi con un amico: i suoi doppioni che cerchi e i tuoi che cerca lui,
    solo per quello che lui mostra agli amici (doppioni, wishlist)."""
    altro = _amico(db, io, username)
    ctx = Contesto(altro, "amici", e_il_mio=False, chi_guarda=io)
    vede_doppioni, vede_wishlist = ctx.vede("doppioni"), ctx.vede("wishlist")

    def cercata(doppione: Doppione, cercati) -> bool:
        return any(
            c.carta_id == doppione.carta_id
            and c.foil == doppione.foil
            and (c.lingua is None or c.lingua == doppione.lingua)
            for c in cercati
        )

    da_lui: list[Doppione] = []
    if vede_doppioni:
        miei_cercati = _cercati(db, io)
        da_lui = [d for d in _doppioni(db, altro) if cercata(d, miei_cercati)]
    da_te: list[Doppione] = []
    if vede_wishlist:
        suoi_cercati = _cercati(db, altro)
        da_te = [d for d in _doppioni(db, io) if cercata(d, suoi_cercati)]
    return ScambiPossibili(
        altro=_persona(altro),
        suoi_doppioni_visibili=vede_doppioni,
        sua_wishlist_visibile=vede_wishlist,
        da_lui=da_lui,
        da_te=da_te,
    )


@router.post("", response_model=VistaScambio, status_code=status.HTTP_201_CREATED)
def proponi(
    dati: DatiNuovoScambio,
    io: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
    invia: InviaPush = Depends(get_invia_push),
):
    altro = _amico(db, io, dati.username)
    aperti = db.scalar(
        select(func.count())
        .select_from(Scambio)
        .where(
            Scambio.stato.in_(STATI_SCAMBIO_APERTI),
            or_(
                (Scambio.proponente_id == io.id) & (Scambio.destinatario_id == altro.id),
                (Scambio.proponente_id == altro.id) & (Scambio.destinatario_id == io.id),
            ),
        )
    )
    if (aperti or 0) >= MAX_APERTI_PER_COPPIA:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Avete già {aperti} scambi in corso: chiudine qualcuno prima di proporne altri.",
        )
    scambio = Scambio(proponente=io, destinatario=altro, stato="inviata", turno_id=altro.id)
    db.add(scambio)
    _imposta(db, scambio, io, altro, dati)
    _evento(scambio, io, "inviata")
    _avvisa(db, altro, io, "{nome} ti propone uno scambio", scambio, invia)
    db.commit()
    return _vista(db, _scambio_mio(db, scambio.id, io), io)


@router.post("/{scambio_id}/controproposta", response_model=VistaScambio)
def controproponi(
    scambio_id: int,
    dati: DatiProposta,
    io: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
    invia: InviaPush = Depends(get_invia_push),
):
    """Cambia carte e conguaglio (dal tuo punto di vista) e ripassa la risposta all'altro."""
    scambio = _scambio_mio(db, scambio_id, io)
    _aperto(scambio)
    if scambio.turno_id != io.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "Ora tocca all'altro rispondere.")
    altro = _altro_di(scambio, io)
    if not sono_amici(db, io.id, altro.id) or ci_sono_blocchi(db, io.id, altro.id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Non siete più amici.")
    _imposta(db, scambio, io, altro, dati)
    scambio.stato, scambio.turno_id = "controproposta", altro.id
    _evento(scambio, io, "controproposta")
    _avvisa(db, altro, io, "{nome} ha fatto una controproposta", scambio, invia)
    db.commit()
    return _vista(db, _scambio_mio(db, scambio.id, io), io)


@router.post("/{scambio_id}/accetta", response_model=VistaScambio)
def accetta(
    scambio_id: int,
    io: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
    invia: InviaPush = Depends(get_invia_push),
):
    scambio = _scambio_mio(db, scambio_id, io)
    _aperto(scambio)
    if scambio.turno_id != io.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "Aspetta la risposta dell'altro.")
    altro = _altro_di(scambio, io)
    if not sono_amici(db, io.id, altro.id) or ci_sono_blocchi(db, io.id, altro.id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Non siete più amici.")
    miei = _mancanti(db, io.id, [c for c in scambio.carte if c.da_utente_id == io.id])
    if miei:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Nel tuo portafoglio mancano: " + "; ".join(miei) + "."
        )
    suoi = _mancanti(db, altro.id, [c for c in scambio.carte if c.da_utente_id == altro.id])
    if suoi:
        # Non si dice cosa gli manca: è il suo portafoglio.
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Nel portafoglio dell'altro non ci sono più tutte le carte: chiedigli una "
            "controproposta.",
        )
    _concludi(db, scambio)
    scambio.stato, scambio.turno_id = "accettata", None
    scambio.concluso_il = datetime.now(UTC)
    _evento(scambio, io, "accettata")
    _avvisa(db, altro, io, "{nome} ha accettato lo scambio!", scambio, invia)
    db.commit()
    return _vista(db, _scambio_mio(db, scambio.id, io), io)


@router.post("/{scambio_id}/rifiuta", response_model=VistaScambio)
def rifiuta(
    scambio_id: int,
    io: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
    invia: InviaPush = Depends(get_invia_push),
):
    scambio = _scambio_mio(db, scambio_id, io)
    _aperto(scambio)
    if scambio.turno_id != io.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "Aspetta la risposta dell'altro.")
    scambio.stato, scambio.turno_id = "rifiutata", None
    scambio.concluso_il = datetime.now(UTC)
    _evento(scambio, io, "rifiutata")
    _avvisa(db, _altro_di(scambio, io), io, "{nome} ha rifiutato lo scambio", scambio, invia)
    db.commit()
    return _vista(db, _scambio_mio(db, scambio.id, io), io)


@router.post("/{scambio_id}/annulla", response_model=VistaScambio)
def annulla(
    scambio_id: int,
    io: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
    invia: InviaPush = Depends(get_invia_push),
):
    """Ritira la tua proposta (o controproposta) finché l'altro non ha risposto."""
    scambio = _scambio_mio(db, scambio_id, io)
    _aperto(scambio)
    if scambio.turno_id == io.id:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Tocca a te rispondere: puoi rifiutare la proposta."
        )
    scambio.stato, scambio.turno_id = "annullata", None
    scambio.concluso_il = datetime.now(UTC)
    _evento(scambio, io, "annullata")
    _avvisa(
        db,
        _altro_di(scambio, io),
        io,
        "{nome} ha ritirato la proposta di scambio",
        scambio,
        invia,
        "Non devi più rispondere: la trovi nello storico degli scambi.",
    )
    db.commit()
    return _vista(db, _scambio_mio(db, scambio.id, io), io)
