"""API delle notifiche: la campanella dell'app, i dispositivi per le push e le preferenze.

Tutte richiedono l'accesso e vedono solo le notifiche e i dispositivi di chi fa la richiesta.
Gli avvisi di prezzo li crea il controllo delle soglie (app/notifiche/avvisi.py).
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, joinedload

from app.api.accesso import utente_corrente
from app.api.carte import get_db
from app.db.modelli import IscrizionePush, Notifica, PreferenzeNotifiche, Utente
from app.notifiche.avvisi import preferenze_di
from app.notifiche.push import InviaPush, MessaggioPush, get_invia_push, invia_a_utente
from app.notifiche.push import chiave_pubblica as chiave_pubblica_push

router = APIRouter(prefix="/api/notifiche", tags=["notifiche"])

# Un utente con tanti dispositivi è normale (telefono, tablet, PC); oltre è un abuso.
MAX_DISPOSITIVI = 20


class VoceNotifica(BaseModel):
    id: int
    tipo: str
    titolo: str
    testo: str
    url: str | None
    carta_id: int | None
    immagine_url: str | None
    n: int
    letta: bool
    creata_il: datetime


class Notifiche(BaseModel):
    n_non_lette: int
    notifiche: list[VoceNotifica]


class Preferenze(BaseModel):
    avvisi_prezzo: bool
    nuovi_ribassi: bool
    push: bool
    email: bool
    amicizie: bool
    scambi: bool
    doppioni_amici: bool


class StatoNotifiche(Preferenze):
    # Il server può mandare push (chiavi VAPID configurate)?
    push_disponibili: bool
    n_dispositivi: int


class ChiavePush(BaseModel):
    chiave: str | None


class ChiaviIscrizione(BaseModel):
    p256dh: str = Field(min_length=1, max_length=200)
    auth: str = Field(min_length=1, max_length=100)


class DatiIscrizione(BaseModel):
    endpoint: str = Field(max_length=1000)
    keys: ChiaviIscrizione
    dispositivo: str | None = Field(default=None, max_length=200)

    @field_validator("endpoint")
    @classmethod
    def _https(cls, endpoint: str) -> str:
        # I servizi push dei browser sono tutti https: altro non lo contattiamo.
        if not endpoint.startswith("https://"):
            raise ValueError("Indirizzo push non valido.")
        return endpoint


class DatiDisiscrizione(BaseModel):
    endpoint: str = Field(max_length=1000)


class EsitoProva(BaseModel):
    inviate: int


def _stato(db: Session, utente: Utente) -> StatoNotifiche:
    preferenze = preferenze_di(db, utente.id)
    n = db.scalar(
        select(func.count())
        .select_from(IscrizionePush)
        .where(IscrizionePush.utente_id == utente.id)
    )
    return StatoNotifiche(
        avvisi_prezzo=preferenze.avvisi_prezzo,
        nuovi_ribassi=preferenze.nuovi_ribassi,
        push=preferenze.push,
        email=preferenze.email,
        amicizie=preferenze.amicizie,
        scambi=preferenze.scambi,
        doppioni_amici=preferenze.doppioni_amici,
        push_disponibili=chiave_pubblica_push() is not None,
        n_dispositivi=n or 0,
    )


@router.get("", response_model=Notifiche)
def notifiche(
    utente: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
    limite: Annotated[int, Query(ge=1, le=100)] = 30,
):
    """Le notifiche più recenti e quante non sono ancora state lette."""
    righe = db.scalars(
        select(Notifica)
        .where(Notifica.utente_id == utente.id)
        .options(joinedload(Notifica.carta))
        .order_by(Notifica.creata_il.desc(), Notifica.id.desc())
        .limit(limite)
    ).all()
    non_lette = db.scalar(
        select(func.count())
        .select_from(Notifica)
        .where(Notifica.utente_id == utente.id, Notifica.letta_il.is_(None))
    )
    return Notifiche(
        n_non_lette=non_lette or 0,
        notifiche=[
            VoceNotifica(
                id=n.id,
                tipo=n.tipo,
                titolo=n.titolo,
                testo=n.testo,
                url=n.url,
                carta_id=n.carta_id,
                immagine_url=n.carta.immagine_url if n.carta else None,
                n=n.n,
                letta=n.letta_il is not None,
                creata_il=n.creata_il,
            )
            for n in righe
        ],
    )


@router.post("/lette", status_code=status.HTTP_204_NO_CONTENT)
def segna_lette(
    utente: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    """Segna come lette tutte le notifiche (quando l'utente apre la campanella)."""
    db.execute(
        update(Notifica)
        .where(Notifica.utente_id == utente.id, Notifica.letta_il.is_(None))
        .values(letta_il=datetime.now(UTC))
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/preferenze", response_model=StatoNotifiche)
def leggi_preferenze(
    utente: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    return _stato(db, utente)


@router.put("/preferenze", response_model=StatoNotifiche)
def salva_preferenze(
    dati: Preferenze,
    utente: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    preferenze = db.get(PreferenzeNotifiche, utente.id)
    if preferenze is None:
        preferenze = PreferenzeNotifiche(utente_id=utente.id)
        db.add(preferenze)
    for campo, valore in dati.model_dump().items():
        setattr(preferenze, campo, valore)
    db.commit()
    return _stato(db, utente)


@router.get("/push/chiave", response_model=ChiavePush)
def chiave_push():
    """La chiave pubblica con cui il browser si iscrive alle push (null se sono spente)."""
    return ChiavePush(chiave=chiave_pubblica_push())


@router.post("/push/iscrizioni", status_code=status.HTTP_201_CREATED, response_model=StatoNotifiche)
def iscrivi_dispositivo(
    dati: DatiIscrizione,
    utente: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    """Registra questo dispositivo per le push. Se lo stesso browser era di un altro account
    (cambio utente sullo stesso telefono) passa all'utente attuale."""
    iscrizione = db.scalar(select(IscrizionePush).where(IscrizionePush.endpoint == dati.endpoint))
    if iscrizione is None:
        n = db.scalar(
            select(func.count())
            .select_from(IscrizionePush)
            .where(IscrizionePush.utente_id == utente.id)
        )
        if (n or 0) >= MAX_DISPOSITIVI:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"Puoi ricevere le notifiche su al massimo {MAX_DISPOSITIVI} dispositivi.",
            )
        iscrizione = IscrizionePush(endpoint=dati.endpoint)
        db.add(iscrizione)
    iscrizione.utente_id = utente.id
    iscrizione.p256dh = dati.keys.p256dh
    iscrizione.auth = dati.keys.auth
    iscrizione.dispositivo = dati.dispositivo
    db.commit()
    return _stato(db, utente)


@router.post("/push/disiscrivi", status_code=status.HTTP_204_NO_CONTENT)
def disiscrivi_dispositivo(
    dati: DatiDisiscrizione,
    utente: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    iscrizione = db.scalar(
        select(IscrizionePush).where(
            IscrizionePush.endpoint == dati.endpoint, IscrizionePush.utente_id == utente.id
        )
    )
    if iscrizione is not None:
        db.delete(iscrizione)
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/prova", response_model=EsitoProva)
def notifica_di_prova(
    utente: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
    invia: InviaPush = Depends(get_invia_push),
):
    """Manda una notifica di prova a tutti i dispositivi dell'utente."""
    titolo, testo = "Notifiche attive", "Così ti arriveranno scambi, amicizie e avvisi di prezzo."
    db.add(Notifica(utente_id=utente.id, tipo="prova", titolo=titolo, testo=testo, url="/profilo"))
    inviate = invia_a_utente(
        db, utente.id, MessaggioPush(titolo, testo, "/profilo", "prova"), invia
    )
    db.commit()
    return EsitoProva(inviate=inviate)
