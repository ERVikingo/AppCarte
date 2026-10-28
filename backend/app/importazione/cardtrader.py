"""Importa catalogo e prezzi di un gioco da CardTrader nel database.

L'importazione si può rilanciare quando si vuole: aggiorna le carte già presenti, aggiunge quelle
nuove e scrive il prezzo del giorno (se esiste già per oggi lo aggiorna). Rilanciata ogni giorno,
costruisce lo storico per i grafici.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.cardtrader.client import ClientCardTrader, ErroreCardTrader
from app.db.modelli import Carta, Gioco, PrezzoGiornaliero, SetCarte
from app.domain.regole import Regole, normalizza_testo, regole
from app.prezzi.riepilogo import riepiloga_offerte

FONTE = "cardtrader"

log = logging.getLogger(__name__)


@dataclass
class RisultatoSet:
    codice: str
    carte_nuove: int = 0
    carte_aggiornate: int = 0
    prezzi_nuovi: int = 0
    prezzi_aggiornati: int = 0
    prodotti_saltati: int = 0  # bustine, sleeves, box...: non sono carte singole


@dataclass
class RisultatoImportazione:
    set_importati: list[RisultatoSet] = field(default_factory=list)
    errori: dict[str, str] = field(default_factory=dict)


def trova_gioco_ct(giochi: list[dict], richiesto: str) -> dict:
    chiave = normalizza_testo(richiesto)
    for gioco in giochi:
        nomi = (gioco.get("name", ""), gioco.get("display_name", ""))
        if any(chiave in normalizza_testo(n) for n in nomi):
            return gioco
    elenco = ", ".join(g.get("display_name") or g.get("name", "?") for g in giochi)
    raise ErroreCardTrader(f"Gioco '{richiesto}' non trovato. Giochi disponibili: {elenco}")


def _codice_gioco(gioco_ct: dict, r: Regole) -> str:
    nome = gioco_ct.get("display_name") or gioco_ct["name"]
    riconosciuto = r.riconosci_gioco(nome).codice
    return riconosciuto or normalizza_testo(nome).replace(" ", "")


def _lingua_nostra(lingua_fonte: str, r: Regole) -> str:
    """Traduce il codice lingua della fonte (jp, kr, zh-CN) nel nostro (ja, ko, zh)."""
    return r.riconosci_lingua(lingua_fonte).codice or lingua_fonte.lower()


def _condizione_nostra(originale: str, r: Regole, senza_corrispondenza: set[str]) -> str | None:
    """Traduce la condizione di CardTrader (es. "Slightly Played") nella nostra (es. EX).

    Se CardTrader non indica la condizione, o ne usa una che non conosciamo, il risultato è None
    (nel secondo caso la condizione viene ricordata per segnalarla nel log).
    """
    if not originale:
        return None
    esito = r.condizione_da_fonte(FONTE, originale)
    if esito.codice is None:
        senza_corrispondenza.add(originale)
    return esito.codice


def _prima_proprieta(offerte: list[dict], chiave: str) -> str | None:
    for offerta in offerte:
        valore = (offerta.get("properties_hash") or {}).get(chiave)
        if valore:
            return valore
    return None


def _dati_carta(blueprint: dict, offerte: list[dict]) -> dict:
    """Campi della carta. Codice e rarità stanno nelle proprietà fisse, altrimenti nelle offerte."""
    fisse = blueprint.get("fixed_properties") or {}
    tcg = blueprint.get("tcg_player_id")
    return {
        "codice": fisse.get("collector_number")
        or _prima_proprieta(offerte, "collector_number")
        or "",
        "nome": blueprint["name"],
        "rarita": fisse.get("onepiece_rarity") or _prima_proprieta(offerte, "onepiece_rarity"),
        "versione": blueprint.get("version") or None,
        "immagine_url": blueprint.get("image_url"),
        "cardmarket_ids": blueprint.get("card_market_ids") or [],
        "tcgplayer_id": str(tcg) if tcg else None,
    }


def _upsert_gioco(db: Session, gioco_ct: dict, r: Regole) -> Gioco:
    gioco = db.scalar(select(Gioco).where(Gioco.cardtrader_id == gioco_ct["id"]))
    nome = gioco_ct.get("display_name") or gioco_ct["name"]
    if gioco is None:
        gioco = Gioco(codice=_codice_gioco(gioco_ct, r), nome=nome, cardtrader_id=gioco_ct["id"])
        db.add(gioco)
    else:
        gioco.nome = nome
    db.flush()
    return gioco


def _upsert_set(db: Session, gioco: Gioco, espansione: dict) -> SetCarte:
    set_carte = db.scalar(select(SetCarte).where(SetCarte.cardtrader_id == espansione["id"]))
    if set_carte is None:
        set_carte = SetCarte(
            gioco=gioco,
            codice=espansione["code"],
            nome=espansione["name"],
            cardtrader_id=espansione["id"],
        )
        db.add(set_carte)
    else:
        set_carte.codice = espansione["code"]
        set_carte.nome = espansione["name"]
    db.flush()
    return set_carte


def importa_set(
    ct: ClientCardTrader,
    db: Session,
    gioco: Gioco,
    espansione: dict,
    oggi: date,
    r: Regole | None = None,
    ids_categoria_carte: set[int] | None = None,
) -> RisultatoSet:
    """Importa carte e prezzi di un set. Non fa commit: lo fa chi chiama.

    Se `ids_categoria_carte` è indicato, gli articoli di altre categorie (bustine, sleeves,
    box...) non vengono importati.
    """
    r = r or regole()
    risultato = RisultatoSet(codice=espansione["code"])
    blueprint = ct.blueprint(espansione["id"])
    if ids_categoria_carte is not None:
        carte_singole = [b for b in blueprint if b.get("category_id") in ids_categoria_carte]
        risultato.prodotti_saltati = len(blueprint) - len(carte_singole)
        blueprint = carte_singole
    offerte = ct.offerte(expansion_id=espansione["id"])

    set_carte = _upsert_set(db, gioco, espansione)
    # Si cercano le carte in TUTTI i set: CardTrader a volte sposta una carta da un set a un altro
    carte = {
        c.cardtrader_id: c
        for c in db.scalars(
            select(Carta).where(Carta.cardtrader_id.in_([bp["id"] for bp in blueprint]))
        )
    }

    for bp in blueprint:
        offerte_carta = offerte.get(str(bp["id"]), [])
        dati = _dati_carta(bp, offerte_carta)
        carta = carte.get(bp["id"])
        if carta is None:
            carta = Carta(set_carte=set_carte, cardtrader_id=bp["id"], **dati)
            db.add(carta)
            carte[bp["id"]] = carta
            risultato.carte_nuove += 1
        else:
            if carta.set_id != set_carte.id:
                log.info("Carta %s spostata da CardTrader nel set %s", bp["id"], espansione["code"])
                carta.set_carte = set_carte
            # Non cancelliamo un codice o una rarità già noti se oggi la fonte non li dà.
            for campo, valore in dati.items():
                if valore not in (None, "", []):
                    setattr(carta, campo, valore)
            risultato.carte_aggiornate += 1
    db.flush()

    esistenti = {
        (p.carta_id, p.lingua, p.condizione_originale): p
        for p in db.scalars(
            select(PrezzoGiornaliero).where(
                PrezzoGiornaliero.carta_id.in_([c.id for c in carte.values()]),
                PrezzoGiornaliero.data == oggi,
                PrezzoGiornaliero.fonte == FONTE,
            )
        )
    }
    senza_corrispondenza: set[str] = set()
    for bp in blueprint:
        carta = carte[bp["id"]]
        for riepilogo in riepiloga_offerte(offerte.get(str(bp["id"]), [])):
            lingua = _lingua_nostra(riepilogo.lingua_fonte, r)
            condizione = _condizione_nostra(riepilogo.condizione_originale, r, senza_corrispondenza)
            prezzo = esistenti.get((carta.id, lingua, riepilogo.condizione_originale))
            if prezzo is None:
                db.add(
                    PrezzoGiornaliero(
                        carta=carta,
                        data=oggi,
                        lingua=lingua,
                        condizione=condizione,
                        condizione_originale=riepilogo.condizione_originale,
                        fonte=FONTE,
                        n_offerte=riepilogo.n_offerte,
                        prezzo_min=riepilogo.minimo,
                        prezzo_mediana=riepilogo.mediana,
                        prezzo_max=riepilogo.massimo,
                        prezzo_mercato=riepilogo.mercato,
                    )
                )
                risultato.prezzi_nuovi += 1
            else:
                prezzo.condizione = condizione
                prezzo.n_offerte = riepilogo.n_offerte
                prezzo.prezzo_min = riepilogo.minimo
                prezzo.prezzo_mediana = riepilogo.mediana
                prezzo.prezzo_max = riepilogo.massimo
                prezzo.prezzo_mercato = riepilogo.mercato
                risultato.prezzi_aggiornati += 1
    if senza_corrispondenza:
        log.warning(
            "Set %s: condizioni di CardTrader senza corrispondenza in condizioni.yaml (fonti): %s",
            espansione["code"],
            ", ".join(sorted(senza_corrispondenza)),
        )
    db.flush()
    return risultato


def importa_gioco(
    ct: ClientCardTrader,
    db: Session,
    nome_gioco: str,
    *,
    solo_set: str | None = None,
    oggi: date | None = None,
    avanzamento: Callable[[str], None] = lambda _: None,
) -> RisultatoImportazione:
    """Importa tutti i set di un gioco (o uno solo). Un set alla volta, con commit per set."""
    r = regole()
    oggi = oggi or date.today()
    gioco_ct = trova_gioco_ct(ct.giochi(), nome_gioco)
    espansioni = sorted(
        (e for e in ct.espansioni() if e["game_id"] == gioco_ct["id"]), key=lambda e: e["code"]
    )
    if solo_set:
        chiave = normalizza_testo(solo_set)
        espansioni = [e for e in espansioni if normalizza_testo(e["code"]) == chiave]
        if not espansioni:
            raise ErroreCardTrader(f"Set '{solo_set}' non trovato.")

    ids_carte = {
        c["id"]
        for c in ct.categorie(gioco_ct["id"])
        if normalizza_testo(c["name"]).endswith("single card")
    }
    if not ids_carte:
        raise ErroreCardTrader(
            f"Nessuna categoria 'Single Card' trovata per {nome_gioco}: "
            "senza non so distinguere le carte da bustine e accessori."
        )

    gioco = _upsert_gioco(db, gioco_ct, r)
    db.commit()

    risultato = RisultatoImportazione()
    for numero, espansione in enumerate(espansioni, start=1):
        etichetta = f"[{numero}/{len(espansioni)}] {espansione['code']}"
        try:
            parziale = importa_set(ct, db, gioco, espansione, oggi, r, ids_carte)
            db.commit()
        except (ErroreCardTrader, SQLAlchemyError) as errore:
            db.rollback()
            risultato.errori[espansione["code"]] = str(errore)
            avanzamento(f"{etichetta}: ERRORE {errore}")
            continue
        risultato.set_importati.append(parziale)
        avanzamento(
            f"{etichetta}: {parziale.carte_nuove} carte nuove, "
            f"{parziale.carte_aggiornate} aggiornate, "
            f"{parziale.prezzi_nuovi + parziale.prezzi_aggiornati} prezzi "
            f"({parziale.prodotti_saltati} prodotti non-carta saltati)"
        )
    return risultato
