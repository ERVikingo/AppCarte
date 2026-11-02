"""I conti di uno scambio: il risultato (realizzato + latente) deve essere quello vero.

Chi scambia non guadagna né perde per il solo fatto di scambiare: il risultato di ognuno è
valore delle carte ricevute - costo delle carte date - conguaglio pagato (o + ricevuto).
Con scambi in cui i valori non tornano (il caso normale) i conti devono dare lo stesso numero.
"""

# Le fixture (db, client, chiave) sono quelle dei test di accesso: ruff le vede come ridefinite.
# ruff: noqa: F811

from decimal import Decimal

from app.db.modelli import PosizionePortafoglio
from tests.test_accesso import chiave, client, db, intestazione, registra  # noqa: F401
from tests.test_privacy_amici import amici  # noqa: F401
from tests.test_scambi_e_classifiche import _posizioni, _proponi, mercato  # noqa: F401

# Prezzi del `mercato`: Shanks 40 €, Nami 10 €.


def _una_copia_a_un_euro(db):
    """Una sola copia per carta, pagata 1 €: così il risultato è solo quello dello scambio."""
    db.query(PosizionePortafoglio).update({"costo_unitario": Decimal("1"), "quantita": 1})
    db.commit()


def _risultato(persona) -> Decimal:
    """Profitto realizzato + latente, come li vede l'utente."""
    realizzato = persona.chiama("GET", "/api/portafoglio/vendite").json()["profitto_realizzato"]
    latente = persona.chiama("GET", "/api/portafoglio/riepilogo").json()["profitto_latente"]
    return Decimal(realizzato) + Decimal(latente)


def _scambia(db, ada, bruno, conguaglio):
    """Ada dà uno Shanks (40 €) e riceve una Nami (10 €); `conguaglio` > 0 lo paga Ada."""
    _una_copia_a_un_euro(db)
    proposta = _proponi(
        ada, db, "bruno", do=["OP01-120"], ricevo=["OP01-016"], conguaglio=conguaglio
    )
    assert proposta.status_code == 201, proposta.text
    fatto = bruno.chiama("POST", f"/api/scambi/{proposta.json()['id']}/accetta")
    assert fatto.status_code == 200, fatto.text


def test_scambio_in_cui_i_valori_non_tornano_non_inventa_perdite(client, db, mercato):
    ada, bruno, _ = mercato
    _scambia(db, ada, bruno, "5.00")
    # Ada: riceve una Nami da 10, ha dato uno Shanks pagato 1 e ha messo 5 € -> 10 - 1 - 5
    assert _risultato(ada) == Decimal("4.00")
    # Bruno: riceve uno Shanks da 40 e 5 €, ha dato una Nami pagata 1 -> 40 - 1 + 5
    assert _risultato(bruno) == Decimal("44.00")


def test_scambio_in_pari_non_ha_guadagno_ai_prezzi_di_oggi(client, db, mercato):
    ada, bruno, _ = mercato
    _scambia(db, ada, bruno, "-30.00")  # Ada riceve 30 €: 40 = 10 + 30
    latente_ada = Decimal(
        ada.chiama("GET", "/api/portafoglio/riepilogo").json()["profitto_latente"]
    )
    assert latente_ada == Decimal("0.00")  # la Nami entra al suo valore di oggi
    assert _risultato(ada) == Decimal("39.00")  # 10 + 30 - 1
    assert _risultato(bruno) == Decimal("9.00")  # 40 - 30 - 1


def test_conguaglio_oltre_il_valore_ricevuto_resta_una_perdita(client, db, mercato):
    ada, bruno, _ = mercato
    _scambia(db, ada, bruno, "50.00")
    # Ada: 10 - 1 - 50. Il ricavo di una vendita non può essere negativo: la parte che non si
    # riesce a mettere nel ricavo finisce nel costo della carta ricevuta e non si perde.
    assert _risultato(ada) == Decimal("-41.00")
    assert _risultato(bruno) == Decimal("89.00")


def test_carte_ricevute_senza_prezzo_non_fanno_una_perdita_finta(client, db, mercato):
    ada, bruno, _ = mercato
    from app.db.modelli import PrezzoGiornaliero

    db.query(PrezzoGiornaliero).filter(PrezzoGiornaliero.carta_id != 0).delete()
    db.commit()
    _scambia(db, ada, bruno, "0")
    # Senza prezzi non si sa quanto valgono le carte: lo scambio si considera alla pari e non
    # si registra nessuna perdita (né guadagno) per il solo fatto di scambiare.
    for persona in (ada, bruno):
        realizzato = persona.chiama("GET", "/api/portafoglio/vendite").json()["profitto_realizzato"]
        assert Decimal(realizzato) == Decimal("0.00")
