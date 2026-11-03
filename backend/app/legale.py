"""Parte legale dell'account: versione dei termini accettati ed esportazione dei dati personali.

L'esportazione risponde al diritto di accesso e di portabilità (GDPR, art. 15 e 20): tutto ciò che
l'app sa dell'utente, in un file JSON. Non contiene mai la password, i token né le chiavi dei
dispositivi per le notifiche; delle altre persone compare solo il nome utente.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import inspect, or_, select
from sqlalchemy.orm import Session

from app.db.modelli import (
    Amicizia,
    Blocco,
    CartaScambio,
    CondivisioneFiera,
    DesiderioWishlist,
    EventoScambio,
    FotoProfilo,
    ImpostazioniPrivacy,
    IscrizionePush,
    Notifica,
    PosizionePortafoglio,
    PreferenzeNotifiche,
    Scambio,
    Ubicazione,
    Utente,
    Vendita,
)

# Cambia quando i testi di termini e informativa cambiano in modo che serva un nuovo consenso.
VERSIONE_TERMINI = "2026-11-03"

# Colonne che non escono mai: segreti, contenuto binario e indirizzi dei dispositivi.
_SEGRETE = {"password_hash", "versione_token", "p256dh", "auth", "endpoint", "contenuto"}


def _valore(v: Any) -> Any:
    if isinstance(v, Decimal):
        return str(v)
    if isinstance(v, datetime | date):
        return v.isoformat()
    return v


def _riga(oggetto) -> dict[str, Any]:
    colonne = inspect(type(oggetto)).columns
    return {c.key: _valore(getattr(oggetto, c.key)) for c in colonne if c.key not in _SEGRETE}


def _righe(oggetti) -> list[dict[str, Any]]:
    return [_riga(o) for o in oggetti]


def esporta_dati(db: Session, utente: Utente) -> dict[str, Any]:
    """Tutti i dati personali dell'utente, pronti da salvare come JSON."""
    uid = utente.id

    def sue(modello):
        return db.scalars(select(modello).where(modello.utente_id == uid)).all()

    posizioni = sue(PosizionePortafoglio)
    ids_posizioni = [p.id for p in posizioni]
    vendite = (
        db.scalars(select(Vendita).where(Vendita.posizione_id.in_(ids_posizioni))).all()
        if ids_posizioni
        else []
    )
    scambi = db.scalars(
        select(Scambio).where(or_(Scambio.proponente_id == uid, Scambio.destinatario_id == uid))
    ).all()
    ids_scambi = [s.id for s in scambi]
    carte_scambi = (
        db.scalars(select(CartaScambio).where(CartaScambio.scambio_id.in_(ids_scambi))).all()
        if ids_scambi
        else []
    )

    def nome_di(utente_id: int) -> str | None:
        altro = db.get(Utente, utente_id)
        return altro.username if altro else None

    amicizie = db.scalars(
        select(Amicizia).where(or_(Amicizia.richiedente_id == uid, Amicizia.destinatario_id == uid))
    ).all()
    blocchi = db.scalars(select(Blocco).where(Blocco.bloccante_id == uid)).all()

    return {
        "esportato_il": datetime.now().astimezone().isoformat(),
        "profilo": {
            "email": utente.email,
            "nome": utente.nome,
            "username": utente.username,
            "creato_il": _valore(utente.creato_il),
            "giochi": utente.giochi,
            "lingue_preferite": utente.lingue_preferite,
            "termini_accettati_il": _valore(utente.termini_accettati_il),
            "versione_termini": utente.versione_termini,
        },
        "foto_profilo": _righe(sue(FotoProfilo)),
        "privacy": _righe(sue(ImpostazioniPrivacy)),
        "ubicazioni": _righe(sue(Ubicazione)),
        "portafoglio": _righe(posizioni),
        "vendite": _righe(vendite),
        "wishlist": _righe(sue(DesiderioWishlist)),
        "link_lista_fiera": _righe(sue(CondivisioneFiera)),
        "amici": [
            {
                "con": nome_di(a.destinatario_id if a.richiedente_id == uid else a.richiedente_id),
                "stato": a.stato,
                "richiesta_da_me": a.richiedente_id == uid,
                "creata_il": _valore(a.creata_il),
            }
            for a in amicizie
        ],
        "bloccati": [
            {"username": nome_di(b.bloccato_id), "creato_il": _valore(b.creato_il)} for b in blocchi
        ],
        "scambi": _righe(scambi),
        "carte_negli_scambi": _righe(carte_scambi),
        "eventi_scambi": _righe(sue(EventoScambio)),
        "notifiche": _righe(sue(Notifica)),
        "preferenze_notifiche": _righe(sue(PreferenzeNotifiche)),
        "dispositivi_notifiche": [
            {"dispositivo": i.dispositivo, "creata_il": _valore(i.creata_il)}
            for i in sue(IscrizionePush)
        ],
    }
