"""Scarica da CardTrader un set di un gioco (carte e offerte) e ne stampa un riepilogo.

Esempi (da eseguire nella cartella backend, con il token nel file .env):

    python -m scripts.scarica_set --lista
    python -m scripts.scarica_set --set op01

I file scaricati vanno in backend/dati_scaricati/ (ignorata da Git).
"""

import argparse
import json
import statistics
import sys
from collections import Counter
from pathlib import Path

from app.cardtrader.client import ClientCardTrader, ErroreCardTrader
from app.domain.regole import normalizza_testo

CARTELLA_DATI = Path(__file__).resolve().parents[1] / "dati_scaricati"


def trova_gioco(giochi: list[dict], richiesto: str) -> dict:
    chiave = normalizza_testo(richiesto)
    for gioco in giochi:
        nomi = (gioco.get("name", ""), gioco.get("display_name", ""))
        if any(chiave in normalizza_testo(n) for n in nomi):
            return gioco
    elenco = ", ".join(g.get("display_name") or g.get("name", "?") for g in giochi)
    raise ErroreCardTrader(f"Gioco '{richiesto}' non trovato. Giochi disponibili: {elenco}")


def trova_set(espansioni: list[dict], richiesto: str) -> dict:
    chiave = normalizza_testo(richiesto)
    esatti = [e for e in espansioni if normalizza_testo(e.get("code", "")) == chiave]
    if esatti:
        return esatti[0]
    simili = [e for e in espansioni if chiave in normalizza_testo(e.get("name", ""))]
    if len(simili) == 1:
        return simili[0]
    codici = ", ".join(f"{e['code']} ({e['name']})" for e in (simili or espansioni))
    raise ErroreCardTrader(f"Set '{richiesto}' non trovato o ambiguo. Possibili: {codici}")


def _proprieta(offerta: dict) -> dict:
    props = offerta.get("properties_hash") or {}
    lingua = next((v for k, v in props.items() if k.endswith("language")), None)
    foil = next((v for k, v in props.items() if "foil" in k), None)
    return {"lingua": lingua, "condizione": props.get("condition"), "foil": foil}


def _prezzi_euro(offerte: list[dict]) -> list[float]:
    return [
        o["price"]["cents"] / 100
        for o in offerte
        if o.get("price", {}).get("currency") == "EUR" and "cents" in o.get("price", {})
    ]


def riassumi(
    blueprint: list[dict], offerte_tutte: dict[str, list[dict]], offerte_it: dict[str, list[dict]]
) -> dict:
    """Numeri utili per capire quanto è ricco il set e che dati arrivano."""
    piatte = [o for lista in offerte_tutte.values() for o in lista]
    piatte_it = [o for lista in offerte_it.values() for o in lista]
    props = [_proprieta(o) for o in piatte]
    prezzi_it = _prezzi_euro(piatte_it)
    return {
        "carte": len(blueprint),
        "carte_con_offerte": sum(1 for v in offerte_tutte.values() if v),
        "carte_con_offerte_it": sum(1 for v in offerte_it.values() if v),
        "offerte": len(piatte),
        "offerte_it": len(piatte_it),
        "valute": dict(Counter(o.get("price", {}).get("currency") for o in piatte)),
        "lingue": dict(Counter(p["lingua"] for p in props)),
        "condizioni": dict(Counter(p["condizione"] for p in props)),
        "foil": dict(Counter(p["foil"] for p in props)),
        "paesi_venditori": dict(Counter((o.get("user") or {}).get("country_code") for o in piatte)),
        "gradate": sum(1 for o in piatte if o.get("graded")),
        "bundle": sum(1 for o in piatte if (o.get("bundle_size") or 1) > 1),
        "prezzo_it_eur": {
            "min": min(prezzi_it) if prezzi_it else None,
            "mediana": statistics.median(prezzi_it) if prezzi_it else None,
            "max": max(prezzi_it) if prezzi_it else None,
        },
        "chiavi_proprieta": sorted({k for o in piatte for k in (o.get("properties_hash") or {})}),
    }


def _salva(percorso: Path, dati: object) -> None:
    percorso.parent.mkdir(parents=True, exist_ok=True)
    percorso.write_text(json.dumps(dati, ensure_ascii=False, indent=2), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--gioco", default="one piece", help="nome del gioco (default: one piece)")
    parser.add_argument("--set", dest="set_richiesto", help="codice o nome del set")
    parser.add_argument("--lista", action="store_true", help="mostra i set del gioco ed esci")
    args = parser.parse_args(argv)

    with ClientCardTrader() as ct:
        gioco = trova_gioco(ct.giochi(), args.gioco)
        espansioni = [e for e in ct.espansioni() if e["game_id"] == gioco["id"]]
        nome_gioco = gioco.get("display_name") or gioco["name"]

        if args.lista or not args.set_richiesto:
            print(f"{nome_gioco} (id {gioco['id']}): {len(espansioni)} set")
            for e in sorted(espansioni, key=lambda x: x["code"]):
                print(f"  {e['code']:<12} {e['name']}  (id {e['id']})")
            return 0

        espansione = trova_set(espansioni, args.set_richiesto)
        print(f"Scarico {espansione['name']} ({espansione['code']}) di {nome_gioco}...")
        blueprint = ct.blueprint(espansione["id"])
        offerte_tutte = ct.offerte(expansion_id=espansione["id"])
        offerte_it = ct.offerte(expansion_id=espansione["id"], lingua="it")

    cartella = CARTELLA_DATI / normalizza_testo(nome_gioco).replace(" ", "_") / espansione["code"]
    _salva(cartella / "blueprints.json", blueprint)
    _salva(cartella / "offerte_tutte.json", offerte_tutte)
    _salva(cartella / "offerte_it.json", offerte_it)
    riepilogo = riassumi(blueprint, offerte_tutte, offerte_it)
    _salva(cartella / "riepilogo.json", riepilogo)

    print(json.dumps(riepilogo, ensure_ascii=False, indent=2))
    print(f"\nFile salvati in {cartella}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ErroreCardTrader as errore:
        print(f"Errore: {errore}", file=sys.stderr)
        sys.exit(1)
