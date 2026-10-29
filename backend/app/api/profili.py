"""Profilo pubblico del collezionista (/u/nomeutente nel sito).

Mostra solo ciò che l'utente ha scelto: foto, nickname, da quando colleziona e giochi seguiti
sempre; il valore del portafoglio e il numero di carte solo se le sue impostazioni di privacy
lo permettono. Mai l'email, nemmeno agli amici. Chi è bloccato (o ha bloccato il profilo)
riceve un 404 come per un nome che non esiste.
"""

from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.accesso import utente_corrente
from app.api.amicizie import StatoAmicizia, ci_sono_blocchi, stato_con
from app.api.carte import get_db
from app.api.portafoglio import _aperta, _posizioni_dell_utente, _prezzi_di_riferimento
from app.db.modelli import Utente
from app.limite import Contatori, get_contatori
from app.nome_utente import normalizza
from app.portafoglio.calcolo import calcola_riepilogo, chiave_prezzo

router = APIRouter(prefix="/api/profili", tags=["profili"])


class ProfiloPubblico(BaseModel):
    id: int
    username: str
    nome: str | None
    foto_url: str | None
    collezionista_dal: date
    giochi: list[str]
    # None = l'utente ha scelto di non mostrarlo.
    valore_totale: Decimal | None
    n_carte: int | None
    # Il rapporto di chi guarda con questo utente; "nessuno" per chi non ha fatto l'accesso.
    amicizia: StatoAmicizia
    e_il_mio: bool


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


@router.get("/{username}", response_model=ProfiloPubblico)
def profilo_pubblico(
    username: str,
    chi_guarda: Annotated[Utente | None, Depends(utente_facoltativo)],
    db: Session = Depends(get_db),
):
    utente = db.scalar(
        select(Utente).where(
            Utente.username == normalizza(username),
            Utente.attivo.is_(True),
            Utente.username.is_not(None),
        )
    )
    if utente is None or (chi_guarda is not None and ci_sono_blocchi(db, chi_guarda.id, utente.id)):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Utente non trovato.")

    privacy = utente.privacy
    mostra_valore = privacy is not None and privacy.valore_totale_visibile
    mostra_carte = privacy is not None and privacy.portafoglio_visibile
    valore = n_carte = None
    if mostra_valore or mostra_carte:
        aperte = [_aperta(p) for p in _posizioni_dell_utente(db, utente)]
        prezzi = _prezzi_di_riferimento(db, {chiave_prezzo(p) for p in aperte if p.copie > 0})
        riepilogo = calcola_riepilogo(aperte, prezzi)
        if mostra_valore:
            valore = riepilogo.valore_totale
        if mostra_carte:
            n_carte = riepilogo.n_copie

    return ProfiloPubblico(
        id=utente.id,
        username=utente.username,
        nome=utente.nome,
        foto_url=f"/api/foto/{utente.foto.chiave}" if utente.foto else None,
        collezionista_dal=utente.creato_il.date(),
        giochi=utente.giochi or [],
        valore_totale=valore,
        n_carte=n_carte,
        amicizia=(
            stato_con(db, chi_guarda.id, utente.id)
            if chi_guarda is not None and chi_guarda.id != utente.id
            else StatoAmicizia(stato="nessuno")
        ),
        e_il_mio=chi_guarda is not None and chi_guarda.id == utente.id,
    )
