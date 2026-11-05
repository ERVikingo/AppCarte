"""Importazione ed esportazione del portafoglio in CSV.

Il formato è descritto in app/portafoglio/csv_acquisti.py. L'importazione è tutto o niente: se
anche una sola riga ha un errore non viene salvato nulla e si ricevono tutti gli errori con il
numero di riga, così si corregge il file una volta sola. Con `simulazione=true` si controlla il
file senza salvare.

Il file si manda come corpo della richiesta (`Content-Type: text/csv`), senza form multipart.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.accesso import utente_corrente
from app.api.carte import get_db
from app.api.portafoglio import (
    DatiAcquisto,
    controlla_lingua_della_carta,
    controlla_tipo_della_carta,
)
from app.db.modelli import TIPO_CARTA, Carta, PosizionePortafoglio, Ubicazione, Utente
from app.portafoglio import csv_acquisti
from app.portafoglio.csv_acquisti import ErroreCsv, ErroreRiga, RigaLetta

router = APIRouter(prefix="/api/portafoglio", tags=["portafoglio"])


class ErroreImportazione(BaseModel):
    riga: int  # numero di riga nel file; l'intestazione è la riga 1
    messaggio: str


class EsitoImportazione(BaseModel):
    simulazione: bool
    importati: int  # acquisti salvati (o che verrebbero salvati, in simulazione)
    ubicazioni_create: list[str]
    errori: list[ErroreImportazione]


@router.get("/export.csv")
def esporta_csv(
    utente: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    """Tutti gli acquisti dell'utente, uno per riga, in CSV (separatore `;`)."""
    posizioni = db.scalars(
        select(PosizionePortafoglio)
        .where(PosizionePortafoglio.utente_id == utente.id)
        .options(
            joinedload(PosizionePortafoglio.carta).joinedload(Carta.set_carte),
            joinedload(PosizionePortafoglio.ubicazione),
            joinedload(PosizionePortafoglio.vendite),
        )
        .order_by(PosizionePortafoglio.id)
    ).unique()
    righe = [
        {
            "carta_id": p.carta_id,
            "codice": p.carta.codice,
            "nome": p.carta.nome,
            "set": p.carta.set_carte.codice,
            "versione": p.carta.versione,
            "lingua": p.lingua,
            "condizione": p.condizione,
            "societa_grading": p.societa_grading,
            "voto": p.voto,
            "foil": "si" if p.foil else "",
            "quantita": p.quantita,
            "costo_unitario": p.costo_unitario,
            "spese": p.spese,
            "data_acquisto": p.data_acquisto,
            "ubicazione": p.ubicazione.nome if p.ubicazione else None,
            "note": p.note,
            "copie_vendute": sum(v.quantita for v in p.vendite),
        }
        for p in posizioni
    ]
    contenuto = "﻿" + csv_acquisti.scrivi(righe)  # il BOM fa riconoscere UTF-8 a Excel
    return Response(
        content=contenuto.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="portafoglio.csv"'},
    )


def _trova_carta(db: Session, riga: RigaLetta) -> Carta:
    if riga.carta_id is not None:
        carta = db.get(Carta, riga.carta_id)
        if carta is None:
            raise ValueError(f"La carta con carta_id {riga.carta_id} non esiste.")
        return carta
    candidate = db.scalars(
        select(Carta)
        .join(Carta.set_carte)
        .where(Carta.codice == (riga.codice or "").upper(), Carta.tipo == TIPO_CARTA)
        .options(joinedload(Carta.set_carte))
        .order_by(Carta.id)
    ).all()
    if riga.set:
        voluto = riga.set.lower()
        candidate = [
            c for c in candidate if voluto in (c.set_carte.codice.lower(), c.set_carte.nome.lower())
        ]
    if riga.versione:
        voluta = riga.versione.lower()
        candidate = [c for c in candidate if (c.versione or "").lower() == voluta]
    if not candidate:
        raise ValueError(
            f"Nessuna carta con codice «{riga.codice}» (con i set e la versione indicati)."
        )
    if len(candidate) > 1:
        elenco = ", ".join(
            f"carta_id {c.id} ({c.set_carte.codice}, {c.versione or 'standard'})"
            for c in candidate[:6]
        )
        raise ValueError(
            f"Il codice «{riga.codice}» ha più stampe: indica «carta_id» o «set» e «versione». "
            f"Possibili: {elenco}."
        )
    return candidate[0]


def _messaggio(errore: ValidationError) -> str:
    parti = []
    for e in errore.errors():
        campo = ".".join(str(c) for c in e["loc"])
        parti.append(f"{campo}: {e['msg'].removeprefix('Value error, ')}")
    return "; ".join(parti)


@router.post("/import", response_model=EsitoImportazione)
async def importa_csv(
    richiesta: Request,
    utente: Annotated[Utente, Depends(utente_corrente)],
    simulazione: Annotated[bool, Query(description="controlla il file senza salvare")] = False,
    db: Session = Depends(get_db),
):
    """Aggiunge gli acquisti di un CSV al portafoglio (tutto o niente)."""
    corpo = await richiesta.body()
    try:
        righe, errori = csv_acquisti.leggi(csv_acquisti.decodifica(corpo))
    except ErroreCsv as errore:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(errore)) from None

    ubicazioni = {
        u.nome.lower(): u
        for u in db.scalars(select(Ubicazione).where(Ubicazione.utente_id == utente.id))
    }
    nuove: dict[str, Ubicazione] = {}
    posizioni: list[PosizionePortafoglio] = []
    for riga in righe:
        try:
            carta = _trova_carta(db, riga)
            controlla_lingua_della_carta(carta, riga.lingua)
            ubicazione = None
            if riga.ubicazione:
                chiave = riga.ubicazione.lower()
                ubicazione = ubicazioni.get(chiave) or nuove.get(chiave)
                if ubicazione is None:
                    ubicazione = Ubicazione(utente_id=utente.id, nome=riga.ubicazione[:100])
                    nuove[chiave] = ubicazione
            dati = DatiAcquisto(
                carta_id=carta.id,
                quantita=riga.quantita,
                lingua=riga.lingua,
                condizione=riga.condizione,
                societa_grading=riga.societa_grading,
                voto=riga.voto,
                foil=riga.foil,
                costo_unitario=riga.costo_unitario,
                spese=riga.spese,
                data_acquisto=riga.data_acquisto,
                note=riga.note,
            )
            controlla_tipo_della_carta(carta, dati)
        except ValidationError as errore:
            errori.append(ErroreRiga(riga.numero, _messaggio(errore)))
            continue
        except ValueError as errore:
            errori.append(ErroreRiga(riga.numero, str(errore)))
            continue
        posizioni.append(
            PosizionePortafoglio(
                utente_id=utente.id,
                ubicazione=ubicazione,
                **dati.model_dump(exclude={"ubicazione_id"}),
            )
        )

    errori.sort(key=lambda e: e.riga)
    esito = EsitoImportazione(
        simulazione=simulazione,
        importati=0 if errori else len(posizioni),
        ubicazioni_create=sorted(u.nome for u in nuove.values()) if not errori else [],
        errori=[ErroreImportazione(riga=e.riga, messaggio=e.messaggio) for e in errori],
    )
    if errori:
        db.rollback()
        return JSONResponse(esito.model_dump(), status_code=status.HTTP_422_UNPROCESSABLE_CONTENT)
    if simulazione:
        db.rollback()
        return esito
    db.add_all(posizioni)
    db.commit()
    return esito
