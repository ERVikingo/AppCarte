"""Schermata Amici e collezione di un amico: i numeri nell'elenco, le righe della collezione e
gli incroci con la propria collezione. Come sempre: niente oltre a quello che l'amico mostra."""

# Le fixture (db, client, chiave) sono quelle dei test di accesso: ruff le vede come ridefinite.
# ruff: noqa: F811

from datetime import date
from decimal import Decimal

from app.db.modelli import Carta, DesiderioWishlist, PrezzoGiornaliero
from tests.test_accesso import chiave, client, db, intestazione, registra  # noqa: F401
from tests.test_privacy_amici import SEGRETO_PAGATO, amici, guarda, imposta  # noqa: F401


def _shanks(db):
    return db.query(Carta).filter_by(codice="OP01-120").one()


def _prezzo(db, carta, valore):
    db.add(
        PrezzoGiornaliero(
            carta=carta,
            data=date(2026, 10, 28),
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
    db.commit()


def _amica_di(bruno, nome="ada"):
    return next(a for a in bruno.chiama("GET", "/api/amici").json() if a["username"] == nome)


def test_di_default_l_elenco_non_mostra_numeri(client, amici):
    ada, bruno, _ = amici
    numeri = _amica_di(bruno)["numeri"]
    assert numeri == {
        "valore_totale": None,
        "n_carte": None,
        "n_doppioni": None,
        "n_che_cerchi": None,
    }
    assert "email" not in _amica_di(bruno)


def test_numeri_visibili_agli_amici(client, db, amici):
    ada, bruno, _ = amici
    _prezzo(db, _shanks(db), "40.00")
    db.add(DesiderioWishlist(utente_id=bruno.id, carta_id=_shanks(db).id))
    db.commit()
    imposta(ada, valore_totale="amici", portafoglio="tutti", doppioni="amici")

    numeri = _amica_di(bruno)["numeri"]

    assert Decimal(numeri["valore_totale"]) == Decimal("80.00")  # 2 copie da 40
    assert numeri["n_carte"] == 2
    assert numeri["n_doppioni"] == 1
    assert numeri["n_che_cerchi"] == 1  # il doppione di Ada è nella wishlist di Bruno


def test_solo_io_resta_privato_anche_nell_elenco(client, db, amici):
    ada, bruno, _ = amici
    imposta(ada, portafoglio="amici")  # valore e doppioni restano "solo io"
    numeri = _amica_di(bruno)["numeri"]
    assert numeri["n_carte"] == 2
    assert numeri["valore_totale"] is None
    assert numeri["n_doppioni"] is None and numeri["n_che_cerchi"] is None


def test_righe_della_collezione_con_carta_e_valore_solo_se_visibile(client, db, amici):
    ada, bruno, _ = amici
    _prezzo(db, _shanks(db), "40.00")

    imposta(ada, portafoglio="amici")
    senza_valore = guarda(client, bruno, "/portafoglio").json()
    riga = senza_valore["righe"][0]
    assert riga["carta_id"] == _shanks(db).id
    assert riga["valore_unitario"] is None
    assert senza_valore["valori_visibili"] is False
    assert SEGRETO_PAGATO not in str(senza_valore)

    imposta(ada, portafoglio="amici", valore_totale="amici")
    con_valore = guarda(client, bruno, "/portafoglio").json()
    assert con_valore["valori_visibili"] is True
    assert Decimal(con_valore["righe"][0]["valore_unitario"]) == Decimal("40.00")
    assert con_valore["righe"][0]["costo_unitario"] is None  # quanto ha pagato resta suo


def test_incroci_sono_solo_le_mie_carte(client, db, amici):
    ada, bruno, _ = amici
    db.add(DesiderioWishlist(utente_id=bruno.id, carta_id=_shanks(db).id))
    db.commit()

    di_ada = ada.chiama("GET", "/api/fiera/incroci").json()
    di_bruno = bruno.chiama("GET", "/api/fiera/incroci").json()

    assert di_ada == {
        "possedute": [_shanks(db).id],
        "doppie": [_shanks(db).id],
        "cercate": [db.query(Carta).filter_by(codice="OP01-016").one().id],
    }
    assert di_bruno == {"possedute": [], "doppie": [], "cercate": [_shanks(db).id]}
    assert client.get("/api/fiera/incroci").status_code == 401
