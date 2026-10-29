"""Notifiche tra amici: richieste, accettazioni, doppioni che cerchi, interruttori e attività."""

# Le fixture (db, client, chiave) sono quelle dei test di accesso: ruff le vede come ridefinite.
# ruff: noqa: F811

from app.api.amicizie import get_invia_push
from app.db.modelli import DesiderioWishlist, IscrizionePush, PosizionePortafoglio
from app.notifiche.push import EsitoPush
from tests.test_accesso import chiave, client, db, intestazione, registra  # noqa: F401
from tests.test_amicizie import Persona
from tests.test_privacy_amici import _catalogo, imposta


def notifiche(persona):
    return persona.chiama("GET", "/api/notifiche").json()


def preferenze(persona, **cambi):
    stato = persona.chiama("GET", "/api/notifiche/preferenze").json()
    campi = (
        "avvisi_prezzo",
        "nuovi_ribassi",
        "push",
        "email",
        "amicizie",
        "scambi",
        "doppioni_amici",
    )
    corpo = {c: stato[c] for c in campi} | cambi
    r = persona.chiama("PUT", "/api/notifiche/preferenze", json=corpo)
    assert r.status_code == 200
    return r.json()


def aggiungi(persona, carta_id, quantita=1):
    return persona.chiama(
        "POST",
        "/api/portafoglio/acquisti",
        json={"carta_id": carta_id, "quantita": quantita, "lingua": "en", "costo_unitario": "1"},
    )


def amici(ada, bruno):
    ada.chiedi(bruno)
    rid = bruno.richieste()["ricevute"][0]["id"]
    bruno.chiama("POST", f"/api/amici/richieste/{rid}/accetta")


# ---------- richiesta d'amicizia ----------


def test_la_richiesta_arriva_in_campanella_e_l_accettazione_pure(client):
    ada, bruno = Persona(client, "ada"), Persona(client, "bruno")
    ada.chiedi(bruno)
    n = notifiche(bruno)
    assert n["n_non_lette"] == 1
    voce = n["notifiche"][0]
    assert voce["tipo"] == "amicizia" and "Ada" in voce["titolo"] and voce["url"] == "/amici"
    assert notifiche(ada)["n_non_lette"] == 0  # chi chiede non riceve niente

    rid = bruno.richieste()["ricevute"][0]["id"]
    bruno.chiama("POST", f"/api/amici/richieste/{rid}/accetta")
    # La richiesta non letta non serve più; ada sa che è stata accettata.
    assert notifiche(bruno)["notifiche"] == []
    voce = notifiche(ada)["notifiche"][0]
    assert voce["tipo"] == "amicizia_accettata" and voce["url"] == "/u/bruno"


def test_richiesta_ritirata_sparisce_dalla_campanella(client):
    ada, bruno = Persona(client, "ada"), Persona(client, "bruno")
    ada.chiedi(bruno)
    rid = ada.richieste()["inviate"][0]["id"]
    ada.chiama("DELETE", f"/api/amici/richieste/{rid}")
    assert notifiche(bruno)["notifiche"] == []


def test_richieste_incrociate_avvisano_chi_aveva_chiesto(client):
    ada, bruno = Persona(client, "ada"), Persona(client, "bruno")
    ada.chiedi(bruno)
    bruno.chiedi(ada)
    assert [n["tipo"] for n in notifiche(ada)["notifiche"]] == ["amicizia_accettata"]
    assert notifiche(bruno)["notifiche"] == []


def test_interruttore_amicizie_spegne_le_richieste(client):
    ada, bruno = Persona(client, "ada"), Persona(client, "bruno")
    preferenze(bruno, amicizie=False)
    ada.chiedi(bruno)
    assert notifiche(bruno)["notifiche"] == []
    # La richiesta c'è comunque nella pagina Amici.
    assert len(bruno.richieste()["ricevute"]) == 1


# ---------- scambi ----------


def _proponi(ada, carta_id):
    return ada.chiama(
        "POST",
        "/api/scambi",
        json={
            "username": "bruno",
            "do": [{"carta_id": carta_id, "lingua": "en"}],
            "conguaglio": "-1",
        },
    )


def test_la_proposta_di_scambio_avvisa_e_l_interruttore_la_spegne(client, db):
    ada, bruno = Persona(client, "ada"), Persona(client, "bruno")
    shanks, _ = _catalogo(db)
    amici(ada, bruno)
    db.add(
        PosizionePortafoglio(
            utente_id=ada.id, carta_id=shanks.id, quantita=2, lingua="en", costo_unitario=1
        )
    )
    db.commit()
    assert _proponi(ada, shanks.id).status_code == 201
    assert [n["tipo"] for n in notifiche(bruno)["notifiche"]] == ["scambio"]

    preferenze(bruno, scambi=False)
    assert _proponi(ada, shanks.id).status_code == 201
    assert len(notifiche(bruno)["notifiche"]) == 1


# ---------- doppioni che cerchi ----------


def _scenario(client, db, livello="amici"):
    ada, bruno = Persona(client, "ada"), Persona(client, "bruno")
    shanks, nami = _catalogo(db)
    amici(ada, bruno)
    imposta(ada, doppioni=livello)
    db.add(DesiderioWishlist(utente_id=bruno.id, carta_id=shanks.id))
    db.add(DesiderioWishlist(utente_id=bruno.id, carta_id=nami.id))
    db.commit()
    return ada, bruno, shanks, nami


def test_doppione_nuovo_che_cerchi_avvisa(client, db):
    ada, bruno, shanks, _ = _scenario(client, db)
    assert aggiungi(ada, shanks.id).status_code == 201
    assert notifiche(bruno)["n_non_lette"] == 0  # una sola copia: non è un doppione
    assert aggiungi(ada, shanks.id).status_code == 201
    voce = notifiche(bruno)["notifiche"][0]
    assert voce["tipo"] == "doppioni" and "Ada" in voce["titolo"] and voce["url"] == "/u/ada"


def test_doppioni_di_piu_carte_si_raggruppano(client, db):
    ada, bruno, shanks, nami = _scenario(client, db)
    aggiungi(ada, shanks.id, quantita=2)
    aggiungi(ada, nami.id, quantita=2)
    n = notifiche(bruno)
    assert len(n["notifiche"]) == 1
    assert n["notifiche"][0]["n"] == 2 and "2 doppioni" in n["notifiche"][0]["titolo"]


def test_se_i_doppioni_sono_privati_nessun_avviso(client, db):
    ada, bruno, shanks, _ = _scenario(client, db, livello="io")
    aggiungi(ada, shanks.id, quantita=3)
    assert notifiche(bruno)["notifiche"] == []


def test_non_avvisa_chi_non_e_amico_ne_chi_non_cerca_la_carta(client, db):
    ada, bruno, shanks, _ = _scenario(client, db)
    carla = Persona(client, "carla")
    db.query(DesiderioWishlist).filter_by(utente_id=bruno.id).delete()
    db.commit()
    aggiungi(ada, shanks.id, quantita=3)
    assert notifiche(bruno)["notifiche"] == [] and notifiche(carla)["notifiche"] == []


def test_interruttore_doppioni_amici(client, db):
    ada, bruno, shanks, _ = _scenario(client, db)
    preferenze(bruno, doppioni_amici=False)
    aggiungi(ada, shanks.id, quantita=3)
    assert notifiche(bruno)["notifiche"] == []


def test_un_blocco_ferma_gli_avvisi(client, db):
    ada, bruno, shanks, _ = _scenario(client, db)
    bruno.chiama("POST", "/api/amici/blocchi", json={"username": "ada"})
    aggiungi(ada, shanks.id, quantita=3)
    assert notifiche(bruno)["notifiche"] == []


# ---------- push ----------


def test_la_push_parte_con_tag_e_rispetta_l_interruttore_push(client, db):
    ada, bruno, shanks, _ = _scenario(client, db)
    db.add(
        IscrizionePush(utente_id=bruno.id, endpoint="https://push.example/1", p256dh="k", auth="a")
    )
    db.commit()
    inviati = []

    def finta(iscrizione, messaggio):
        inviati.append(messaggio)
        return EsitoPush.INVIATA

    client.app.dependency_overrides[get_invia_push] = lambda: finta
    try:
        carla = Persona(client, "carla")
        carla.chiedi(bruno)
        assert len(inviati) == 1 and inviati[0].tag == f"amicizia:{carla.id}"
        preferenze(bruno, push=False)
        Persona(client, "dora").chiedi(bruno)
        assert len(inviati) == 1  # push spente: resta solo la campanella
        assert notifiche(bruno)["n_non_lette"] == 2
    finally:
        client.app.dependency_overrides.pop(get_invia_push, None)


# ---------- bacheca attività ----------


def test_attivita_solo_di_chi_la_mostra(client, db):
    ada, bruno = Persona(client, "ada"), Persona(client, "bruno")
    shanks, nami = _catalogo(db)
    amici(ada, bruno)
    carla = Persona(client, "carla")
    amici(carla, bruno)
    aggiungi(ada, shanks.id)
    aggiungi(carla, nami.id)
    # Di default nessuno mostra l'attività.
    assert bruno.chiama("GET", "/api/amici/attivita").json() == []

    imposta(ada, attivita="amici")
    righe = bruno.chiama("GET", "/api/amici/attivita").json()
    assert [(r["persona"]["username"], r["codice"]) for r in righe] == [("ada", "OP01-120")]
    # Mai prezzi né quantità.
    assert set(righe[0]) == {"persona", "carta_id", "codice", "nome", "immagine_url", "quando"}

    # Chi non è amico non la vede, e ada non vede la propria attraverso questa pagina.
    dora = Persona(client, "dora")
    assert dora.chiama("GET", "/api/amici/attivita").json() == []
    assert ada.chiama("GET", "/api/amici/attivita").json() == []


def test_attivita_non_include_chi_ha_bloccato(client, db):
    ada, bruno = Persona(client, "ada"), Persona(client, "bruno")
    shanks, _ = _catalogo(db)
    amici(ada, bruno)
    imposta(ada, attivita="tutti")
    aggiungi(ada, shanks.id)
    assert len(bruno.chiama("GET", "/api/amici/attivita").json()) == 1
    bruno.chiama("POST", "/api/amici/blocchi", json={"username": "ada"})
    assert bruno.chiama("GET", "/api/amici/attivita").json() == []


def test_preferenze_nuove_hanno_i_default(client):
    ada = Persona(client, "ada")
    stato = ada.chiama("GET", "/api/notifiche/preferenze").json()
    assert stato["amicizie"] and stato["scambi"] and stato["doppioni_amici"]
