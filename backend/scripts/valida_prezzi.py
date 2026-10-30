"""Validazione dei prezzi su un campione di carte: quanto è affidabile il "vale oggi" dell'app?

    python -m scripts.valida_prezzi [--carte 50] [--seme 42] [--uscita ../docs/validazione]

Sceglie un campione stratificato per rarità e lingua tra le carte con un prezzo, scarica le
offerte di oggi da CardTrader (API ufficiale) e confronta il valore mostrato dall'app con:

- **venditori italiani**: la stessa formula sulle sole offerte di chi vende dall'Italia;
- **annunci Vinted** abbinati alla carta: in vendita (prezzi richiesti in Italia) e venduti
  (le vendite italiane, da quando la scansione le tiene: 30/10/2026);
- **il giorno dopo**: quanto cambia il valore da un giorno all'altro (rumore);
- **formule alternative** (minimo, mediana di 5, mediana di tutte, ...), per vedere se una
  descrive meglio il mercato.

Tranne i venduti di Vinted sono prezzi richiesti, non vendite concluse. Scrive `campione.csv` e
`analisi.json` nella cartella di uscita. Gira su qualsiasi database: su quello di produzione ha
molti più annunci Vinted.
"""

import argparse
import csv
import random
import statistics
import sys
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from decimal import Decimal
from pathlib import Path

from sqlalchemy import func, select

from app.cardtrader.client import ClientCardTrader, ErroreCardTrader
from app.config import RADICE_PROGETTO  # noqa: F401  (carica il file .env)
from app.db.modelli import Annuncio, Carta, PrezzoGiornaliero
from app.db.sessione import nuova_sessione
from app.prezzi.riepilogo import prezzo_di_mercato

# Gruppi di rarità del campione e quante carte per gruppo (su 50).
STRATI = {
    "comuni": ({"Common", "Uncommon"}, 10),
    "rare": ({"Rare", "Leader"}, 9),
    "super rare": ({"Super Rare"}, 8),
    "segrete": ({"Secret Rare", "Special Rare", "Treasure Rare"}, 8),
    "alternate art": ({"Alternate Art"}, 8),
    "promo": ({"Promo"}, 7),
}
LINGUE = ("en", "ja")
LINGUA_CT = {"en": "en", "ja": "jp"}  # come la scrive CardTrader
MINIMO_OFFERTE_IT = 3


def mediana(valori):
    return Decimal(statistics.median(valori)).quantize(Decimal("0.01")) if valori else None


def mediana_piu_basse(prezzi, n):
    return mediana(sorted(prezzi)[:n]) if prezzi else None


# Le formule a confronto: tutte su offerte Near Mint, non gradate, una copia.
FORMULE = {
    "app (mediana 3 più basse)": lambda p: prezzo_di_mercato(p) if p else None,
    "minimo": lambda p: min(p) if p else None,
    "mediana 5 più basse": lambda p: mediana_piu_basse(p, 5),
    "mediana di tutte (max 25)": lambda p: mediana(p),
    "seconda più bassa": lambda p: sorted(p)[1] if len(p) >= 2 else (p[0] if p else None),
}


@dataclass
class Riga:
    strato: str
    carta_id: int
    codice: str
    nome: str
    versione: str | None
    rarita: str | None
    lingua: str
    valore_app: Decimal  # il "vale oggi" salvato dall'import (prezzo_mercato)
    data_app: str
    n_offerte_oggi: int = 0
    n_offerte_it: int = 0
    formule: dict = field(default_factory=dict)  # formula -> valore di oggi (tutti i venditori)
    mercato_it: Decimal | None = None  # formula dell'app sui soli venditori italiani
    n_vinted: int = 0
    vinted_mediana: Decimal | None = None
    n_venduti: int = 0  # annunci Vinted venduti (stato "venduto")
    venduti_mediana: Decimal | None = None


def scegli_campione(db, n_carte: int, seme: int) -> list[Riga]:
    """Un campione stratificato e ripetibile (stesso seme, stesso campione)."""
    ultima = db.scalar(
        select(func.max(PrezzoGiornaliero.data)).where(
            PrezzoGiornaliero.prezzo_mercato.is_not(None)
        )
    )
    righe = db.execute(
        select(PrezzoGiornaliero, Carta)
        .join(Carta, Carta.id == PrezzoGiornaliero.carta_id)
        .where(
            PrezzoGiornaliero.data == ultima,
            PrezzoGiornaliero.condizione == "NM",
            PrezzoGiornaliero.fonte == "cardtrader",
            PrezzoGiornaliero.prezzo_mercato.is_not(None),
            PrezzoGiornaliero.lingua.in_(LINGUE),
            Carta.tipo == "carta",
            Carta.cardtrader_id.is_not(None),
        )
    ).all()
    # Le carte con annunci Vinted abbinati entrano per prime: danno il confronto italiano.
    con_vinted = set(db.scalars(select(Annuncio.carta_id).where(Annuncio.carta_id.is_not(None))))
    caso = random.Random(seme)
    per_strato: dict[str, list] = defaultdict(list)
    for prezzo, carta in righe:
        for nome, (rarita, _) in STRATI.items():
            if carta.rarita in rarita:
                per_strato[nome].append((prezzo, carta))
    scala = n_carte / sum(q for _, q in STRATI.values())
    campione = []
    for nome, (_, quante) in STRATI.items():
        candidati = per_strato[nome]
        caso.shuffle(candidati)
        candidati.sort(key=lambda pc: pc[1].id not in con_vinted)  # stabile: resta il caso
        scelti, viste = [], set()
        # Metà inglese e metà giapponese, una lingua per carta.
        for lingua in LINGUE * 99:
            if len(scelti) >= round(quante * scala):
                break
            pc = next(
                (pc for pc in candidati if pc[0].lingua == lingua and pc[1].id not in viste), None
            )
            if pc is None:
                continue
            viste.add(pc[1].id)
            scelti.append(pc)
        for prezzo, carta in scelti:
            campione.append(
                Riga(
                    strato=nome,
                    carta_id=carta.id,
                    codice=carta.codice,
                    nome=carta.nome,
                    versione=carta.versione,
                    rarita=carta.rarita,
                    lingua=prezzo.lingua,
                    valore_app=prezzo.prezzo_mercato,
                    data_app=prezzo.data.isoformat(),
                )
            )
    return campione


def offerte_oggi(ct: ClientCardTrader, blueprint_id: int, lingua: str):
    """(prezzi di tutti, prezzi dei venditori italiani) Near Mint, non gradate, una copia."""
    dati = ct.offerte(blueprint_id=blueprint_id, lingua=LINGUA_CT[lingua])
    tutte, italiane = [], []
    for o in dati.get(str(blueprint_id), []):
        proprieta = o.get("properties_hash") or {}
        if (
            o.get("graded")
            or (o.get("bundle_size") or 1) != 1
            or o.get("on_vacation")
            or proprieta.get("condition") not in ("Near Mint", "Mint")
            or proprieta.get("onepiece_language") != LINGUA_CT[lingua]
            or (o.get("price") or {}).get("currency") != "EUR"
        ):
            continue
        prezzo = Decimal(o["price"]["cents"]) / 100
        tutte.append(prezzo)
        if (o.get("user") or {}).get("country_code") == "IT":
            italiane.append(prezzo)
    return tutte, italiane


def annunci_vinted(db, carta_id: int, lingua: str, stato: str = "in_vendita") -> list[Decimal]:
    """Prezzi degli annunci Vinted abbinati alla carta nella stessa lingua (lingua dichiarata),
    in vendita o venduti."""
    return [
        a.prezzo + (a.spedizione or 0)
        for a in db.scalars(
            select(Annuncio).where(
                Annuncio.carta_id == carta_id,
                Annuncio.lingua == lingua,
                Annuncio.piattaforma == "vinted_it",
                Annuncio.stato == stato,
                Annuncio.scartato_motivo.is_(None),
                Annuncio.prezzo.is_not(None),
            )
        )
    ]


def scostamento(stima, riferimento):
    """Scostamento percentuale della stima dal riferimento (positivo = stima più alta)."""
    if stima is None or riferimento is None or riferimento == 0:
        return None
    return float((stima - riferimento) / riferimento * 100)


def statistiche(scarti: list[float]) -> dict:
    if not scarti:
        return {"n": 0}
    assoluti = [abs(s) for s in scarti]
    return {
        "n": len(scarti),
        "errore_medio_%": round(statistics.mean(assoluti), 1),
        "errore_mediano_%": round(statistics.median(assoluti), 1),
        "distorsione_%": round(statistics.median(scarti), 1),  # mediana degli scarti con segno
        "entro_20%": round(100 * sum(a <= 20 for a in assoluti) / len(assoluti)),
    }


def analizza(righe: list[Riga]) -> dict:
    formule = list(FORMULE)
    risultato = {
        "vs_italiani": {},
        "vs_vinted": {},
        "vs_venduti": {},
        "stabilita": {},
        "per_strato": {},
    }
    for f in formule:
        risultato["vs_italiani"][f] = statistiche(
            [
                s
                for r in righe
                if r.n_offerte_it >= MINIMO_OFFERTE_IT
                and (s := scostamento(r.formule.get(f), r.mercato_it)) is not None
            ]
        )
        risultato["vs_venduti"][f] = statistiche(
            [
                s
                for r in righe
                if r.n_venduti
                and (s := scostamento(r.formule.get(f), r.venduti_mediana)) is not None
            ]
        )
        risultato["vs_vinted"][f] = statistiche(
            [
                s
                for r in righe
                if r.n_vinted and (s := scostamento(r.formule.get(f), r.vinted_mediana)) is not None
            ]
        )
        # Rumore: quanto si sposta la formula tra il giorno dell'import e oggi. Per l'app si
        # confronta il valore salvato; per le altre non c'è il valore di ieri, solo per l'app.
    risultato["stabilita"] = statistiche(
        [
            s
            for r in righe
            if (s := scostamento(r.formule.get("app (mediana 3 più basse)"), r.valore_app))
            is not None
        ]
    )
    for strato in STRATI:
        del_gruppo = [r for r in righe if r.strato == strato]
        risultato["per_strato"][strato] = {
            "carte": len(del_gruppo),
            "vs_italiani": statistiche(
                [
                    s
                    for r in del_gruppo
                    if r.n_offerte_it >= MINIMO_OFFERTE_IT
                    and (s := scostamento(r.formule.get("app (mediana 3 più basse)"), r.mercato_it))
                    is not None
                ]
            ),
            "stabilita": statistiche(
                [
                    s
                    for r in del_gruppo
                    if (s := scostamento(r.formule.get("app (mediana 3 più basse)"), r.valore_app))
                    is not None
                ]
            ),
        }
    return risultato


def scrivi_csv(righe: list[Riga], percorso: Path) -> None:
    with percorso.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(
            [
                "strato",
                "codice",
                "nome",
                "versione",
                "rarita",
                "lingua",
                "valore_app",
                "data_app",
                "app_oggi",
                "minimo_oggi",
                "mediana_5",
                "mediana_tutte",
                "n_offerte",
                "n_offerte_it",
                "mercato_it",
                "n_vinted",
                "vinted_mediana",
                "n_venduti",
                "venduti_mediana",
            ]
        )
        for r in righe:
            f_ = r.formule
            w.writerow(
                [
                    r.strato,
                    r.codice,
                    r.nome,
                    r.versione or "",
                    r.rarita or "",
                    r.lingua,
                    r.valore_app,
                    r.data_app,
                    f_.get("app (mediana 3 più basse)") or "",
                    f_.get("minimo") or "",
                    f_.get("mediana 5 più basse") or "",
                    f_.get("mediana di tutte (max 25)") or "",
                    r.n_offerte_oggi,
                    r.n_offerte_it,
                    r.mercato_it or "",
                    r.n_vinted,
                    r.vinted_mediana or "",
                    r.n_venduti,
                    r.venduti_mediana or "",
                ]
            )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--carte", type=int, default=50)
    parser.add_argument("--seme", type=int, default=42)
    parser.add_argument("--uscita", type=Path, default=Path("../docs/validazione"))
    args = parser.parse_args()
    args.uscita.mkdir(parents=True, exist_ok=True)

    with nuova_sessione() as db:
        righe = scegli_campione(db, args.carte, args.seme)
        blueprint = {
            c.id: c.cardtrader_id
            for c in db.scalars(select(Carta).where(Carta.id.in_({r.carta_id for r in righe})))
        }
        for r in righe:
            vinted = annunci_vinted(db, r.carta_id, r.lingua)
            r.n_vinted, r.vinted_mediana = len(vinted), mediana(vinted)
            venduti = annunci_vinted(db, r.carta_id, r.lingua, stato="venduto")
            r.n_venduti, r.venduti_mediana = len(venduti), mediana(venduti)

    with ClientCardTrader() as ct:
        for r in righe:
            try:
                tutte, italiane = offerte_oggi(ct, blueprint[r.carta_id], r.lingua)
            except ErroreCardTrader as errore:
                print(f"{r.codice}: {errore}", file=sys.stderr)
                continue
            r.n_offerte_oggi, r.n_offerte_it = len(tutte), len(italiane)
            r.formule = {nome: f(tutte) for nome, f in FORMULE.items()}
            r.mercato_it = prezzo_di_mercato(italiane) if italiane else None

    scrivi_csv(righe, args.uscita / "campione.csv")
    analisi = analizza(righe)
    (args.uscita / "analisi.json").write_text(
        __import__("json").dumps(
            {"analisi": analisi, "righe": [asdict(r) for r in righe]}, default=str, indent=1
        ),
        encoding="utf-8",
    )
    print(__import__("json").dumps(analisi, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
