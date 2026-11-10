from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.carte import get_db
from app.db.modelli import (
    Base,
    Carta,
    Gioco,
    PosizionePortafoglio,
    PrezzoFoil,
    PrezzoGiornaliero,
    PrezzoGradata,
    SetCarte,
    Utente,
)
from app.main import app
from app.sicurezza import crea_token

CHIAVE_DI_PROVA = "chiave-di-prova-lunga-almeno-trentadue-caratteri-0123456789"
OGGI = date(2026, 10, 28)


@pytest.fixture(autouse=True)
def chiave(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", CHIAVE_DI_PROVA)


def _prezzo_raw(carta, lingua, valore, condizione="NM"):
    return PrezzoGiornaliero(
        carta=carta,
        data=OGGI,
        lingua=lingua,
        condizione=condizione,
        condizione_originale="Near Mint" if carta.tipo == "carta" else "",
        fonte="cardtrader",
        n_offerte=12,
        prezzo_min=Decimal("1"),
        prezzo_mediana=Decimal(valore),
        prezzo_max=Decimal("999"),
        prezzo_mercato=Decimal(valore),
    )


def _prezzo_gradata(carta, lingua, societa, voto, valore):
    return PrezzoGradata(
        carta=carta,
        data=OGGI,
        lingua=lingua,
        societa=societa,
        voto=Decimal(voto),
        fonte="cardtrader",
        n_offerte=4,
        prezzo_min=Decimal("1"),
        prezzo_mediana=Decimal(valore),
        prezzo_max=Decimal("999"),
        prezzo_mercato=Decimal(valore),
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
        kid = Carta(set_carte=op01, codice="OP01-051", nome="Kid", rarita="Super Rare")
        scatola = Carta(set_carte=op01, codice="", nome="Romance Dawn Booster Box", tipo="box")
        sessione.add_all(
            [
                gioco,
                op01,
                kid,
                scatola,
                _prezzo_raw(kid, "en", "2.00"),
                _prezzo_raw(scatola, "ja", "80.00"),
                _prezzo_gradata(kid, "en", "PSA", "9", "50.00"),
                _prezzo_gradata(kid, "en", "PSA", "10", "200.00"),
                _prezzo_gradata(kid, "en", "BGS", "9.5", "120.00"),
            ]
        )
        sessione.commit()
        yield sessione


@pytest.fixture
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def utente(db):
    u = Utente(email="io@example.com", password_hash=None)
    db.add(u)
    db.commit()
    return u


def _kid(db):
    return db.query(Carta).filter_by(codice="OP01-051").one()


def _scatola(db):
    return db.query(Carta).filter_by(tipo="box").one()


def _intestazione(utente):
    return {"Authorization": f"Bearer {crea_token(utente.id)}"}


def _acquisto(carta, **campi):
    dati = {
        "carta_id": carta.id,
        "quantita": 1,
        "lingua": "en",
        "costo_unitario": "10.00",
        "spese": "0",
    }
    dati.update(campi)
    return dati


def _aggiungi(client, utente, carta, **campi):
    return client.post(
        "/api/portafoglio/acquisti", json=_acquisto(carta, **campi), headers=_intestazione(utente)
    )


# --- Aggiungere sigillati e gradate -----------------------------------------------------------


def test_si_aggiunge_un_prodotto_sigillato(client, db, utente):
    r = _aggiungi(client, utente, _scatola(db), lingua="ja", costo_unitario="60.00")
    assert r.status_code == 201
    dati = r.json()
    assert (dati["tipo"], dati["nome"], dati["codice"]) == ("box", "Romance Dawn Booster Box", "")
    assert dati["condizione"] is None and dati["grading"] is None


def test_un_sigillato_non_ha_condizione_ne_grading(client, db, utente):
    scatola = _scatola(db)
    r = _aggiungi(client, utente, scatola, lingua="ja", condizione="NM")
    assert r.status_code == 422 and "nuovo" in r.json()["detail"]
    r = _aggiungi(client, utente, scatola, lingua="ja", societa_grading="PSA", voto="9")
    assert r.status_code == 422 and "gradare" in r.json()["detail"]


def test_una_carta_sbustata_costa_zero(client, db, utente):
    # Chi la trova in una bustina non l'ha pagata: costo e spese a zero, qualunque cosa arrivi.
    r = _aggiungi(client, utente, _kid(db), sbustata=True, costo_unitario="7.00", spese="1.00")
    assert r.status_code == 201
    dati = r.json()
    assert dati["sbustata"] is True
    assert Decimal(dati["costo_unitario"]) == 0 and Decimal(dati["costo_totale"]) == 0

    riepilogo = client.get("/api/portafoglio/riepilogo", headers=_intestazione(utente)).json()
    assert riepilogo["righe"][0]["sbustata"] is True


def test_un_sigillato_non_si_sbusta(client, db, utente):
    r = _aggiungi(client, utente, _scatola(db), lingua="ja", sbustata=True)
    assert r.status_code == 422 and "bustina" in r.json()["detail"]


# --- La versione foil ha i suoi prezzi --------------------------------------------------------


def _kid_foil(db):
    kid = _kid(db)
    kid.foil_a_parte = True
    db.add(
        PrezzoFoil(
            carta=kid,
            data=OGGI,
            lingua="en",
            condizione="NM",
            condizione_originale="Near Mint",
            fonte="cardtrader",
            n_offerte=5,
            prezzo_min=Decimal("5"),
            prezzo_mediana=Decimal("7"),
            prezzo_max=Decimal("9"),
            prezzo_mercato=Decimal("6.00"),
        )
    )
    db.commit()
    return kid


def test_una_foil_vale_il_prezzo_della_foil(client, db, utente):
    kid = _kid_foil(db)
    assert _aggiungi(client, utente, kid, condizione="NM", foil=True).json()["foil"] is True
    assert _aggiungi(client, utente, kid, condizione="NM").json()["foil"] is False
    riepilogo = client.get("/api/portafoglio/riepilogo", headers=_intestazione(utente)).json()
    valori = {riga["foil"]: Decimal(riga["prezzo_unitario"]) for riga in riepilogo["righe"]}
    assert valori == {True: Decimal("6.00"), False: Decimal("2.00")}
    assert Decimal(riepilogo["valore_totale"]) == Decimal("8.00")
    usate = {riga["foil"]: riga["condizione_usata"] for riga in riepilogo["righe"]}
    assert usate == {True: "NM foil", False: "NM"}


def test_senza_prezzo_foil_la_foil_non_prende_quello_della_normale(client, db, utente):
    kid = _kid_foil(db)
    assert _aggiungi(client, utente, kid, lingua="ja", foil=True).status_code == 201
    db.add(_prezzo_raw(kid, "ja", "2.00"))
    db.commit()
    riga = client.get("/api/portafoglio/riepilogo", headers=_intestazione(utente)).json()["righe"][
        0
    ]
    assert riga["valore"] is None and "senza_prezzo" in riga["avvisi"]


def test_foil_solo_se_la_carta_ha_la_foil_a_parte(client, db, utente):
    r = _aggiungi(client, utente, _kid(db), foil=True)
    assert r.status_code == 422 and "foil" in r.json()["detail"]


def test_una_gradata_non_e_anche_foil(client, db, utente):
    r = _aggiungi(client, utente, _kid_foil(db), societa_grading="PSA", voto="9", foil=True)
    assert r.status_code == 422


def test_la_scheda_della_carta_mostra_i_prezzi_foil(client, db):
    kid = _kid_foil(db)
    scheda = client.get(f"/api/carte/{kid.id}").json()
    assert scheda["foil_a_parte"] is True
    assert [(p["lingua"], p["condizione"], p["valore"]) for p in scheda["foil"]] == [
        ("en", "NM", 6.0)
    ]
    # I prezzi della normale restano quelli: niente foil in mezzo.
    assert [p["valore"] for p in scheda["prezzi"]] == [2.0]


def test_le_foil_sono_doppioni_a_parte_col_loro_prezzo(client, db, utente):
    kid = _kid_foil(db)
    _aggiungi(client, utente, kid, quantita=3, condizione="NM", foil=True)
    _aggiungi(client, utente, kid, quantita=2, condizione="NM")
    risposta = client.get("/api/fiera", headers=_intestazione(utente))
    assert risposta.status_code == 200
    doppioni = {d["foil"]: d for d in risposta.json()["doppioni"]}
    assert doppioni[True]["copie"] == 2 and Decimal(doppioni[True]["prezzo"]) == Decimal("6.00")
    assert doppioni[False]["copie"] == 1 and Decimal(doppioni[False]["prezzo"]) == Decimal("2.00")


def test_una_foil_sola_e_una_normale_non_fanno_un_doppione(client, db, utente):
    kid = _kid_foil(db)
    _aggiungi(client, utente, kid, condizione="NM", foil=True)
    _aggiungi(client, utente, kid, condizione="NM")
    risposta = client.get("/api/fiera", headers=_intestazione(utente))
    assert risposta.json()["doppioni"] == []


def _desidera(client, utente, carta, **campi):
    return client.post(
        "/api/wishlist",
        json={"carta_id": carta.id, "lingua": "en", **campi},
        headers=_intestazione(utente),
    )


def test_in_wishlist_la_foil_ha_il_suo_prezzo_e_la_sua_voce(client, db, utente):
    kid = _kid_foil(db)
    foil = _desidera(client, utente, kid, foil=True, prezzo_target="7.00")
    assert foil.status_code == 201
    dati = foil.json()
    assert dati["foil"] is True and dati["foil_a_parte"] is True
    assert Decimal(dati["prezzo_attuale"]) == Decimal("6.00") and dati["sotto_target"] is True

    normale = _desidera(client, utente, kid, prezzo_target="7.00")
    assert normale.status_code == 201 and Decimal(normale.json()["prezzo_attuale"]) == Decimal(
        "2.00"
    )
    assert _desidera(client, utente, kid, foil=True).status_code == 409


def test_in_wishlist_foil_solo_se_la_carta_ha_la_foil_a_parte(client, db, utente):
    r = _desidera(client, utente, _kid(db), foil=True)
    assert r.status_code == 422 and "foil" in r.json()["detail"]


def test_si_aggiunge_una_carta_gradata(client, db, utente):
    r = _aggiungi(client, utente, _kid(db), societa_grading="psa", voto="9.0")
    assert r.status_code == 201
    dati = r.json()
    assert (dati["societa_grading"], Decimal(dati["voto"]), dati["grading"]) == (
        "PSA",
        Decimal("9.0"),
        "PSA 9",
    )
    assert dati["condizione"] is None and dati["tipo"] == "carta"


@pytest.mark.parametrize(
    "campi",
    [
        {"societa_grading": "PSA"},  # manca il voto
        {"voto": "9"},  # manca la società
        {"societa_grading": "XYZ", "voto": "9"},  # società sconosciuta
        {"societa_grading": "PSA", "voto": "9.3"},  # non a mezzo punto
        {"societa_grading": "PSA", "voto": "11"},
        {"societa_grading": "PSA", "voto": "0.5"},
        {
            "societa_grading": "PSA",
            "voto": "9",
            "condizione": "NM",
        },  # una gradata non ha condizione
    ],
)
def test_gradata_non_valida_rifiutata(client, db, utente, campi):
    assert _aggiungi(client, utente, _kid(db), **campi).status_code == 422


def test_una_carta_raw_non_cambia(client, db, utente):
    r = _aggiungi(client, utente, _kid(db), condizione="NM")
    assert r.status_code == 201
    assert r.json()["grading"] is None and r.json()["societa_grading"] is None


def test_il_database_non_accetta_societa_senza_voto(db, utente):
    db.add(
        PosizionePortafoglio(
            utente_id=utente.id,
            carta_id=_kid(db).id,
            quantita=1,
            lingua="en",
            costo_unitario=Decimal("1"),
            societa_grading="PSA",
        )
    )
    with pytest.raises(IntegrityError):
        db.flush()


# --- Valutare separatamente -------------------------------------------------------------------


def _riepilogo(client, utente):
    r = client.get("/api/portafoglio/riepilogo", headers=_intestazione(utente))
    assert r.status_code == 200
    return r.json()


def test_raw_gradate_e_sigillati_si_valutano_con_prezzi_diversi(client, db, utente):
    _aggiungi(client, utente, _kid(db), quantita=2, condizione="NM", costo_unitario="1.00")
    _aggiungi(client, utente, _kid(db), societa_grading="PSA", voto="9", costo_unitario="30.00")
    _aggiungi(client, utente, _kid(db), societa_grading="PSA", voto="10", costo_unitario="90.00")
    _aggiungi(client, utente, _kid(db), societa_grading="BGS", voto="9.5", costo_unitario="80.00")
    _aggiungi(client, utente, _scatola(db), lingua="ja", costo_unitario="60.00")

    dati = _riepilogo(client, utente)

    per_etichetta = {(r["tipo"], r["grading"], r["copie"]): r for r in dati["righe"]}
    raw = per_etichetta[("carta", None, 2)]
    assert Decimal(raw["prezzo_unitario"]) == Decimal("2.00")
    assert Decimal(per_etichetta[("carta", "PSA 9", 1)]["prezzo_unitario"]) == Decimal("50.00")
    assert Decimal(per_etichetta[("carta", "PSA 10", 1)]["prezzo_unitario"]) == Decimal("200.00")
    assert Decimal(per_etichetta[("carta", "BGS 9.5", 1)]["prezzo_unitario"]) == Decimal("120.00")
    assert Decimal(per_etichetta[("box", None, 1)]["prezzo_unitario"]) == Decimal("80.00")
    # 2x2 + 50 + 200 + 120 + 80
    assert Decimal(dati["valore_totale"]) == Decimal("454.00")
    assert dati["n_senza_prezzo"] == 0


def test_una_gradata_senza_prezzo_non_prende_quello_della_raw(client, db, utente):
    # La carta raw ha un prezzo, ma non esiste nessun prezzo per PSA 7: niente prezzo inventato
    _aggiungi(client, utente, _kid(db), societa_grading="PSA", voto="7", costo_unitario="30.00")
    dati = _riepilogo(client, utente)
    riga = dati["righe"][0]
    assert riga["grading"] == "PSA 7"
    assert riga["prezzo_unitario"] is None and "senza_prezzo" in riga["avvisi"]
    assert Decimal(dati["valore_totale"]) == 0 and dati["n_senza_prezzo"] == 1


def test_gradata_e_sigillato_non_hanno_l_avviso_di_condizione_ipotizzata(client, db, utente):
    _aggiungi(client, utente, _kid(db), societa_grading="PSA", voto="9")
    _aggiungi(client, utente, _scatola(db), lingua="ja")
    _aggiungi(client, utente, _kid(db))  # raw senza condizione: questa sì
    avvisi = {(r["tipo"], r["grading"]): r["avvisi"] for r in _riepilogo(client, utente)["righe"]}
    assert "condizione_ipotizzata" not in avvisi[("carta", "PSA 9")]
    assert "condizione_ipotizzata" not in avvisi[("box", None)]
    assert "condizione_ipotizzata" in avvisi[("carta", None)]


def test_dettaglio_di_una_gradata(client, db, utente):
    acquisto = _aggiungi(
        client, utente, _kid(db), societa_grading="PSA", voto="10", costo_unitario="90.00"
    ).json()
    r = client.get(
        f"/api/portafoglio/acquisti/{acquisto['id']}/dettaglio", headers=_intestazione(utente)
    )
    assert r.status_code == 200
    dati = r.json()
    assert dati["grading"] == "PSA 10"
    assert Decimal(dati["valutazione"]["valore"]) == Decimal("200.00")


def test_un_acquisto_raw_e_uno_gradato_della_stessa_carta_restano_separati_nella_fiera(
    client, db, utente
):
    _aggiungi(client, utente, _kid(db), condizione="NM")
    _aggiungi(client, utente, _kid(db), societa_grading="PSA", voto="9")
    r = client.get("/api/fiera", headers=_intestazione(utente))
    assert (
        r.status_code == 200 and r.json()["doppioni"] == []
    )  # una raw + una gradata: nessun doppione

    _aggiungi(client, utente, _kid(db), societa_grading="PSA", voto="9")
    doppioni = client.get("/api/fiera", headers=_intestazione(utente)).json()["doppioni"]
    assert len(doppioni) == 1
    assert (doppioni[0]["grading"], doppioni[0]["condizione"]) == ("PSA 9", "PSA 9")
    assert Decimal(doppioni[0]["prezzo"]) == Decimal("50.00")


# --- CSV ---------------------------------------------------------------------------------------


def test_il_csv_esporta_e_reimporta_gradate_e_sigillati(client, db, utente):
    _aggiungi(client, utente, _kid(db), societa_grading="BGS", voto="9.5", costo_unitario="80.00")
    _aggiungi(client, utente, _scatola(db), lingua="ja", costo_unitario="60.00")
    r = client.get("/api/portafoglio/export.csv", headers=_intestazione(utente))
    testo = r.content.decode("utf-8-sig")
    intestazione = testo.splitlines()[0].split(";")
    assert "societa_grading" in intestazione and "voto" in intestazione
    assert "BGS" in testo and "9,5" in testo.replace(".", ",")

    nuovo = Utente(email="altro@example.com", password_hash=None)
    db.add(nuovo)
    db.commit()
    r = client.post(
        "/api/portafoglio/import",
        content=testo.encode("utf-8"),
        headers={**_intestazione(nuovo), "Content-Type": "text/csv"},
    )
    assert r.status_code == 200 and r.json()["importati"] == 2
    righe = client.get("/api/portafoglio/acquisti", headers=_intestazione(nuovo)).json()
    assert {(a["tipo"], a["grading"]) for a in righe} == {("carta", "BGS 9.5"), ("box", None)}


def test_il_csv_rifiuta_un_sigillato_gradato_o_con_condizione(client, db, utente):
    csv = (
        "carta_id;lingua;quantita;costo_unitario;condizione;societa_grading;voto\n"
        f"{_scatola(db).id};ja;1;10;NM;;\n"
        f"{_scatola(db).id};ja;1;10;;PSA;9\n"
    )
    r = client.post(
        "/api/portafoglio/import",
        content=csv.encode("utf-8"),
        headers={**_intestazione(utente), "Content-Type": "text/csv"},
    )
    assert r.status_code == 422
    assert len(r.json()["errori"]) == 2


def test_il_csv_per_codice_non_pesca_i_sigillati(client, db, utente):
    # Un sigillato ha il codice vuoto: una riga senza codice non deve agganciarsi a lui
    csv = "codice;lingua;quantita;costo_unitario\nOP01-999;en;1;5\n"
    r = client.post(
        "/api/portafoglio/import",
        content=csv.encode("utf-8"),
        headers={**_intestazione(utente), "Content-Type": "text/csv"},
    )
    assert r.status_code == 422


# --- Catalogo ----------------------------------------------------------------------------------


def test_il_catalogo_mostra_solo_le_carte_e_i_sigillati_a_richiesta(client):
    carte = client.get("/api/carte").json()
    assert [c["codice"] for c in carte["carte"]] == ["OP01-051"] and carte["totale"] == 1
    assert carte["carte"][0]["tipo"] == "carta"

    sigillati = client.get("/api/carte", params={"tipo": "sigillati"}).json()
    assert [(c["nome"], c["tipo"]) for c in sigillati["carte"]] == [
        ("Romance Dawn Booster Box", "box")
    ]
    assert client.get("/api/carte", params={"tipo": "box"}).json()["totale"] == 1
    assert client.get("/api/carte", params={"tipo": "tin"}).json()["totale"] == 0
    assert client.get("/api/carte", params={"tipo": "tutti"}).json()["totale"] == 2
    assert client.get("/api/carte", params={"tipo": "boh"}).status_code == 422


def test_i_conteggi_di_giochi_e_set_contano_solo_le_carte(client):
    assert client.get("/api/giochi").json()[0]["n_carte"] == 1
    assert client.get("/api/set").json()[0]["n_carte"] == 1
    assert client.get("/api/rarita").json() == ["Super Rare"]


def test_la_ricerca_per_nome_non_trova_i_sigillati_senza_chiederlo(client):
    assert client.get("/api/carte", params={"q": "booster"}).json()["totale"] == 0
    r = client.get("/api/carte", params={"q": "booster", "tipo": "sigillati"}).json()
    assert r["totale"] == 1


def test_la_scheda_di_un_sigillato(client, db):
    dati = client.get(f"/api/carte/{_scatola(db).id}").json()
    assert dati["tipo"] == "box" and dati["gradate"] == [] and dati["vinted"] is None
    assert [(p["lingua"], p["condizione"], p["valore"]) for p in dati["prezzi"]] == [
        ("ja", "NM", 80.0)
    ]


def test_la_scheda_di_una_carta_mostra_i_prezzi_delle_gradate_a_parte(client, db):
    dati = client.get(f"/api/carte/{_kid(db).id}").json()
    assert dati["tipo"] == "carta"
    # I prezzi raw non si mescolano con quelli delle gradate
    assert [p["valore"] for p in dati["prezzi"]] == [2.0]
    # In ordine di lingua, società e voto (dal più alto)
    assert [(g["grading"], g["valore"]) for g in dati["gradate"]] == [
        ("BGS 9.5", 120.0),
        ("PSA 10", 200.0),
        ("PSA 9", 50.0),
    ]
