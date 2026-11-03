from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.carte import get_db
from app.db.modelli import Base, Carta, Gioco, PrezzoGiornaliero, SetCarte
from app.main import app

OGGI = date(2026, 10, 25)
IERI = date(2026, 10, 24)


def prezzo(carta, giorno, lingua, condizione, originale, n, mediana, fonte="cardtrader"):
    return PrezzoGiornaliero(
        carta=carta,
        data=giorno,
        lingua=lingua,
        condizione=condizione,
        condizione_originale=originale,
        fonte=fonte,
        n_offerte=n,
        prezzo_min=Decimal("0.11"),
        prezzo_mediana=Decimal(mediana),
        prezzo_max=Decimal("9.99"),
    )


@pytest.fixture
def db():
    motore = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(motore)
    with Session(motore) as sessione:
        gioco = Gioco(codice="onepiece", nome="One Piece", cardtrader_id=15)
        op01 = SetCarte(gioco=gioco, codice="op01", nome="OP-01: Romance Dawn")
        op02 = SetCarte(gioco=gioco, codice="op02", nome="OP-02: Paramount War")
        kid = Carta(
            set_carte=op01,
            codice="OP01-051",
            nome='Eustass"Captain"Kid',
            rarita="Super Rare",
            versione="Fixed Reprint",
            cardmarket_ids=[690858],
            tcgplayer_id="454575",
            cardtrader_id=244562,
        )
        law = Carta(set_carte=op01, codice="OP01-047", nome="Trafalgar Law", rarita="Super Rare")
        nami = Carta(set_carte=op02, codice="OP02-036", nome="Nami", rarita="Rare")
        senza_prezzi = Carta(set_carte=op02, codice="OP02-099", nome="Carta 100%_rara")
        sessione.add_all([gioco, op01, op02, kid, law, nami, senza_prezzi])
        sessione.add_all(
            [
                # Oggi: Kid ha Near Mint (due righe: Mint e Near Mint) e altre condizioni
                prezzo(kid, OGGI, "en", "NM", "Near Mint", 81, "1.08"),
                prezzo(kid, OGGI, "en", "NM", "Mint", 3, "9.99"),
                prezzo(kid, OGGI, "ja", "NM", "Near Mint", 96, "0.45"),
                prezzo(kid, OGGI, "en", "EX", "Slightly Played", 20, "0.80"),
                prezzo(kid, OGGI, "en", "GD", "Moderately Played", 5, "0.50"),
                # Ieri: lo storico
                prezzo(kid, IERI, "en", "NM", "Near Mint", 70, "1.20"),
                prezzo(law, OGGI, "en", "NM", "Near Mint", 88, "1.10"),
                prezzo(nami, OGGI, "en", "EX", "Slightly Played", 4, "0.30"),  # nessun NM
            ]
        )
        sessione.commit()
        yield sessione


@pytest.fixture
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_elenco_set_con_conteggio(client):
    r = client.get("/api/set")
    assert r.status_code == 200
    assert r.json() == [
        {"codice": "op01", "nome": "OP-01: Romance Dawn", "gioco": "onepiece", "n_carte": 2},
        {"codice": "op02", "nome": "OP-02: Paramount War", "gioco": "onepiece", "n_carte": 2},
    ]


def test_lista_carte_con_prezzi_near_mint(client):
    corpo = client.get("/api/carte").json()
    assert corpo["totale"] == 4
    assert corpo["ultimo_aggiornamento"] == "2026-10-25"
    per_codice = {c["codice"]: c for c in corpo["carte"]}
    # Per l'inglese vince la riga NM con più offerte (Near Mint 81, non Mint 3)
    assert per_codice["OP01-051"]["prezzi_nm"] == {"en": 1.08, "ja": 0.45}
    assert per_codice["OP01-047"]["prezzi_nm"] == {"en": 1.10}
    assert per_codice["OP02-036"]["prezzi_nm"] == {}  # ha prezzi, ma non Near Mint
    assert per_codice["OP01-051"]["set"] == {"codice": "op01", "nome": "OP-01: Romance Dawn"}


def test_lista_ordinata_per_set_e_codice(client):
    codici = [c["codice"] for c in client.get("/api/carte").json()["carte"]]
    assert codici == ["OP01-047", "OP01-051", "OP02-036", "OP02-099"]


def test_ricerca_per_nome_e_per_codice(client):
    assert [c["codice"] for c in client.get("/api/carte", params={"q": "law"}).json()["carte"]] == [
        "OP01-047"
    ]
    assert [
        c["nome"] for c in client.get("/api/carte", params={"q": "op02-036"}).json()["carte"]
    ] == ["Nami"]


def test_ricerca_trova_anche_per_versione(client):
    def trovate(q):
        return [c["codice"] for c in client.get("/api/carte", params={"q": q}).json()["carte"]]

    # La versione di Kid è "Fixed Reprint": si trova da sola, in parte o insieme al nome.
    assert trovate("Fixed Reprint") == ["OP01-051"]
    assert trovate("reprint") == ["OP01-051"]
    assert trovate("kid fixed") == ["OP01-051"]
    assert trovate("law fixed") == []


def test_ricerca_tratta_percento_e_underscore_come_testo(client):
    corpo = client.get("/api/carte", params={"q": "100%_"}).json()
    assert [c["codice"] for c in corpo["carte"]] == ["OP02-099"]
    assert client.get("/api/carte", params={"q": "%"}).json()["totale"] == 1


def test_filtro_per_set(client):
    corpo = client.get("/api/carte", params={"set": "OP02"}).json()
    assert corpo["totale"] == 2
    assert {c["codice"] for c in corpo["carte"]} == {"OP02-036", "OP02-099"}


def test_solo_con_prezzi(client):
    corpo = client.get("/api/carte", params={"con_prezzi": True}).json()
    assert corpo["totale"] == 3
    assert "OP02-099" not in {c["codice"] for c in corpo["carte"]}


def test_paginazione(client):
    prima = client.get("/api/carte", params={"limite": 3}).json()
    seconda = client.get("/api/carte", params={"limite": 3, "offset": 3}).json()
    assert prima["totale"] == seconda["totale"] == 4
    assert len(prima["carte"]) == 3 and len(seconda["carte"]) == 1


def test_parametri_non_validi(client):
    assert client.get("/api/carte", params={"limite": 0}).status_code == 422
    assert client.get("/api/carte", params={"limite": 1000}).status_code == 422
    assert client.get("/api/carte", params={"offset": -1}).status_code == 422


def test_scheda_carta_con_prezzi_e_storico(client):
    lista = client.get("/api/carte", params={"q": "OP01-051"}).json()["carte"]
    corpo = client.get(f"/api/carte/{lista[0]['id']}").json()

    assert (corpo["codice"], corpo["nome"], corpo["versione"]) == (
        "OP01-051",
        'Eustass"Captain"Kid',
        "Fixed Reprint",
    )
    assert corpo["gioco"] == "One Piece"
    assert corpo["cardmarket_ids"] == [690858]
    assert corpo["tcgplayer_id"] == "454575"

    # Prezzi dell'ultimo giorno, ordinati per lingua e poi da NM in giù
    righe = [(p["lingua"], p["condizione"], p["condizione_originale"]) for p in corpo["prezzi"]]
    assert righe == [
        ("en", "NM", "Mint"),
        ("en", "NM", "Near Mint"),
        ("en", "EX", "Slightly Played"),
        ("en", "GD", "Moderately Played"),
        ("ja", "NM", "Near Mint"),
    ]
    assert all(p["data"] == "2026-10-25" for p in corpo["prezzi"])
    near_mint = next(
        p
        for p in corpo["prezzi"]
        if p["condizione_originale"] == "Near Mint" and p["lingua"] == "en"
    )
    assert (near_mint["minimo"], near_mint["mediana"], near_mint["massimo"]) == (0.11, 1.08, 9.99)

    # Storico: un punto al giorno per lingua, solo Near Mint, ordinato per data
    assert [(s["data"], s["lingua"], s["valore"]) for s in corpo["storico_nm"]] == [
        ("2026-10-24", "en", 1.20),
        ("2026-10-25", "en", 1.08),
        ("2026-10-25", "ja", 0.45),
    ]


def test_scheda_carta_senza_prezzi(client):
    lista = client.get("/api/carte", params={"q": "100%"}).json()["carte"]
    corpo = client.get(f"/api/carte/{lista[0]['id']}").json()
    assert corpo["prezzi"] == [] and corpo["storico_nm"] == []


def test_scheda_carta_inesistente(client):
    r = client.get("/api/carte/99999")
    assert r.status_code == 404


def test_cors_consente_il_frontend_locale(client):
    r = client.get("/api/set", headers={"Origin": "http://localhost:3000"})
    assert r.headers["access-control-allow-origin"] == "http://localhost:3000"
    altro = client.get("/api/set", headers={"Origin": "http://sito-qualunque.example"})
    assert "access-control-allow-origin" not in altro.headers


# ---- Annunci Vinted nelle schede ----


def annuncio_vinted(
    id_esterno,
    codice,
    prezzo,
    titolo=None,
    lingua=None,
    motivo=None,
    condizione="Ottime",
    carta=None,
    abbinamento=None,
):
    from app.db.modelli import Annuncio

    return Annuncio(
        piattaforma="vinted_it",
        id_esterno=id_esterno,
        stato="in_vendita",
        titolo=titolo or f"Carta {codice}",
        url=f"https://www.vinted.it/items/{id_esterno}-carta",
        prezzo=Decimal(prezzo),
        lingua=lingua,
        condizione_originale=condizione,
        codice_estratto=codice,
        scartato_motivo=motivo,
        carta=carta,
        abbinamento=abbinamento,
    )


def carta_per_codice(db, codice):
    from sqlalchemy import select

    return db.scalar(select(Carta).where(Carta.codice == codice))


@pytest.fixture
def con_vinted(db):
    kid, law = carta_per_codice(db, "OP01-051"), carta_per_codice(db, "OP01-047")
    kid_alt = Carta(
        set_carte=kid.set_carte, codice="OP01-051a", nome="Kid", versione="Alternate Art"
    )
    db.add_all(
        [
            kid_alt,
            annuncio_vinted(
                "1",
                "OP01-051",
                "10.00",
                "Kid op01-051 jap",
                "ja",
                carta=kid,
                abbinamento="presunta",
            ),
            annuncio_vinted(
                "2",
                "OP01-051",
                "40.00",
                "Kid alt art op01-051 jap",
                "ja",
                carta=kid_alt,
                abbinamento="indizi",
            ),
            annuncio_vinted(
                "3", "OP01-051", "6.00", "Kid op01-051", None, carta=kid, abbinamento="presunta"
            ),
            annuncio_vinted("4", "OP01-051", "99.00", "Kid op01-051 psa 9", "ja", motivo="gradata"),
            annuncio_vinted(
                "5", "OP01-051", "25.00", "Kid op01-051 promo", None, abbinamento="ambiguo"
            ),
            annuncio_vinted(
                "6", "OP01-047", "3.00", "Law op01-047 en", "en", carta=law, abbinamento="presunta"
            ),
        ]
    )
    db.commit()


def test_lista_con_riassunto_vinted_per_stampa(client, con_vinted):
    carte = {c["codice"]: c for c in client.get("/api/carte").json()["carte"]}
    assert carte["OP01-051"]["vinted"] == {
        "n_annunci": 2,  # né la gradata, né l'Alternate Art, né l'ambiguo
        "minimo": 6.0,
        "mediana": 8.0,
        "massimo": 10.0,
    }
    assert carte["OP01-051a"]["vinted"]["n_annunci"] == 1
    assert carte["OP01-047"]["vinted"]["n_annunci"] == 1
    assert carte["OP02-036"]["vinted"] is None


def test_filtro_solo_carte_con_annunci_vinted(client, con_vinted):
    corpo = client.get("/api/carte", params={"con_vinted": True}).json()
    assert {c["codice"] for c in corpo["carte"]} == {"OP01-051", "OP01-051a", "OP01-047"}
    assert corpo["totale"] == 3


def test_filtro_con_vinted_senza_annunci_non_restituisce_nulla(client):
    assert client.get("/api/carte", params={"con_vinted": True}).json()["totale"] == 0


def test_un_annuncio_non_abbinato_non_porta_la_carta_nel_filtro(client, db):
    db.add(annuncio_vinted("9", "OP02-036", "2.00", "Nami op02-036", abbinamento="ambiguo"))
    db.commit()
    assert client.get("/api/carte", params={"con_vinted": True}).json()["totale"] == 0


def scheda_vinted(client, codice):
    lista = client.get("/api/carte", params={"q": codice}).json()["carte"]
    carta = next(c for c in lista if c["codice"] == codice)
    return client.get(f"/api/carte/{carta['id']}").json()["vinted"]


def test_scheda_mostra_solo_gli_annunci_della_stampa(client, con_vinted):
    v = scheda_vinted(client, "OP01-051")
    assert v["codice"] == "OP01-051"
    assert (v["riassunto"]["n_annunci"], v["riassunto"]["mediana"]) == (2, 8.0)
    assert [a["prezzo"] for a in v["annunci"]] == [6.0, 10.0]  # dal più economico
    assert {a["abbinamento"] for a in v["annunci"]} == {"presunta"}
    assert v["scartati"] == {"gradata": 1}
    assert v["n_altre_stampe"] == 1  # l'Alternate Art
    assert v["annunci"][0]["url"].startswith("https://www.vinted.it/items/")
    per_lingua = {p["lingua"]: p for p in v["per_lingua"]}
    assert per_lingua["ja"]["n_annunci"] == 1 and per_lingua[None]["n_annunci"] == 1


def test_gli_incerti_si_vedono_a_parte_in_tutte_le_stampe_del_codice(client, con_vinted):
    for codice in ("OP01-051", "OP01-051a"):
        v = scheda_vinted(client, codice)
        assert v["n_incerti"] == 1
        assert [a["prezzo"] for a in v["incerti"]] == [25.0]
        assert v["incerti"][0]["abbinamento"] == "ambiguo"


def test_scheda_della_alternate_art(client, con_vinted):
    v = scheda_vinted(client, "OP01-051a")
    assert v["codice"] == "OP01-051"
    assert [a["prezzo"] for a in v["annunci"]] == [40.0]
    assert v["annunci"][0]["indizi"] == ["alt art"]
    assert v["n_altre_stampe"] == 2


def test_scheda_senza_annunci_vinted(client):
    v = scheda_vinted(client, "OP02-036")
    assert v["riassunto"] is None and v["annunci"] == [] and v["per_lingua"] == []
    assert v["incerti"] == [] and v["n_incerti"] == 0


def test_la_scheda_non_espone_utenti_ne_foto(client, con_vinted):
    annuncio = scheda_vinted(client, "OP01-051")["annunci"][0]
    assert set(annuncio) == {
        "titolo",
        "prezzo",
        "condizione",
        "lingua",
        "indizi",
        "abbinamento",
        "nome_nel_titolo",
        "spedizione",
        "data",
        "url",
    }


def test_la_scheda_mostra_gli_annunci_ebay_separati_da_vinted(client, db, con_vinted):
    from datetime import UTC, datetime

    from app.db.modelli import Annuncio

    kid = carta_per_codice(db, "OP01-051")
    db.add_all(
        [
            Annuncio(
                piattaforma="ebay_it",
                id_esterno="e1",
                stato="in_vendita",
                titolo="Kid op01-051 eng",
                url="https://www.ebay.it/itm/e1",
                prezzo=Decimal("12.00"),
                spedizione=Decimal("4.50"),
                lingua="en",
                codice_estratto="OP01-051",
                carta=kid,
                abbinamento="presunta",
                data_evento=datetime(2026, 10, 20, tzinfo=UTC),
            ),
            Annuncio(
                piattaforma="ebay_it",
                id_esterno="e2",
                stato="in_vendita",
                titolo="Kid op01-051 PSA 10",
                url="https://www.ebay.it/itm/e2",
                prezzo=Decimal("90.00"),
                codice_estratto="OP01-051",
                scartato_motivo="gradata",
            ),
        ]
    )
    db.commit()
    lista = client.get("/api/carte", params={"q": "OP01-051"}).json()["carte"]
    carta = next(c for c in lista if c["codice"] == "OP01-051")
    scheda = client.get(f"/api/carte/{carta['id']}").json()

    ebay = scheda["ebay"]
    assert ebay["riassunto"]["n_annunci"] == 1
    assert ebay["scartati"] == {"gradata": 1}
    (annuncio,) = ebay["annunci"]
    assert (annuncio["prezzo"], annuncio["spedizione"]) == (12.0, 4.5)
    assert annuncio["data"].startswith("2026-10-20")
    assert annuncio["url"] == "https://www.ebay.it/itm/e1"
    # gli annunci eBay non finiscono nel pannello Vinted, e viceversa
    assert all("ebay.it" not in a["url"] for a in scheda["vinted"]["annunci"])
    assert scheda["vinted"]["riassunto"]["n_annunci"] == 2


def test_prima_gli_annunci_con_il_nome_giusto(client, db):
    kid = carta_per_codice(db, "OP01-051")
    db.add_all(
        [
            annuncio_vinted(
                "20",
                "OP01-051",
                "1.00",
                "Trafalgar Law op01-051",
                carta=kid,
                abbinamento="presunta",
            ),
            annuncio_vinted(
                "21", "OP01-051", "2.00", "op01-051 jap", carta=kid, abbinamento="presunta"
            ),
            annuncio_vinted(
                "22", "OP01-051", "9.00", "Kid op01-051", carta=kid, abbinamento="presunta"
            ),
        ]
    )
    db.commit()
    annunci = scheda_vinted(client, "OP01-051")["annunci"]
    assert [a["prezzo"] for a in annunci] == [9.0, 2.0, 1.0]
    assert [a["nome_nel_titolo"] for a in annunci] == ["giusto", None, "altro"]


def test_elenco_rarita(client):
    assert client.get("/api/rarita").json() == ["Rare", "Super Rare"]


def test_filtro_rarita(client):
    nomi = [c["nome"] for c in client.get("/api/carte?rarita=Rare").json()["carte"]]
    assert nomi == ["Nami"]


def test_ordina_per_prezzo(client):
    # Prezzo di riferimento: la mediana NM più bassa (Kid 0,45 in ja, Law 1,10). Nami non ha NM.
    alto = [c["nome"] for c in client.get("/api/carte?ordina=prezzo_alto").json()["carte"]]
    assert alto == ["Trafalgar Law", 'Eustass"Captain"Kid']
    basso = [c["nome"] for c in client.get("/api/carte?ordina=prezzo_basso").json()["carte"]]
    assert basso == ['Eustass"Captain"Kid', "Trafalgar Law"]


def test_filtro_lingua_e_fascia_di_prezzo(client):
    solo_ja = [c["nome"] for c in client.get("/api/carte?lingua=ja").json()["carte"]]
    assert solo_ja == ['Eustass"Captain"Kid']
    fascia = client.get("/api/carte?lingua=en&prezzo_min=1&prezzo_max=1.09").json()
    assert fascia["totale"] == 1
    assert fascia["carte"][0]["nome"] == 'Eustass"Captain"Kid'


def test_ordinamento_non_valido(client):
    assert client.get("/api/carte?ordina=a_caso").status_code == 422


def test_ricerca_con_piu_parole_devono_esserci_tutte(client):
    def codici(q):
        corpo = client.get("/api/carte", params={"q": q}).json()
        return [c["codice"] for c in corpo["carte"]]

    assert codici("kid op01") == ["OP01-051"]
    assert codici("op01 captain") == ["OP01-051"]
    assert codici("kid nami") == []
    assert client.get("/api/carte", params={"q": "   "}).json()["totale"] == 4


def test_elenco_giochi_con_conteggio(client):
    assert client.get("/api/giochi").json() == [
        {"codice": "onepiece", "nome": "One Piece", "n_carte": 4}
    ]


def test_filtro_per_gioco(client, db):
    pokemon = Gioco(codice="pokemon", nome="Pokémon")
    base = SetCarte(gioco=pokemon, codice="base1", nome="Set Base")
    db.add(Carta(set_carte=base, codice="BS-4", nome="Charizard"))
    db.commit()
    assert client.get("/api/carte", params={"gioco": "pokemon"}).json()["totale"] == 1
    assert client.get("/api/carte", params={"gioco": "ONEPIECE"}).json()["totale"] == 4
    assert client.get("/api/carte", params={"gioco": "boh"}).json()["totale"] == 0
    # Il filtro per gioco si combina con gli altri
    corpo = client.get("/api/carte", params={"gioco": "onepiece", "q": "nami"}).json()
    assert [c["codice"] for c in corpo["carte"]] == ["OP02-036"]
    assert [s["codice"] for s in client.get("/api/set", params={"gioco": "pokemon"}).json()] == [
        "base1"
    ]


def test_gioco_con_prezzo_e_ordinamento_insieme(client):
    corpo = client.get(
        "/api/carte", params={"gioco": "onepiece", "lingua": "en", "ordina": "prezzo_alto"}
    ).json()
    # In inglese Law (1,10 €) costa più di Kid (1,08 €); Nami non ha prezzi NM
    assert [c["codice"] for c in corpo["carte"]] == ["OP01-047", "OP01-051"]


def _carta_pokemon(db, *, giorno, codice="004", nome="Charizard", rarita="Holo Rare"):
    from app.db.modelli import Carta, Gioco, PrezzoGiornaliero, SetCarte

    gioco = Gioco(codice="pokemon", nome="Pokémon", cardtrader_id=5)
    set_carte = SetCarte(gioco=gioco, codice="bs", nome="Base Set", cardtrader_id=9001)
    carta = Carta(set_carte=set_carte, codice=codice, nome=nome, rarita=rarita, cardtrader_id=90001)
    db.add(
        PrezzoGiornaliero(
            carta=carta,
            data=giorno,
            lingua="it",
            condizione="NM",
            condizione_originale="Near Mint",
            fonte="cardtrader",
            n_offerte=5,
            prezzo_min=Decimal("100"),
            prezzo_mediana=Decimal("120"),
            prezzo_max=Decimal("200"),
            prezzo_mercato=Decimal("110"),
        )
    )
    db.commit()
    return carta


def test_il_catalogo_tiene_separati_i_giochi(client, db):
    from datetime import date

    _carta_pokemon(db, giorno=date(2020, 1, 1))  # prezzi più vecchi di quelli di One Piece
    assert {g["codice"] for g in client.get("/api/giochi").json()} >= {"onepiece", "pokemon"}
    assert [s["codice"] for s in client.get("/api/set", params={"gioco": "pokemon"}).json()] == [
        "bs"
    ]
    assert client.get("/api/rarita", params={"gioco": "pokemon"}).json() == ["Holo Rare"]
    assert "Holo Rare" not in client.get("/api/rarita", params={"gioco": "onepiece"}).json()

    pokemon = client.get("/api/carte", params={"gioco": "pokemon"}).json()
    assert [c["nome"] for c in pokemon["carte"]] == ["Charizard"]
    # Ogni gioco ha il suo ultimo giorno: One Piece è più avanti, ma Charizard ha il suo prezzo
    assert pokemon["ultimo_aggiornamento"] == "2020-01-01"
    assert pokemon["carte"][0]["prezzi_nm"] == {"it": 110.0}
    filtrate = client.get("/api/carte", params={"gioco": "pokemon", "prezzo_min": 100}).json()
    assert filtrate["totale"] == 1
    onepiece = client.get("/api/carte", params={"gioco": "onepiece"}).json()
    assert all(c["nome"] != "Charizard" for c in onepiece["carte"])


def test_la_scheda_pokemon_non_ha_annunci(client, db):
    from datetime import date

    carta = _carta_pokemon(db, giorno=date(2020, 1, 1))
    scheda = client.get(f"/api/carte/{carta.id}").json()
    assert scheda["gioco_codice"] == "pokemon"
    assert scheda["vinted"] is None and scheda["ebay"] is None


def _set_con_carte(db, codice_set, cardtrader_id, *carte):
    """carte = (nome, offerte, valore): il prezzo è tutto nella riga Near Mint del giorno."""
    from datetime import date

    from app.db.modelli import Carta, Gioco, PrezzoGiornaliero, SetCarte

    gioco = db.scalar(select(Gioco).where(Gioco.codice == "pokemon")) or Gioco(
        codice="pokemon", nome="Pokémon", cardtrader_id=5
    )
    set_carte = SetCarte(
        gioco=gioco, codice=codice_set, nome=codice_set, cardtrader_id=cardtrader_id
    )
    for i, (nome, offerte, valore) in enumerate(carte):
        carta = Carta(
            set_carte=set_carte,
            codice=f"{i:03}",
            nome=nome,
            cardtrader_id=cardtrader_id * 100 + i,
        )
        db.add(
            PrezzoGiornaliero(
                carta=carta,
                data=date(2020, 1, 1),
                lingua="en",
                condizione="NM",
                condizione_originale="Near Mint",
                fonte="cardtrader",
                n_offerte=offerte,
                prezzo_min=Decimal(valore),
                prezzo_mediana=Decimal(valore),
                prezzo_max=Decimal(valore),
                prezzo_mercato=Decimal(valore),
            )
        )
    db.commit()


def test_le_carte_piu_famose_vengono_prima(client, db):
    _set_con_carte(
        db,
        "aaa",
        70,
        ("Comune sconosciuta", 40, "0.10"),  # tante offerte ma da pochi centesimi
        ("Charizard", 60, "300"),
        ("Offerta parcheggiata", 1, "2000000"),  # il prezzo assurdo non basta
        ("Rara media", 20, "50"),
    )
    risposta = client.get("/api/carte", params={"gioco": "pokemon", "ordina": "popolari"}).json()
    assert [c["nome"] for c in risposta["carte"]] == [
        "Charizard",
        "Rara media",
        "Offerta parcheggiata",
        "Comune sconosciuta",
    ]


def test_le_carte_senza_prezzi_stanno_in_fondo(client, db):
    from app.db.modelli import Carta, SetCarte

    _set_con_carte(db, "aaa", 70, ("Con prezzi", 2, "1"))
    set_carte = db.scalar(select(SetCarte).where(SetCarte.codice == "aaa"))
    db.add(Carta(set_carte=set_carte, codice="999", nome="Senza prezzi", cardtrader_id=7777))
    db.commit()
    risposta = client.get("/api/carte", params={"gioco": "pokemon", "ordina": "popolari"}).json()
    assert [c["nome"] for c in risposta["carte"]] == ["Con prezzi", "Senza prezzi"]
    assert risposta["totale"] == 2


def test_i_set_piu_famosi_vengono_prima(client, db):
    from app.api import carte

    carte._punti_set.clear()
    _set_con_carte(db, "aaa-oscuro", 70, ("Comune", 3, "0.10"))
    _set_con_carte(db, "zzz-famoso", 71, ("Charizard", 60, "300"), ("Pikachu", 50, "100"))
    parametri = {"gioco": "pokemon", "ordina": "popolari"}
    assert [s["codice"] for s in client.get("/api/set", params=parametri).json()] == [
        "zzz-famoso",
        "aaa-oscuro",
    ]
    # Senza chiedere la fama resta l'ordine per codice
    per_codice = client.get("/api/set", params={"gioco": "pokemon"}).json()
    assert [s["codice"] for s in per_codice] == ["aaa-oscuro", "zzz-famoso"]
