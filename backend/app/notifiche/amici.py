"""Avvisi tra amici: richiesta d'amicizia, richiesta accettata, scambi e doppioni che cerchi.

Ogni avviso è una notifica nella campanella e, se l'utente le ha attive, una push. Ognuno ha il
suo interruttore nelle preferenze. Per non fare spam, gli avvisi dello stesso tipo e dello stesso
amico che arrivano finché il primo non è letto si fondono in una notifica sola ("Marco ha 3
doppioni che cerchi") e la push sostituisce la precedente invece di accumularsi.
"""

from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db.modelli import Amicizia, DesiderioWishlist, Notifica, Utente
from app.inviti import ci_sono_blocchi
from app.notifiche.avvisi import preferenze_di
from app.notifiche.push import InviaPush, MessaggioPush, invia_a_utente, invia_push

# Quale interruttore governa ogni tipo di notifica tra amici.
INTERRUTTORE = {
    "amicizia": "amicizie",
    "amicizia_accettata": "amicizie",
    "scambio": "scambi",
    "doppioni": "doppioni_amici",
}


def nome_di(utente: Utente) -> str:
    return utente.nome or utente.username or "Un amico"


def avvisa(
    db: Session,
    destinatario_id: int,
    tipo: str,
    titolo: str,
    testo: str,
    url: str,
    *,
    gruppo: str | None = None,
    carta_id: int | None = None,
    testo_gruppo: Callable[[int], tuple[str, str]] | None = None,
    invia: InviaPush = invia_push,
) -> Notifica | None:
    """Crea (o aggiorna, se c'è già una non letta dello stesso gruppo) la notifica e manda la push.

    Non fa commit. Restituisce None se l'utente ha spento questo tipo di avviso.
    `testo_gruppo(n)` dà (titolo, testo) per n eventi raggruppati.
    """
    preferenze = preferenze_di(db, destinatario_id)
    if not getattr(preferenze, INTERRUTTORE[tipo]):
        return None

    notifica = None
    if gruppo is not None:
        notifica = db.scalar(
            select(Notifica).where(
                Notifica.utente_id == destinatario_id,
                Notifica.gruppo == gruppo,
                Notifica.letta_il.is_(None),
            )
        )
    if notifica is not None and testo_gruppo is not None:
        notifica.n += 1
        notifica.titolo, notifica.testo = testo_gruppo(notifica.n)
        # Torna in cima alla campanella: è la novità più recente.
        notifica.creata_il = datetime.now(UTC)
    else:
        notifica = Notifica(
            utente_id=destinatario_id,
            tipo=tipo,
            titolo=titolo,
            testo=testo,
            url=url,
            carta_id=carta_id,
            gruppo=gruppo,
        )
        db.add(notifica)

    if preferenze.push:
        invia_a_utente(
            db,
            destinatario_id,
            MessaggioPush(
                notifica.titolo, notifica.testo, url, gruppo or f"{tipo}-{destinatario_id}"
            ),
            invia,
        )
    return notifica


def amici_di(db: Session, utente_id: int) -> list[Utente]:
    """Gli amici (amicizia accettata) di un utente, senza blocchi."""
    righe = db.scalars(
        select(Amicizia).where(
            Amicizia.stato == "accettata",
            or_(Amicizia.richiedente_id == utente_id, Amicizia.destinatario_id == utente_id),
        )
    ).all()
    amici = [r.destinatario if r.richiedente_id == utente_id else r.richiedente for r in righe]
    return [a for a in amici if a.attivo and not ci_sono_blocchi(db, utente_id, a.id)]


def ha_amici(db: Session, utente_id: int) -> bool:
    return (
        db.scalar(
            select(Amicizia.id)
            .where(
                Amicizia.stato == "accettata",
                or_(Amicizia.richiedente_id == utente_id, Amicizia.destinatario_id == utente_id),
            )
            .limit(1)
        )
        is not None
    )


def avvisa_doppioni(
    db: Session, utente: Utente, carte_nuove: set[int], *, invia: InviaPush = invia_push
) -> int:
    """Avvisa gli amici che cercano una carta che `utente` ha appena messo tra i doppioni.

    Solo se `utente` mostra i doppioni agli amici (o a tutti): altrimenti l'avviso rivelerebbe
    un dato privato. Restituisce quante notifiche ha creato o aggiornato. Non fa commit.
    """
    livello = utente.privacy.doppioni if utente.privacy else "io"
    if not carte_nuove or livello == "io":
        return 0
    n = 0
    nome = nome_di(utente)
    url = f"/u/{utente.username}" if utente.username else "/amici"
    for amico in amici_di(db, utente.id):
        cercate = set(
            db.scalars(
                select(DesiderioWishlist.carta_id).where(
                    DesiderioWishlist.utente_id == amico.id,
                    DesiderioWishlist.carta_id.in_(carte_nuove),
                )
            )
        )
        for _ in cercate:
            if avvisa(
                db,
                amico.id,
                "doppioni",
                f"{nome} ha un doppione che cerchi",
                "Dai un'occhiata ai suoi doppioni.",
                url,
                gruppo=f"doppioni:{utente.id}",
                testo_gruppo=lambda k, nome=nome: (
                    f"{nome} ha {k} doppioni che cerchi",
                    "Dai un'occhiata ai suoi doppioni.",
                ),
                invia=invia,
            ):
                n += 1
    return n
