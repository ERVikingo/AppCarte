"""Amicizie: richieste, accettazione, rimozione e blocco di altri utenti.

Per ogni coppia di utenti c'è al più una riga in `amicizie` (in qualunque direzione). Un blocco
vale subito: chi è bloccato non può chiedere l'amicizia, non vede il profilo e, se erano amici,
smette di esserlo. Per non rivelare chi ha bloccato chi, in tutti questi casi chi è bloccato
riceve lo stesso errore di un utente che non esiste.
"""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy import case, delete, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.api.accesso import utente_corrente
from app.api.carte import get_db
from app.db.modelli import Amicizia, Blocco, Notifica, PosizionePortafoglio, Utente
from app.inviti import (
    ci_sono_blocchi,
    codice_invito_di,
    collega_come_amici,
    coppia,
    nuovo_codice_invito,
    rapporto,
    utente_da_codice,
)
from app.limite import Contatori, get_contatori
from app.nome_utente import normalizza
from app.notifiche.amici import avvisa, nome_di
from app.notifiche.push import InviaPush, get_invia_push

router = APIRouter(prefix="/api/amici", tags=["amici"])
# Il link d'invito si apre anche senza account: chi lo apre vede solo chi l'ha mandato.
router_inviti = APIRouter(prefix="/api/inviti", tags=["amici"])

# Contro lo spam: richieste che si possono fare in un giorno e richieste in attesa contemporanee.
MAX_RICHIESTE_AL_GIORNO = 20
MAX_RICHIESTE_IN_ATTESA = 30
FINESTRA_GIORNO = 24 * 60 * 60
MAX_BLOCCHI = 200
# Ricerca per nome esatto: pochi tentativi al minuto, contro chi prova nomi a raffica.
MAX_RICERCHE_AL_MINUTO = 20
FINESTRA_MINUTO = 60
# Ricerca per nomi simili: si chiama mentre si scrive, ma da 3 lettere e con pochi risultati.
MIN_LETTERE_RICERCA = 3
MAX_RISULTATI_RICERCA = 8
MAX_TROVA_AL_MINUTO = 40
MAX_INVITI_ACCETTATI_AL_GIORNO = 20

NON_TROVATO = "Utente non trovato."
RICHIESTA_NON_TROVATA = "Richiesta non trovata."


class PersonaAmica(BaseModel):
    """Ciò che si vede di un altro utente nelle liste: mai l'email."""

    id: int
    username: str | None
    nome: str | None
    foto_url: str | None


class Richiesta(BaseModel):
    id: int
    persona: PersonaAmica
    creata_il: datetime


class Richieste(BaseModel):
    ricevute: list[Richiesta]
    inviate: list[Richiesta]


class DatiUsername(BaseModel):
    username: str


class StatoAmicizia(BaseModel):
    """Il rapporto con un altro utente, dal punto di vista di chi lo chiede."""

    stato: str  # "nessuno", "amici", "richiesta_inviata", "richiesta_ricevuta", "rifiutata"
    richiesta_id: int | None = None


def _persona(u: Utente) -> PersonaAmica:
    return PersonaAmica(
        id=u.id,
        username=u.username,
        nome=u.nome,
        foto_url=f"/api/foto/{u.foto.chiave}" if u.foto else None,
    )


def stato_con(db: Session, io: int, altro: int) -> StatoAmicizia:
    r = rapporto(db, io, altro)
    if r is None:
        return StatoAmicizia(stato="nessuno")
    if r.stato == "accettata":
        return StatoAmicizia(stato="amici", richiesta_id=r.id)
    if r.stato == "rifiutata":
        return StatoAmicizia(stato="rifiutata" if r.richiedente_id == io else "nessuno")
    chiave = "richiesta_inviata" if r.richiedente_id == io else "richiesta_ricevuta"
    return StatoAmicizia(stato=chiave, richiesta_id=r.id)


def _per_username(db: Session, username: str, io: Utente) -> Utente:
    """L'utente con quel nome, oppure 404 (anche se esiste ma c'è un blocco tra voi)."""
    altro = db.scalar(
        select(Utente).where(Utente.username == normalizza(username), Utente.attivo.is_(True))
    )
    if altro is None or altro.id == io.id or ci_sono_blocchi(db, io.id, altro.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, NON_TROVATO)
    return altro


def _richiesta_in_attesa(db: Session, richiesta_id: int, io: Utente, *, ricevuta: bool) -> Amicizia:
    """La richiesta in attesa che io ho ricevuto (o fatto, con ricevuta=False), altrimenti 404."""
    r = db.get(Amicizia, richiesta_id)
    mio_lato = r.destinatario_id if r and ricevuta else (r.richiedente_id if r else None)
    if r is None or r.stato != "in_attesa" or mio_lato != io.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, RICHIESTA_NON_TROVATA)
    return r


def _avvisa_accettata(db: Session, io: Utente, altro: Utente, invia: InviaPush) -> None:
    """`io` ha accettato: lo dice a `altro`, che aveva chiesto per primo."""
    # La richiesta in attesa di `altro` non serve più: se non l'ha letta si toglie.
    db.execute(
        delete(Notifica).where(
            Notifica.utente_id == io.id,
            Notifica.gruppo == f"amicizia:{altro.id}",
            Notifica.letta_il.is_(None),
        )
    )
    avvisa(
        db,
        altro.id,
        "amicizia_accettata",
        f"{nome_di(io)} ha accettato la tua richiesta",
        "Adesso siete amici.",
        f"/u/{io.username}" if io.username else "/amici",
        invia=invia,
    )


class NumeriAmico(BaseModel):
    """I numeri di un amico nell'elenco Amici: None = non li mostra agli amici."""

    valore_totale: Decimal | None = None
    n_carte: int | None = None
    n_doppioni: int | None = None
    # Suoi doppioni che sono nella mia wishlist (serve vedere i suoi doppioni).
    n_che_cerchi: int | None = None


class Amico(PersonaAmica):
    """Un amico nell'elenco, con i numeri che mostra agli amici (vedi app/api/profili.py)."""

    numeri: NumeriAmico


@router.get("", response_model=list[Amico])
def elenco_amici(io: Annotated[Utente, Depends(utente_corrente)], db: Session = Depends(get_db)):
    amicizie = db.scalars(
        select(Amicizia).where(
            Amicizia.stato == "accettata",
            or_(Amicizia.richiedente_id == io.id, Amicizia.destinatario_id == io.id),
        )
    ).all()
    amici = [a.destinatario if a.richiedente_id == io.id else a.richiedente for a in amicizie]
    amici.sort(key=lambda u: (u.username or "", u.id))
    # Qui e non in cima: profili.py importa da questo file.
    from app.api.profili import numeri_amico

    return [Amico(**_persona(u).model_dump(), numeri=numeri_amico(db, io, u)) for u in amici]


MAX_ATTIVITA_AMICI = 40
GIORNI_ATTIVITA = 30


class AttivitaAmico(BaseModel):
    """Una carta che un amico ha aggiunto: solo cosa e quando, mai prezzi né quantità."""

    persona: PersonaAmica
    carta_id: int
    codice: str
    nome: str
    immagine_url: str | None
    quando: datetime


@router.get("/attivita", response_model=list[AttivitaAmico])
def attivita_amici(io: Annotated[Utente, Depends(utente_corrente)], db: Session = Depends(get_db)):
    """Le ultime carte aggiunte dagli amici, solo di chi mostra l'attività agli amici o a tutti."""
    from app.notifiche.amici import amici_di

    visibili = {
        a.id: a
        for a in amici_di(db, io.id)
        if a.privacy is not None and a.privacy.attivita in ("amici", "tutti")
    }
    if not visibili:
        return []
    da = datetime.now(UTC) - timedelta(days=GIORNI_ATTIVITA)
    posizioni = db.scalars(
        select(PosizionePortafoglio)
        .where(PosizionePortafoglio.utente_id.in_(visibili), PosizionePortafoglio.creato_il >= da)
        .options(joinedload(PosizionePortafoglio.carta))
        .order_by(PosizionePortafoglio.creato_il.desc(), PosizionePortafoglio.id.desc())
        .limit(MAX_ATTIVITA_AMICI)
    ).all()
    return [
        AttivitaAmico(
            persona=_persona(visibili[p.utente_id]),
            carta_id=p.carta_id,
            codice=p.carta.codice,
            nome=p.carta.nome,
            immagine_url=p.carta.immagine_url,
            quando=p.creato_il,
        )
        for p in posizioni
    ]


@router.get("/richieste", response_model=Richieste)
def elenco_richieste(
    io: Annotated[Utente, Depends(utente_corrente)], db: Session = Depends(get_db)
):
    """Solo le richieste in attesa che riguardano me: quelle degli altri non si vedono."""
    in_attesa = db.scalars(
        select(Amicizia)
        .where(
            Amicizia.stato == "in_attesa",
            or_(Amicizia.richiedente_id == io.id, Amicizia.destinatario_id == io.id),
        )
        .order_by(Amicizia.creata_il.desc(), Amicizia.id.desc())
    ).all()
    return Richieste(
        ricevute=[
            Richiesta(id=r.id, persona=_persona(r.richiedente), creata_il=r.creata_il)
            for r in in_attesa
            if r.destinatario_id == io.id
        ],
        inviate=[
            Richiesta(id=r.id, persona=_persona(r.destinatario), creata_il=r.creata_il)
            for r in in_attesa
            if r.richiedente_id == io.id
        ],
    )


@router.post("/richieste", response_model=StatoAmicizia, status_code=status.HTTP_201_CREATED)
def chiedi_amicizia(
    dati: DatiUsername,
    io: Annotated[Utente, Depends(utente_corrente)],
    contatori: Contatori = Depends(get_contatori),
    db: Session = Depends(get_db),
    invia: InviaPush = Depends(get_invia_push),
):
    altro = _per_username(db, dati.username, io)
    esistente = rapporto(db, io.id, altro.id)

    if esistente is not None:
        if esistente.stato == "accettata":
            raise HTTPException(status.HTTP_409_CONFLICT, "Siete già amici.")
        if esistente.stato == "in_attesa":
            if esistente.richiedente_id == io.id:
                raise HTTPException(status.HTTP_409_CONFLICT, "Hai già chiesto l'amicizia.")
            # Richieste incrociate: l'altro l'aveva già chiesta a me, quindi ci si accetta.
            esistente.stato = "accettata"
            _avvisa_accettata(db, io, altro, invia)
            db.commit()
            return StatoAmicizia(stato="amici", richiesta_id=esistente.id)
        # Rifiutata: chi l'aveva fatta non può insistere; chi l'ha rifiutata può ripensarci.
        if esistente.richiedente_id == io.id:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "Questa persona ha rifiutato la tua richiesta."
            )
        db.delete(esistente)
        db.flush()

    in_attesa = db.scalar(
        select(func.count())
        .select_from(Amicizia)
        .where(Amicizia.richiedente_id == io.id, Amicizia.stato == "in_attesa")
    )
    if in_attesa >= MAX_RICHIESTE_IN_ATTESA:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Hai già {MAX_RICHIESTE_IN_ATTESA} richieste in attesa: aspetta che rispondano "
            "o annullane qualcuna.",
        )
    chiave = f"amici:richieste:{io.id}"
    fatte, attesa = contatori.conta(chiave)
    if fatte >= MAX_RICHIESTE_AL_GIORNO:
        ore = max(1, -(-attesa // 3600))
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Hai fatto troppe richieste oggi: riprova tra circa {ore} ore.",
            headers={"Retry-After": str(attesa)},
        )

    richiesta = Amicizia(richiedente_id=io.id, destinatario_id=altro.id, stato="in_attesa")
    db.add(richiesta)
    avvisa(
        db,
        altro.id,
        "amicizia",
        f"{nome_di(io)} vuole essere tuo amico",
        "Apri Amici per accettare o rifiutare.",
        "/amici",
        gruppo=f"amicizia:{io.id}",
        invia=invia,
    )
    db.commit()
    contatori.aggiungi(chiave, FINESTRA_GIORNO)
    return StatoAmicizia(stato="richiesta_inviata", richiesta_id=richiesta.id)


@router.post("/richieste/{richiesta_id}/accetta", response_model=PersonaAmica)
def accetta(
    richiesta_id: int,
    io: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
    invia: InviaPush = Depends(get_invia_push),
):
    r = _richiesta_in_attesa(db, richiesta_id, io, ricevuta=True)
    r.stato = "accettata"
    _avvisa_accettata(db, io, r.richiedente, invia)
    db.commit()
    return _persona(r.richiedente)


@router.post("/richieste/{richiesta_id}/rifiuta", status_code=status.HTTP_204_NO_CONTENT)
def rifiuta(
    richiesta_id: int,
    io: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    r = _richiesta_in_attesa(db, richiesta_id, io, ricevuta=True)
    r.stato = "rifiutata"
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/richieste/{richiesta_id}", status_code=status.HTTP_204_NO_CONTENT)
def annulla(
    richiesta_id: int,
    io: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    """Chi l'ha fatta ritira la richiesta ancora in attesa."""
    r = _richiesta_in_attesa(db, richiesta_id, io, ricevuta=False)
    db.execute(
        delete(Notifica).where(
            Notifica.utente_id == r.destinatario_id,
            Notifica.gruppo == f"amicizia:{io.id}",
            Notifica.letta_il.is_(None),
        )
    )
    db.delete(r)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{utente_id}", status_code=status.HTTP_204_NO_CONTENT)
def togli_amico(
    utente_id: int,
    io: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    r = rapporto(db, io.id, utente_id)
    if r is None or r.stato != "accettata":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Non siete amici.")
    db.delete(r)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/blocchi", response_model=list[PersonaAmica])
def elenco_blocchi(io: Annotated[Utente, Depends(utente_corrente)], db: Session = Depends(get_db)):
    bloccati = db.scalars(
        select(Utente)
        .join(Blocco, Blocco.bloccato_id == Utente.id)
        .where(Blocco.bloccante_id == io.id)
        .order_by(Blocco.creato_il.desc(), Utente.id)
    ).all()
    return [_persona(u) for u in bloccati]


@router.post("/blocchi", response_model=PersonaAmica, status_code=status.HTTP_201_CREATED)
def blocca(
    dati: DatiUsername,
    io: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    """Blocca un utente: subito niente più richieste, profilo nascosto e amicizia sciolta."""
    altro = db.scalar(
        select(Utente).where(Utente.username == normalizza(dati.username), Utente.attivo.is_(True))
    )
    if altro is None or altro.id == io.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NON_TROVATO)
    if db.get(Blocco, (io.id, altro.id)) is None:
        n = db.scalar(select(func.count()).select_from(Blocco).where(Blocco.bloccante_id == io.id))
        if n >= MAX_BLOCCHI:
            raise HTTPException(
                status.HTTP_409_CONFLICT, f"Puoi bloccare al massimo {MAX_BLOCCHI} utenti."
            )
        db.add(Blocco(bloccante_id=io.id, bloccato_id=altro.id))
    tra_noi = coppia(Amicizia, io.id, altro.id, "richiedente_id", "destinatario_id")
    db.execute(delete(Amicizia).where(tra_noi))
    db.commit()
    return _persona(altro)


@router.delete("/blocchi/{utente_id}", status_code=status.HTTP_204_NO_CONTENT)
def sblocca(
    utente_id: int,
    io: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    blocco = db.get(Blocco, (io.id, utente_id))
    if blocco is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Questo utente non è bloccato.")
    db.delete(blocco)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- ricerca per nome utente esatto ----------


class RisultatoRicerca(BaseModel):
    persona: PersonaAmica
    amicizia: StatoAmicizia


@router.get("/cerca", response_model=RisultatoRicerca)
def cerca(
    username: str,
    io: Annotated[Utente, Depends(utente_corrente)],
    contatori: Contatori = Depends(get_contatori),
    db: Session = Depends(get_db),
):
    """Trova una persona dal nome utente ESATTO. Non esiste un elenco né una ricerca parziale:
    non si possono scoprire gli utenti a tentativi se non uno alla volta, e con un limite."""
    chiave = f"amici:cerca:{io.id}"
    fatte, attesa = contatori.conta(chiave)
    if fatte >= MAX_RICERCHE_AL_MINUTO:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Troppe ricerche: riprova tra un minuto.",
            headers={"Retry-After": str(attesa)},
        )
    contatori.aggiungi(chiave, FINESTRA_MINUTO)
    altro = _per_username(db, username, io)
    return RisultatoRicerca(persona=_persona(altro), amicizia=stato_con(db, io.id, altro.id))


@router.get("/trova", response_model=list[RisultatoRicerca])
def trova(
    q: str,
    io: Annotated[Utente, Depends(utente_corrente)],
    contatori: Contatori = Depends(get_contatori),
    db: Session = Depends(get_db),
):
    """Nomi utente simili a quello scritto: prima quelli che cominciano così, poi quelli che lo
    contengono. Parte da 3 lettere e dà pochi risultati, mai l'email; chi ti ha bloccato (o hai
    bloccato) non compare. Il limite al minuto è più largo di `/cerca` perché si chiama mentre
    si scrive."""
    testo = normalizza(q)
    if len(testo) < MIN_LETTERE_RICERCA:
        return []
    chiave = f"amici:trova:{io.id}"
    fatte, attesa = contatori.conta(chiave)
    if fatte >= MAX_TROVA_AL_MINUTO:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Troppe ricerche: riprova tra un minuto.",
            headers={"Retry-After": str(attesa)},
        )
    contatori.aggiungi(chiave, FINESTRA_MINUTO)
    candidati = db.scalars(
        select(Utente)
        .where(
            Utente.username.contains(testo, autoescape=True),
            Utente.attivo.is_(True),
            Utente.id != io.id,
        )
        .order_by(
            case((Utente.username.startswith(testo, autoescape=True), 0), else_=1),
            func.length(Utente.username),
            Utente.username,
        )
        .limit(MAX_RISULTATI_RICERCA * 3)
    )
    trovati = []
    for altro in candidati:
        if ci_sono_blocchi(db, io.id, altro.id):
            continue
        trovati.append(
            RisultatoRicerca(persona=_persona(altro), amicizia=stato_con(db, io.id, altro.id))
        )
        if len(trovati) == MAX_RISULTATI_RICERCA:
            break
    return trovati


# ---------- link d'invito ----------


class Invito(BaseModel):
    codice: str


class Invitante(BaseModel):
    """Chi ha mandato l'invito: quanto basta per dire "X ti invita", mai l'email."""

    nome: str | None
    username: str | None
    foto_url: str | None


@router.get("/invito", response_model=Invito)
def il_mio_invito(io: Annotated[Utente, Depends(utente_corrente)], db: Session = Depends(get_db)):
    return Invito(codice=codice_invito_di(db, io))


@router.post("/invito/rigenera", response_model=Invito)
def rigenera_invito(io: Annotated[Utente, Depends(utente_corrente)], db: Session = Depends(get_db)):
    """Un nuovo codice: i link mandati prima smettono subito di funzionare."""
    io.codice_invito = nuovo_codice_invito()
    db.commit()
    return Invito(codice=io.codice_invito)


@router_inviti.get("/{codice}", response_model=Invitante)
def chi_ha_invitato(codice: str, db: Session = Depends(get_db)):
    invitante = utente_da_codice(db, codice)
    if invitante is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Questo invito non è valido o è scaduto.")
    return Invitante(
        nome=invitante.nome,
        username=invitante.username,
        foto_url=f"/api/foto/{invitante.foto.chiave}" if invitante.foto else None,
    )


@router.post("/inviti/{codice}/accetta", response_model=PersonaAmica)
def accetta_invito(
    codice: str,
    io: Annotated[Utente, Depends(utente_corrente)],
    contatori: Contatori = Depends(get_contatori),
    db: Session = Depends(get_db),
):
    """Chi ha già l'account apre il link e diventa subito amico di chi l'ha mandato."""
    chiave = f"amici:inviti:{io.id}"
    if contatori.conta(chiave)[0] >= MAX_INVITI_ACCETTATI_AL_GIORNO:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Troppi inviti accettati oggi.")
    invitante = utente_da_codice(db, codice)
    if invitante is None or ci_sono_blocchi(db, io.id, invitante.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Questo invito non è valido o è scaduto.")
    if invitante.id == io.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "Questo è il tuo invito.")
    collega_come_amici(db, invitante.id, io.id)
    db.commit()
    contatori.aggiungi(chiave, FINESTRA_GIORNO)
    return _persona(invitante)
