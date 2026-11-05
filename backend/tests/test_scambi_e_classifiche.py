"""Confronti, classifica e scambi tra amici.

Le fixture vengono dai test della privacy: Ada ha 2 Shanks (EN, NM) e cerca Nami; Bruno è suo
amico; Carla non è amica di nessuno. Tutto è privato finché Ada non cambia la privacy.
"""

# Le fixture (db, client, chiave) sono quelle dei test di accesso: ruff le vede come ridefinite.
# ruff: noqa: F811

from datetime import date
from decimal import Decimal

import pytest

from app.db.modelli import (
    Carta,
    DesiderioWishlist,
    Notifica,
    PosizionePortafoglio,
    PrezzoFoil,
    PrezzoGiornaliero,
    Vendita,
)
from tests.test_accesso import chiave, client, db, intestazione, registra  # noqa: F401
from tests.test_privacy_amici import amici, imposta  # noqa: F401

OGGI = date(2026, 10, 28)


def _carta(db, codice):
    return db.query(Carta).filter_by(codice=codice).one()


def _prezzo(db, carta, valore):
    db.add(
        PrezzoGiornaliero(
            carta=carta,
            data=OGGI,
            lingua="en",
            condizione="NM",
            condizione_originale="Near Mint",
            fonte="cardtrader",
            n_offerte=10,
            prezzo_min=Decimal("1"),
            prezzo_mediana=Decimal(valore),
            prezzo_max=Decimal("999"),
        )
    )


def _compra(db, utente_id, carta, quantita=1, condizione="NM"):
    db.add(
        PosizionePortafoglio(
            utente_id=utente_id,
            carta_id=carta.id,
            quantita=quantita,
            lingua="en",
            condizione=condizione,
            costo_unitario=Decimal("1"),
        )
    )
    db.commit()


@pytest.fixture
def mercato(db, amici):
    """Prezzi di oggi: Shanks 40 €, Nami 10 €. Bruno ha una Nami."""
    ada, bruno, carla = amici
    _prezzo(db, _carta(db, "OP01-120"), "40.00")
    _prezzo(db, _carta(db, "OP01-016"), "10.00")
    db.commit()
    _compra(db, bruno.id, _carta(db, "OP01-016"))
    return ada, bruno, carla


def _voce(db, codice, quantita=1, condizione=None):
    v = {"carta_id": _carta(db, codice).id, "lingua": "en", "quantita": quantita}
    if condizione:
        v["condizione"] = condizione
    return v


def _proponi(persona, db, a, do=(), ricevo=(), conguaglio="0"):
    return persona.chiama(
        "POST",
        "/api/scambi",
        json={
            "username": a,
            "do": [_voce(db, c) for c in do],
            "ricevo": [_voce(db, c) for c in ricevo],
            "conguaglio": conguaglio,
        },
    )


def _posizioni(db, utente_id):
    return (
        db.query(PosizionePortafoglio)
        .filter_by(utente_id=utente_id)
        .order_by(PosizionePortafoglio.id)
        .all()
    )


# ---------- confronto ----------


def test_confronto_solo_con_il_portafoglio_visibile(client, mercato):
    ada, bruno, carla = mercato
    assert bruno.chiama("GET", "/api/confronti/ada").status_code == 403
    imposta(ada, portafoglio="amici")
    assert bruno.chiama("GET", "/api/confronti/ada").status_code == 200
    assert carla.chiama("GET", "/api/confronti/ada").status_code == 403
    assert client.get("/api/confronti/ada").status_code == 401
    assert ada.chiama("GET", "/api/confronti/ada").status_code == 409


def test_confronto_carte_in_comune_e_set(client, db, mercato):
    ada, bruno, _ = mercato
    _compra(db, bruno.id, _carta(db, "OP01-120"))
    imposta(ada, portafoglio="amici")

    c = bruno.chiama("GET", "/api/confronti/ada").json()

    assert [x["codice"] for x in c["in_comune"]["carte"]] == ["OP01-120"]
    assert c["solo_sue"]["totale"] == 0
    assert [x["codice"] for x in c["solo_mie"]["carte"]] == ["OP01-016"]
    op01 = c["set"][0]
    assert (op01["totale"], op01["mie"], op01["sue"]) == (2, 2, 1)
    assert c["piu_completo_mio"]["codice"] == "op01"
    assert "costo" not in str(c) and "123.45" not in str(c)


# ---------- classifica ----------


def test_classifica_chi_non_mostra_resta_fuori(client, db, mercato):
    ada, bruno, _ = mercato
    categorie = {
        c["chiave"]: c for c in bruno.chiama("GET", "/api/confronti/classifica").json()["categorie"]
    }
    for categoria in categorie.values():
        assert [v["persona"]["username"] for v in categoria["voci"]] == ["bruno"]
        assert categoria["voci"][0]["nascosto_agli_amici"] is True

    imposta(ada, valore_totale="amici")
    categorie = {
        c["chiave"]: c for c in bruno.chiama("GET", "/api/confronti/classifica").json()["categorie"]
    }
    valore = categorie["valore"]["voci"]
    assert [(v["persona"]["username"], Decimal(v["numero"])) for v in valore] == [
        ("ada", Decimal("80.00")),
        ("bruno", Decimal("10.00")),
    ]
    assert valore[0]["posizione"] == 1
    # Il valore sì, le carte no: Ada non entra nelle classifiche dei set e delle pregiate.
    assert [v["persona"]["username"] for v in categorie["set"]["voci"]] == ["bruno"]


def test_classifica_set_completati_e_carte_pregiate(client, db, mercato):
    ada, bruno, _ = mercato
    _carta(db, "OP01-120").rarita = "Secret Rare"
    db.commit()
    _compra(db, bruno.id, _carta(db, "OP01-120"))  # Bruno completa OP-01 (2 carte su 2)
    imposta(ada, portafoglio="amici")

    categorie = {
        c["chiave"]: c for c in bruno.chiama("GET", "/api/confronti/classifica").json()["categorie"]
    }
    sets = categorie["set"]["voci"]
    assert [(v["persona"]["username"], int(Decimal(v["numero"]))) for v in sets] == [
        ("bruno", 1),
        ("ada", 0),
    ]
    assert "al 50%" in sets[1]["dettaglio"]
    pregiate = {
        v["persona"]["username"]: int(Decimal(v["numero"])) for v in categorie["pregiate"]["voci"]
    }
    assert pregiate == {"ada": 1, "bruno": 1}


# ---------- scambi ----------


def _shanks_foil(db, utente_id):
    """Shanks esiste anche foil, a 100 €, e la foil la ha `utente_id`."""
    shanks = _carta(db, "OP01-120")
    shanks.foil_a_parte = True
    db.add(
        PrezzoFoil(
            carta=shanks,
            data=OGGI,
            lingua="en",
            condizione="NM",
            condizione_originale="Near Mint",
            fonte="cardtrader",
            n_offerte=10,
            prezzo_min=Decimal("90"),
            prezzo_mediana=Decimal("110"),
            prezzo_max=Decimal("999"),
            prezzo_mercato=Decimal("100.00"),
        )
    )
    db.add(
        PosizionePortafoglio(
            utente_id=utente_id,
            carta_id=shanks.id,
            quantita=1,
            lingua="en",
            condizione="NM",
            foil=True,
            costo_unitario=Decimal("1"),
        )
    )
    db.commit()
    return shanks


def _proponi_foil(persona, db, a):
    return persona.chiama(
        "POST",
        "/api/scambi",
        json={
            "username": a,
            "do": [{**_voce(db, "OP01-120"), "foil": True}],
            "ricevo": [_voce(db, "OP01-016")],
            "conguaglio": "0",
        },
    )


def test_una_foil_scambiata_resta_foil_e_vale_da_foil(client, db, mercato):
    ada, bruno, _ = mercato
    _shanks_foil(db, ada.id)
    proposta = _proponi_foil(ada, db, "bruno")
    assert proposta.status_code == 201, proposta.text
    assert proposta.json()["do"][0]["foil"] is True
    assert Decimal(proposta.json()["valore_do"]) == Decimal("100.00")

    fatto = bruno.chiama("POST", f"/api/scambi/{proposta.json()['id']}/accetta")
    assert fatto.status_code == 200, fatto.text
    arrivata = [p for p in _posizioni(db, bruno.id) if p.carta_id == _carta(db, "OP01-120").id]
    assert len(arrivata) == 1 and arrivata[0].foil is True
    # Di Ada esce la copia foil: le sue due Shanks normali restano intatte.
    venduta = (
        db.query(Vendita)
        .join(PosizionePortafoglio)
        .filter(PosizionePortafoglio.utente_id == ada.id)
        .one()
    )
    assert venduta.posizione.foil is True


def test_chi_ha_solo_la_normale_non_puo_dare_la_foil(client, db, mercato):
    ada, bruno, _ = mercato
    _shanks_foil(db, bruno.id)
    r = _proponi_foil(ada, db, "bruno")
    assert r.status_code == 409 and "foil" in r.json()["detail"]


def test_la_normale_non_esce_dalla_foil(client, db, mercato):
    # Ada ha una foil e due normali: dare tre normali non pesca dalla foil.
    ada, _, _ = mercato
    _shanks_foil(db, ada.id)
    r = ada.chiama(
        "POST",
        "/api/scambi",
        json={
            "username": "bruno",
            "do": [_voce(db, "OP01-120", quantita=3)],
            "ricevo": [_voce(db, "OP01-016")],
            "conguaglio": "0",
        },
    )
    assert r.status_code == 409


def test_foil_solo_se_la_carta_ha_la_foil_a_parte(client, db, mercato):
    ada, _, _ = mercato
    r = _proponi_foil(ada, db, "bruno")
    assert r.status_code == 422


def test_scambio_accettato_aggiorna_i_due_portafogli(client, db, mercato):
    ada, bruno, _ = mercato
    r = _proponi(ada, db, "bruno", do=["OP01-120"], ricevo=["OP01-016"], conguaglio="5.00")
    assert r.status_code == 201, r.text
    proposta = r.json()
    assert proposta["stato"] == "inviata" and proposta["posso_annullare"] is True
    assert Decimal(proposta["valore_do"]) == Decimal("40.00")
    assert Decimal(proposta["valore_ricevo"]) == Decimal("10.00")
    # Bruno ha l'avviso nella campanella.
    assert db.query(Notifica).filter_by(utente_id=bruno.id, tipo="scambio").count() == 1

    vista_bruno = bruno.chiama("GET", "/api/scambi").json()
    assert vista_bruno["da_rispondere"] == 1
    assert Decimal(vista_bruno["in_corso"][0]["conguaglio"]) == Decimal("-5.00")  # lo riceve

    fatto = bruno.chiama("POST", f"/api/scambi/{proposta['id']}/accetta")
    assert fatto.status_code == 200, fatto.text
    assert fatto.json()["stato"] == "accettata"

    # Ada: ha dato 1 Shanks (40) e 5 €, ha ricevuto 1 Nami (10).
    vendita_ada = (
        db.query(Vendita)
        .join(PosizionePortafoglio)
        .filter(PosizionePortafoglio.utente_id == ada.id)
        .one()
    )
    assert (vendita_ada.quantita, vendita_ada.prezzo_unitario) == (1, Decimal("5.00"))
    assert vendita_ada.piattaforma == "scambio"
    nami_ada = _posizioni(db, ada.id)[-1]
    assert nami_ada.carta_id == _carta(db, "OP01-016").id
    assert nami_ada.costo_unitario == Decimal("10.00")  # entra al suo valore di oggi

    # Bruno: ha dato la Nami, ha ricevuto Shanks e 5 €.
    vendita_bruno = (
        db.query(Vendita)
        .join(PosizionePortafoglio)
        .filter(PosizionePortafoglio.utente_id == bruno.id)
        .one()
    )
    assert vendita_bruno.prezzo_unitario == Decimal("45.00")  # 40 di Shanks + 5 ricevuti
    shanks_bruno = _posizioni(db, bruno.id)[-1]
    assert shanks_bruno.carta_id == _carta(db, "OP01-120").id
    assert (shanks_bruno.quantita, shanks_bruno.condizione) == (1, "NM")
    assert shanks_bruno.costo_unitario == Decimal("40.00")  # entra al suo valore di oggi

    storico = ada.chiama("GET", "/api/scambi").json()["storico"][0]
    assert [e["azione"] for e in storico["eventi"]] == ["inviata", "accettata"]
    # Dopo l'accordo il valore resta quello del giorno dell'accordo.
    assert Decimal(storico["do"][0]["valore_unitario"]) == Decimal("40.00")


def test_controproposta_ripassa_il_turno(client, db, mercato):
    ada, bruno, _ = mercato
    sid = _proponi(ada, db, "bruno", do=["OP01-120"], ricevo=["OP01-016"]).json()["id"]
    assert ada.chiama("POST", f"/api/scambi/{sid}/accetta").status_code == 409  # non tocca a lei

    contro = bruno.chiama(
        "POST",
        f"/api/scambi/{sid}/controproposta",
        json={
            "do": [_voce(db, "OP01-016")],
            "ricevo": [_voce(db, "OP01-120")],
            "conguaglio": "-10",
        },
    )
    assert contro.status_code == 200, contro.text
    assert contro.json()["stato"] == "controproposta"
    assert contro.json()["tocca_a_me"] is False

    per_ada = ada.chiama("GET", "/api/scambi").json()["in_corso"][0]
    assert per_ada["tocca_a_me"] is True
    assert Decimal(per_ada["conguaglio"]) == Decimal("10.00")  # ora lo paga Ada
    assert bruno.chiama("POST", f"/api/scambi/{sid}/accetta").status_code == 409

    assert ada.chiama("POST", f"/api/scambi/{sid}/accetta").status_code == 200
    eventi = [e["azione"] for e in ada.chiama("GET", "/api/scambi").json()["storico"][0]["eventi"]]
    assert eventi == ["inviata", "controproposta", "accettata"]


def test_rifiutare_e_annullare(client, db, mercato):
    ada, bruno, _ = mercato
    primo = _proponi(ada, db, "bruno", do=["OP01-120"], ricevo=["OP01-016"]).json()["id"]
    assert bruno.chiama("POST", f"/api/scambi/{primo}/annulla").status_code == 409
    assert ada.chiama("POST", f"/api/scambi/{primo}/annulla").json()["stato"] == "annullata"
    assert bruno.chiama("POST", f"/api/scambi/{primo}/accetta").status_code == 409  # chiuso

    secondo = _proponi(ada, db, "bruno", do=["OP01-120"], ricevo=["OP01-016"]).json()["id"]
    assert bruno.chiama("POST", f"/api/scambi/{secondo}/rifiuta").json()["stato"] == "rifiutata"
    # Nessuna carta si è mossa.
    assert db.query(Vendita).count() == 0


def test_solo_tra_amici_e_con_carte_che_hai(client, db, mercato):
    ada, bruno, carla = mercato
    assert (
        _proponi(ada, db, "carla", do=["OP01-120"], ricevo=[], conguaglio="-1").status_code == 403
    )
    # Bruno non ha Shanks: non può offrirlo.
    r = _proponi(bruno, db, "ada", do=["OP01-120"], ricevo=["OP01-016"])
    assert r.status_code == 409 and "mancano" in r.json()["detail"]
    # Né carte né conguaglio: niente da scambiare.
    vuota = ada.chiama("POST", "/api/scambi", json={"username": "bruno", "do": [], "ricevo": []})
    assert vuota.status_code == 422
    # Lo scambio di altri non si vede.
    sid = _proponi(ada, db, "bruno", do=["OP01-120"], ricevo=["OP01-016"]).json()["id"]
    assert carla.chiama("POST", f"/api/scambi/{sid}/accetta").status_code == 404
    assert carla.chiama("GET", "/api/scambi").json()["in_corso"] == []


def test_accordo_impossibile_se_le_carte_non_ci_sono_piu(client, db, mercato):
    ada, bruno, _ = mercato
    sid = _proponi(ada, db, "bruno", do=["OP01-120"], ricevo=["OP01-016"]).json()["id"]
    # Bruno vende la sua Nami prima di accettare: non può più concludere.
    nami = _posizioni(db, bruno.id)[0]
    db.add(Vendita(posizione=nami, quantita=1, prezzo_unitario=Decimal("9"), data_vendita=OGGI))
    db.commit()
    r = bruno.chiama("POST", f"/api/scambi/{sid}/accetta")
    assert r.status_code == 409
    assert ada.chiama("GET", "/api/scambi").json()["in_corso"][0]["stato"] == "inviata"

    # Se è Ada a non averle più, Bruno vede un messaggio che non dice cosa le manca.
    db.query(Vendita).delete()
    db.commit()
    for p in _posizioni(db, ada.id):
        db.add(
            Vendita(
                posizione=p, quantita=p.quantita, prezzo_unitario=Decimal("1"), data_vendita=OGGI
            )
        )
    db.commit()
    r = bruno.chiama("POST", f"/api/scambi/{sid}/accetta")
    assert r.status_code == 409 and "Shanks" not in r.json()["detail"]


def test_scambi_possibili_rispettano_la_privacy(client, db, mercato):
    ada, bruno, _ = mercato
    db.add(DesiderioWishlist(utente_id=bruno.id, carta_id=_carta(db, "OP01-120").id))
    db.commit()

    nascosti = bruno.chiama("GET", "/api/scambi/possibili/ada").json()
    assert nascosti["suoi_doppioni_visibili"] is False and nascosti["da_lui"] == []

    imposta(ada, doppioni="amici")
    visibili = bruno.chiama("GET", "/api/scambi/possibili/ada").json()
    assert [d["codice"] for d in visibili["da_lui"]] == ["OP01-120"]
    assert visibili["sua_wishlist_visibile"] is False and visibili["da_te"] == []
