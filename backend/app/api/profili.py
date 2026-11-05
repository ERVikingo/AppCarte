"""Profilo pubblico del collezionista (/u/nomeutente nel sito) e cosa se ne vede.

Foto, nickname, giochi e da quando colleziona si vedono sempre. Tutto il resto dipende dalla
privacy che l'utente ha scelto voce per voce (solo io, amici, tutti) e da CHI guarda:

- il proprietario vede tutto, e può chiedere l'anteprima di come lo vedono gli amici o tutti
  (`?come=amici` o `?come=tutti`): passa dallo stesso codice di chi guarda davvero, quindi
  l'anteprima non può mostrare diverso dalla realtà;
- un amico (amicizia accettata) vede le voci "amici" e "tutti";
- chiunque altro, anche senza account, vede solo le voci "tutti".

I controlli stanno qui, nel backend: ogni elenco è una richiesta a parte e risponde 403 se la
voce non è visibile a chi guarda, senza mandare alcun dato. Chi ha un blocco con il proprietario
(in uno dei due sensi) riceve 404 su tutto. Mai l'email, nemmeno agli amici. I prezzi pagati
(`acquisti`) si vedono solo dentro l'elenco del portafoglio, e solo se anche quello è visibile.
"""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.accesso import utente_corrente
from app.api.amicizie import NumeriAmico, StatoAmicizia, stato_con
from app.api.carte import get_db
from app.api.fiera import CercatoPubblico, Doppione, _cercati, _doppioni
from app.api.portafoglio import (
    _aperta,
    _dati_carta,
    _posizioni_dell_utente,
    _prezzi_di_riferimento,
)
from app.db.modelli import Utente
from app.inviti import ci_sono_blocchi, sono_amici
from app.limite import Contatori, get_contatori
from app.nome_utente import normalizza
from app.portafoglio.calcolo import calcola_riepilogo, chiave_prezzo

router = APIRouter(prefix="/api/profili", tags=["profili"])

Ruolo = Literal["io", "amici", "tutti"]
MAX_ATTIVITA = 20


class Sezioni(BaseModel):
    """Quali voci vede chi guarda. `acquisti` non c'è: sta dentro il portafoglio."""

    valore_totale: bool
    portafoglio: bool
    wishlist: bool
    doppioni: bool
    attivita: bool


class ProfiloPubblico(BaseModel):
    id: int
    username: str
    nome: str | None
    foto_url: str | None
    collezionista_dal: date
    giochi: list[str]
    # None = non lo vede chi guarda.
    valore_totale: Decimal | None
    n_carte: int | None
    sezioni: Sezioni
    # Il rapporto di chi guarda con questo utente; "nessuno" per chi non ha fatto l'accesso.
    amicizia: StatoAmicizia
    e_il_mio: bool
    # Con quale occhio si sta guardando: "io", "amici" o "tutti" (anche per l'anteprima).
    come: Ruolo


class RigaPortafoglio(BaseModel):
    carta_id: int
    codice: str
    nome: str
    set_nome: str | None
    rarita: str | None
    immagine_url: str | None
    tipo: str
    lingua: str
    condizione: str | None
    grading: str | None
    foil: bool = False
    copie: int
    # Prezzo di oggi per copia: solo se il proprietario mostra il valore della collezione.
    valore_unitario: Decimal | None = None
    # Solo se il proprietario mostra anche "quanto ho pagato" a chi guarda.
    costo_unitario: Decimal | None = None
    data_acquisto: date | None = None


class Portafoglio(BaseModel):
    righe: list[RigaPortafoglio]
    prezzi_visibili: bool
    valori_visibili: bool


class Attivita(BaseModel):
    tipo: str  # per ora solo "aggiunta"
    codice: str
    nome: str
    immagine_url: str | None
    quando: date


class Contesto:
    """L'utente di cui si guarda il profilo e con che occhio lo si guarda."""

    def __init__(self, utente: Utente, ruolo: Ruolo, e_il_mio: bool, chi_guarda: Utente | None):
        self.utente = utente
        self.ruolo = ruolo
        self.e_il_mio = e_il_mio
        self.chi_guarda = chi_guarda

    def vede(self, voce: str) -> bool:
        """Chi guarda può vedere questa voce della privacy?"""
        if self.ruolo == "io":
            return True
        livello = getattr(self.utente.privacy, voce) if self.utente.privacy else "io"
        return livello == "tutti" or (livello == "amici" and self.ruolo == "amici")


def utente_facoltativo(
    authorization: Annotated[str | None, Header()] = None,
    db: Session = Depends(get_db),
    contatori: Contatori = Depends(get_contatori),
) -> Utente | None:
    """Chi guarda, se ha fatto l'accesso; il profilo è visibile anche agli ospiti."""
    if not authorization:
        return None
    try:
        return utente_corrente(authorization, db, contatori)
    except HTTPException as errore:
        if errore.status_code == status.HTTP_401_UNAUTHORIZED:
            return None
        raise


def contesto(
    username: str,
    chi_guarda: Annotated[Utente | None, Depends(utente_facoltativo)],
    come: Annotated[Literal["amici", "tutti"] | None, Query()] = None,
    db: Session = Depends(get_db),
) -> Contesto:
    utente = db.scalar(
        select(Utente).where(
            Utente.username == normalizza(username),
            Utente.attivo.is_(True),
            Utente.username.is_not(None),
        )
    )
    if utente is None or (chi_guarda is not None and ci_sono_blocchi(db, chi_guarda.id, utente.id)):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Utente non trovato.")
    e_il_mio = chi_guarda is not None and chi_guarda.id == utente.id
    if e_il_mio:
        # L'anteprima è solo per chi guarda il proprio profilo: per gli altri `come` non conta.
        ruolo: Ruolo = come or "io"
    elif chi_guarda is not None and sono_amici(db, chi_guarda.id, utente.id):
        ruolo = "amici"
    else:
        ruolo = "tutti"
    return Contesto(utente, ruolo, e_il_mio, chi_guarda)


def _richiede(ctx: Contesto, voce: str) -> None:
    if not ctx.vede(voce):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Il proprietario non lo mostra.")


def _foto(utente: Utente) -> str | None:
    return f"/api/foto/{utente.foto.chiave}" if utente.foto else None


@router.get("/{username}", response_model=ProfiloPubblico)
def profilo_pubblico(ctx: Annotated[Contesto, Depends(contesto)], db: Session = Depends(get_db)):
    utente = ctx.utente
    valore = n_carte = None
    if ctx.vede("valore_totale") or ctx.vede("portafoglio"):
        aperte = [_aperta(p) for p in _posizioni_dell_utente(db, utente)]
        prezzi = _prezzi_di_riferimento(db, {chiave_prezzo(p) for p in aperte if p.copie > 0})
        riepilogo = calcola_riepilogo(aperte, prezzi)
        if ctx.vede("valore_totale"):
            valore = riepilogo.valore_totale
        if ctx.vede("portafoglio"):
            n_carte = riepilogo.n_copie
    chi = ctx.chi_guarda
    return ProfiloPubblico(
        id=utente.id,
        username=utente.username,
        nome=utente.nome,
        foto_url=_foto(utente),
        collezionista_dal=utente.creato_il.date(),
        giochi=utente.giochi or [],
        valore_totale=valore,
        n_carte=n_carte,
        sezioni=Sezioni(
            valore_totale=ctx.vede("valore_totale"),
            portafoglio=ctx.vede("portafoglio"),
            wishlist=ctx.vede("wishlist"),
            doppioni=ctx.vede("doppioni"),
            attivita=ctx.vede("attivita"),
        ),
        amicizia=(
            stato_con(db, chi.id, utente.id)
            if chi is not None and not ctx.e_il_mio
            else StatoAmicizia(stato="nessuno")
        ),
        e_il_mio=ctx.e_il_mio,
        come=ctx.ruolo,
    )


@router.get("/{username}/portafoglio", response_model=Portafoglio)
def portafoglio_pubblico(
    ctx: Annotated[Contesto, Depends(contesto)], db: Session = Depends(get_db)
):
    _richiede(ctx, "portafoglio")
    prezzi_visibili = ctx.vede("acquisti")
    valori_visibili = ctx.vede("valore_totale")
    posizioni = _posizioni_dell_utente(db, ctx.utente)
    valori = {}
    if valori_visibili:
        aperte = [_aperta(p) for p in posizioni]
        prezzi = _prezzi_di_riferimento(db, {chiave_prezzo(p) for p in aperte if p.copie > 0})
        valori = {
            r.posizione_id: r.prezzo_unitario for r in calcola_riepilogo(aperte, prezzi).righe
        }
    righe = []
    for p in posizioni:
        aperta = _aperta(p)
        if aperta.copie <= 0:
            continue
        dati = _dati_carta(p)
        righe.append(
            RigaPortafoglio(
                carta_id=p.carta_id,
                codice=aperta.codice,
                nome=aperta.nome,
                set_nome=dati["set_nome"],
                rarita=dati["rarita"],
                immagine_url=dati["immagine_url"],
                tipo=dati["tipo"],
                lingua=aperta.lingua,
                condizione=aperta.condizione,
                grading=aperta.grading,
                foil=aperta.foil,
                copie=aperta.copie,
                valore_unitario=valori.get(p.id),
                costo_unitario=aperta.costo_unitario if prezzi_visibili else None,
                data_acquisto=dati["data_acquisto"] if prezzi_visibili else None,
            )
        )
    righe.sort(key=lambda r: (r.nome, r.codice, r.lingua))
    return Portafoglio(
        righe=righe, prezzi_visibili=prezzi_visibili, valori_visibili=valori_visibili
    )


def numeri_amico(db: Session, io: Utente, amico: Utente) -> NumeriAmico:
    """Cosa vede `io` dei numeri di `amico`: le stesse regole del profilo con l'occhio "amici"."""
    ctx = Contesto(amico, "amici", e_il_mio=False, chi_guarda=io)
    numeri = NumeriAmico()
    if ctx.vede("valore_totale") or ctx.vede("portafoglio"):
        aperte = [_aperta(p) for p in _posizioni_dell_utente(db, amico)]
        prezzi = _prezzi_di_riferimento(db, {chiave_prezzo(p) for p in aperte if p.copie > 0})
        riepilogo = calcola_riepilogo(aperte, prezzi)
        if ctx.vede("valore_totale"):
            numeri.valore_totale = riepilogo.valore_totale
        if ctx.vede("portafoglio"):
            numeri.n_carte = riepilogo.n_copie
    if ctx.vede("doppioni"):
        doppioni = _doppioni(db, amico)
        numeri.n_doppioni = sum(d.copie for d in doppioni)
        cerco = {(c.carta_id, c.lingua) for c in _cercati(db, io)}
        numeri.n_che_cerchi = sum(
            1 for d in doppioni if (d.carta_id, d.lingua) in cerco or (d.carta_id, None) in cerco
        )
    return numeri


@router.get("/{username}/wishlist", response_model=list[CercatoPubblico])
def wishlist_pubblica(ctx: Annotated[Contesto, Depends(contesto)], db: Session = Depends(get_db)):
    _richiede(ctx, "wishlist")
    # Mai il prezzo target né le note: sono i piani d'acquisto del proprietario.
    return [
        CercatoPubblico(**c.model_dump(exclude={"prezzo_target", "sotto_target"}))
        for c in _cercati(db, ctx.utente)
    ]


@router.get("/{username}/doppioni", response_model=list[Doppione])
def doppioni_pubblici(ctx: Annotated[Contesto, Depends(contesto)], db: Session = Depends(get_db)):
    _richiede(ctx, "doppioni")
    return _doppioni(db, ctx.utente)


@router.get("/{username}/attivita", response_model=list[Attivita])
def attivita_pubblica(ctx: Annotated[Contesto, Depends(contesto)], db: Session = Depends(get_db)):
    """Le ultime carte aggiunte al portafoglio: solo cosa e quando, mai prezzi né quantità."""
    _richiede(ctx, "attivita")
    posizioni = sorted(
        _posizioni_dell_utente(db, ctx.utente), key=lambda p: (p.creato_il, p.id), reverse=True
    )
    return [
        Attivita(
            tipo="aggiunta",
            codice=p.carta.codice,
            nome=p.carta.nome,
            immagine_url=p.carta.immagine_url,
            quando=p.creato_il.date(),
        )
        for p in posizioni[:MAX_ATTIVITA]
    ]
