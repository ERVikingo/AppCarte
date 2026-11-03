"""Push sugli scambi: proposta, controproposta, accettazione, rifiuto e ritiro.

Le fixture vengono dai test degli scambi: Ada ha 2 Shanks, Bruno una Nami, sono amici. Le push
non partono davvero: una funzione finta al posto di quella vera raccoglie i messaggi.
"""

# Le fixture (db, client, chiave) sono quelle dei test di accesso: ruff le vede come ridefinite.
# ruff: noqa: F811

import pytest

from app.db.modelli import IscrizionePush
from app.notifiche.push import EsitoPush, get_invia_push
from tests.test_accesso import chiave, client, db, intestazione, registra  # noqa: F401
from tests.test_notifiche_amici import notifiche, preferenze
from tests.test_privacy_amici import amici  # noqa: F401
from tests.test_scambi_e_classifiche import _proponi, _voce, mercato  # noqa: F401


@pytest.fixture
def push(client, db, mercato):
    """Ada e Bruno hanno un telefono iscritto; restituisce [(utente_id, messaggio), ...]."""
    ada, bruno, _ = mercato
    for persona in (ada, bruno):
        db.add(
            IscrizionePush(
                utente_id=persona.id,
                endpoint=f"https://push.example/{persona.id}",
                p256dh="k",
                auth="a",
            )
        )
    db.commit()
    inviati = []

    def finta(iscrizione, messaggio):
        inviati.append((iscrizione.utente_id, messaggio))
        return EsitoPush.INVIATA

    client.app.dependency_overrides[get_invia_push] = lambda: finta
    yield inviati
    client.app.dependency_overrides.pop(get_invia_push, None)


def _proposta(ada, db):
    r = _proponi(ada, db, "bruno", do=["OP01-120"], ricevo=["OP01-016"])
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_la_proposta_manda_la_push_a_chi_deve_rispondere(db, mercato, push):
    ada, bruno, _ = mercato
    sid = _proposta(ada, db)
    assert len(push) == 1
    destinatario, messaggio = push[0]
    assert destinatario == bruno.id
    assert "Ada" in messaggio.titolo and "propone" in messaggio.titolo
    # Il tocco sulla notifica apre proprio questo scambio.
    assert messaggio.url == f"/scambi#scambio-{sid}"
    assert messaggio.tag == f"scambio:{sid}"


def test_controproposta_e_accettazione_avvisano_l_altro(db, mercato, push):
    ada, bruno, _ = mercato
    sid = _proposta(ada, db)
    contro = bruno.chiama(
        "POST",
        f"/api/scambi/{sid}/controproposta",
        json={"do": [_voce(db, "OP01-016")], "ricevo": [_voce(db, "OP01-120")], "conguaglio": "0"},
    )
    assert contro.status_code == 200, contro.text
    assert push[-1][0] == ada.id and "controproposta" in push[-1][1].titolo

    assert ada.chiama("POST", f"/api/scambi/{sid}/accetta").status_code == 200
    assert push[-1][0] == bruno.id and "accettato" in push[-1][1].titolo
    assert [d for d, _ in push] == [bruno.id, ada.id, bruno.id]
    assert {m.tag for _, m in push} == {f"scambio:{sid}"}


def test_rifiuto_avvisa_chi_aveva_proposto(db, mercato, push):
    ada, bruno, _ = mercato
    sid = _proposta(ada, db)
    assert bruno.chiama("POST", f"/api/scambi/{sid}/rifiuta").status_code == 200
    assert push[-1][0] == ada.id and "rifiutato" in push[-1][1].titolo
    assert push[-1][1].url == f"/scambi#scambio-{sid}"


def test_il_ritiro_avvisa_e_sostituisce_la_proposta_non_letta(db, mercato, push):
    ada, bruno, _ = mercato
    sid = _proposta(ada, db)
    assert ada.chiama("POST", f"/api/scambi/{sid}/annulla").status_code == 200
    assert push[-1][0] == bruno.id and "ritirato" in push[-1][1].titolo
    # Stesso tag: sul telefono la push nuova prende il posto della vecchia.
    assert push[-1][1].tag == push[0][1].tag
    # In campanella resta una notifica sola, con l'ultima novità.
    voci = notifiche(bruno)["notifiche"]
    assert len(voci) == 1 and "ritirato" in voci[0]["titolo"]


def test_scambi_diversi_restano_notifiche_separate(db, mercato, push):
    ada, bruno, _ = mercato
    primo, secondo = _proposta(ada, db), _proposta(ada, db)
    assert push[0][1].tag != push[1][1].tag
    assert {v["url"] for v in notifiche(bruno)["notifiche"]} == {
        f"/scambi#scambio-{primo}",
        f"/scambi#scambio-{secondo}",
    }


def test_interruttori_push_e_scambi(db, mercato, push):
    ada, bruno, _ = mercato
    preferenze(bruno, push=False)
    _proposta(ada, db)
    assert push == []  # resta solo la campanella
    assert notifiche(bruno)["n_non_lette"] == 1

    preferenze(bruno, push=True, scambi=False)
    _proposta(ada, db)
    assert push == [] and notifiche(bruno)["n_non_lette"] == 1


def test_un_dispositivo_non_piu_iscritto_viene_tolto(db, client, mercato, push):
    ada, bruno, _ = mercato
    client.app.dependency_overrides[get_invia_push] = lambda: lambda i, m: EsitoPush.SCADUTA
    _proposta(ada, db)
    assert db.query(IscrizionePush).filter_by(utente_id=bruno.id).count() == 0
    assert db.query(IscrizionePush).filter_by(utente_id=ada.id).count() == 1
