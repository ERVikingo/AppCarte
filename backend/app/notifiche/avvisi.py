"""Controllo delle soglie: avvisa quando una carta della wishlist scende sotto il prezzo target.

Gira dopo l'aggiornamento giornaliero dei prezzi (scripts/scheduler.py), perché i prezzi
cambiano una volta al giorno; si può lanciare anche a mano con `python -m scripts.avvisi`.

Una carta avvisa una volta sola finché resta sotto il target. Avvisa di nuovo se scende ancora
di almeno il 10% rispetto all'ultimo avviso (se l'utente lo vuole), oppure dopo essere tornata
sopra il target. Ogni avviso diventa una notifica nell'app; poi parte la push sui dispositivi
iscritti e, se l'utente l'ha chiesto, un'email con il riepilogo.
"""

import logging
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.wishlist import _con_prezzi
from app.config import url_app
from app.db.modelli import (
    Carta,
    DesiderioWishlist,
    Notifica,
    PreferenzeNotifiche,
    Utente,
)
from app.domain.regole import regole
from app.notifiche.push import InviaPush, MessaggioPush, invia_a_utente, invia_push
from app.posta import invia_email

log = logging.getLogger(__name__)

# Un nuovo avviso se il prezzo scende ancora di questa quota rispetto all'ultimo avviso.
NUOVO_RIBASSO = Decimal("0.90")
# Oltre questo numero di avvisi nello stesso giro, una sola push di riepilogo.
MAX_PUSH_SINGOLE = 3

# (destinatario, oggetto, testo) -> partita o no: i test ne passano una finta.
InviaEmail = Callable[[str, str, str], bool]


@dataclass
class Avviso:
    voce_id: int
    carta_id: int
    titolo: str
    testo: str


@dataclass
class EsitoAvvisi:
    controllate: int = 0
    avvisi: int = 0
    push: int = 0
    email: int = 0
    riarmate: int = 0  # tornate sopra il target: avviseranno di nuovo
    per_utente: dict[int, list[Avviso]] = field(default_factory=dict)


def euro(valore: Decimal) -> str:
    testo = f"{valore:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{testo} €"


def preferenze_di(db: Session, utente_id: int) -> PreferenzeNotifiche:
    """Le preferenze dell'utente; senza riga, quelle predefinite (non salvate)."""
    preferenze = db.get(PreferenzeNotifiche, utente_id)
    if preferenze is None:
        preferenze = PreferenzeNotifiche(
            utente_id=utente_id,
            avvisi_prezzo=True,
            nuovi_ribassi=True,
            push=True,
            email=False,
            amicizie=True,
            scambi=True,
            doppioni_amici=True,
        )
    return preferenze


def _nome_lingua(codice: str | None) -> str:
    if codice is None:
        return "qualsiasi lingua"
    return next((v.nome for v in regole().lingue if v.codice == codice), codice)


def _testo(desiderio, ancora: bool) -> tuple[str, str]:
    attuale, target = desiderio.prezzo_attuale, desiderio.prezzo_target
    nome = f"{desiderio.nome} foil" if desiderio.foil else desiderio.nome
    titolo = f"{nome} è sceso ancora" if ancora else f"{nome} è sotto il tuo prezzo"
    dettagli = [_nome_lingua(desiderio.lingua_prezzo), desiderio.condizione or "NM"]
    testo = f"Oggi {euro(attuale)}, il tuo target è {euro(target)} · {' '.join(dettagli)}"
    return titolo, testo


def controlla_soglie(
    db: Session,
    *,
    invia: InviaPush = invia_push,
    invia_mail: InviaEmail = invia_email,
    adesso: datetime | None = None,
) -> EsitoAvvisi:
    adesso = adesso or datetime.now(UTC)
    esito = EsitoAvvisi()
    voci = list(
        db.scalars(
            select(DesiderioWishlist)
            .join(Utente, Utente.id == DesiderioWishlist.utente_id)
            .where(DesiderioWishlist.prezzo_target.is_not(None), Utente.attivo.is_(True))
            .options(joinedload(DesiderioWishlist.carta).joinedload(Carta.set_carte))
            .order_by(DesiderioWishlist.utente_id, DesiderioWishlist.id)
        ).unique()
    )
    per_utente: dict[int, list[DesiderioWishlist]] = defaultdict(list)
    for voce in voci:
        per_utente[voce.utente_id].append(voce)

    for utente_id, sue in per_utente.items():
        preferenze = preferenze_di(db, utente_id)
        avvisi: list[Avviso] = []
        for voce, desiderio in zip(sue, _con_prezzi(db, sue), strict=True):
            esito.controllate += 1
            attuale = desiderio.prezzo_attuale
            if attuale is None:
                continue  # senza prezzo non si decide niente: lo stato resta com'è
            if not desiderio.sotto_target:
                if voce.avvisato_il is not None:
                    voce.avvisato_il = voce.prezzo_avvisato = None
                    esito.riarmate += 1
                continue
            if not preferenze.avvisi_prezzo:
                continue
            ancora = voce.avvisato_il is not None
            if ancora and not (
                preferenze.nuovi_ribassi
                and voce.prezzo_avvisato is not None
                and attuale <= voce.prezzo_avvisato * NUOVO_RIBASSO
            ):
                continue
            titolo, testo = _testo(desiderio, ancora)
            db.add(
                Notifica(
                    utente_id=utente_id,
                    tipo="prezzo",
                    titolo=titolo,
                    testo=testo,
                    url=f"/carta/{voce.carta_id}",
                    carta_id=voce.carta_id,
                )
            )
            voce.avvisato_il, voce.prezzo_avvisato = adesso, attuale
            avvisi.append(Avviso(voce.id, voce.carta_id, titolo, testo))

        if avvisi:
            esito.avvisi += len(avvisi)
            esito.per_utente[utente_id] = avvisi
            if preferenze.push:
                esito.push += _manda_push(db, utente_id, avvisi, invia)
            if preferenze.email:
                utente = db.get(Utente, utente_id)
                if utente is not None and invia_mail(utente.email, *_email(avvisi)):
                    esito.email += 1
        db.commit()  # utente per utente: un errore dopo non fa perdere gli avvisi già dati

    log.info(
        "Controllo soglie: %s voci, %s avvisi, %s push, %s email, %s riarmate",
        esito.controllate,
        esito.avvisi,
        esito.push,
        esito.email,
        esito.riarmate,
    )
    return esito


def esegui_da_ambiente() -> EsitoAvvisi:
    """Controlla le soglie sul database del file .env (dopo l'import dei prezzi)."""
    from app.db.sessione import nuova_sessione

    with nuova_sessione() as db:
        return controlla_soglie(db)


def _manda_push(db: Session, utente_id: int, avvisi: list[Avviso], invia: InviaPush) -> int:
    if len(avvisi) <= MAX_PUSH_SINGOLE:
        return sum(
            invia_a_utente(
                db,
                utente_id,
                MessaggioPush(a.titolo, a.testo, f"/carta/{a.carta_id}", f"prezzo-{a.voce_id}"),
                invia,
            )
            for a in avvisi
        )
    messaggio = MessaggioPush(
        f"{len(avvisi)} carte sotto il tuo prezzo",
        ", ".join(a.titolo.split(" è ")[0] for a in avvisi[:4])
        + (" e altre" if len(avvisi) > 4 else ""),
        "/wishlist",
        "prezzo-riepilogo",
    )
    return invia_a_utente(db, utente_id, messaggio, invia)


def _email(avvisi: list[Avviso]) -> tuple[str, str]:
    oggetto = avvisi[0].titolo if len(avvisi) == 1 else f"{len(avvisi)} carte sotto il tuo prezzo"
    righe = [f"- {a.titolo}\n  {a.testo}\n  {url_app()}/carta/{a.carta_id}" for a in avvisi]
    testo = (
        "Novità dalla tua wishlist:\n\n"
        + "\n\n".join(righe)
        + f"\n\nPuoi cambiare gli avvisi dal profilo: {url_app()}/profilo"
    )
    return oggetto, testo
