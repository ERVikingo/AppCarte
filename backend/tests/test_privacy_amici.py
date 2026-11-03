"""Privacy a livelli (io / amici / tutti), anteprima, inviti e ricerca per nome.

Qui si prova soprattutto che NIENTE di privato esce: ogni elenco sul profilo di un altro
risponde 403 e senza dati quando la voce non è visibile a chi guarda.
"""

# Le fixture (db, client, chiave) sono quelle dei test di accesso: ruff le vede come ridefinite.
# ruff: noqa: F811

from decimal import Decimal

import pytest

from app.api import amicizie
from app.db.modelli import Carta, DesiderioWishlist, Gioco, PosizionePortafoglio, SetCarte
from tests.test_accesso import chiave, client, db, intestazione, registra  # noqa: F401
from tests.test_amicizie import Persona

VOCI = ("valore_totale", "portafoglio", "acquisti", "wishlist", "doppioni", "attivita")
SEGRETO_PAGATO = "123.45"  # quanto Ada ha pagato: non deve mai uscire se non è "acquisti"


def _catalogo(db):
    gioco = db.query(Gioco).one()
    op01 = SetCarte(gioco=gioco, codice="op01", nome="OP-01: Romance Dawn")
    shanks = Carta(set_carte=op01, codice="OP01-120", nome="Shanks")
    nami = Carta(set_carte=op01, codice="OP01-016", nome="Nami")
    db.add_all([op01, shanks, nami])
    db.commit()
    return shanks, nami


@pytest.fixture
def amici(client, db):
    ada = Persona(client, "ada")
    bruno = Persona(client, "bruno")
    carla = Persona(client, "carla")
    shanks, nami = _catalogo(db)
    db.add_all(
        [
            # Due copie della stessa carta: una è doppione.
            PosizionePortafoglio(
                utente_id=ada.id,
                carta_id=shanks.id,
                quantita=2,
                lingua="en",
                condizione="NM",
                costo_unitario=Decimal(SEGRETO_PAGATO),
            ),
            DesiderioWishlist(
                utente_id=ada.id,
                carta_id=nami.id,
                prezzo_target=Decimal("77.77"),
                note="segreto di ada",
            ),
        ]
    )
    db.commit()
    ada.chiedi(bruno)
    rid = bruno.richieste()["ricevute"][0]["id"]
    bruno.chiama("POST", f"/api/amici/richieste/{rid}/accetta")
    return ada, bruno, carla


def imposta(ada, **livelli):
    corpo = {voce: "io" for voce in VOCI} | livelli
    r = ada.chiama("PUT", "/api/accesso/io/privacy", json=corpo)
    assert r.status_code == 200
    return r.json()["privacy"]


def guarda(client, persona, percorso, ospite=False):
    return client.get(f"/api/profili/ada{percorso}", headers=None if ospite else persona.h)


ELENCHI = ("/portafoglio", "/wishlist", "/doppioni", "/attivita")
VOCE_DI = {
    "/portafoglio": "portafoglio",
    "/wishlist": "wishlist",
    "/doppioni": "doppioni",
    "/attivita": "attivita",
}


# ---------- di partenza: tutto privato, anche per gli amici ----------


def test_di_default_ne_un_amico_ne_un_estraneo_vedono_niente(client, amici):
    ada, bruno, carla = amici
    for chi, ospite in ((bruno, False), (carla, False), (None, True)):
        for percorso in ELENCHI:
            r = guarda(client, chi, percorso, ospite)
            assert r.status_code == 403, (chi and chi.nome, percorso)
            # Nessun dato nella risposta di rifiuto.
            assert SEGRETO_PAGATO not in r.text and "Shanks" not in r.text and "Nami" not in r.text
        p = guarda(client, chi, "", ospite).json()
        assert p["valore_totale"] is None and p["n_carte"] is None
        assert not any(p["sezioni"].values())


def test_il_proprietario_vede_sempre_tutto(client, amici):
    ada, *_ = amici
    for percorso in ELENCHI:
        assert guarda(client, ada, percorso).status_code == 200
    portafoglio = guarda(client, ada, "/portafoglio").json()
    assert portafoglio["prezzi_visibili"] is True
    assert portafoglio["righe"][0]["costo_unitario"] == SEGRETO_PAGATO


# ---------- livello "amici" ----------


def test_amici_vede_l_amico_ma_non_l_estraneo(client, amici):
    ada, bruno, carla = amici
    imposta(ada, portafoglio="amici", wishlist="amici", doppioni="amici", attivita="amici")
    for percorso in ("/portafoglio", "/wishlist", "/doppioni", "/attivita"):
        assert guarda(client, bruno, percorso).status_code == 200, percorso
        assert guarda(client, carla, percorso).status_code == 403, percorso
        assert guarda(client, None, percorso, ospite=True).status_code == 403, percorso
    assert guarda(client, bruno, "").json()["come"] == "amici"
    assert guarda(client, carla, "").json()["come"] == "tutti"


def test_togliersi_dagli_amici_toglie_subito_la_visibilita(client, amici):
    ada, bruno, _ = amici
    imposta(ada, portafoglio="amici", doppioni="amici")
    assert guarda(client, bruno, "/doppioni").status_code == 200
    ada.chiama("DELETE", f"/api/amici/{bruno.id}")
    assert guarda(client, bruno, "/doppioni").status_code == 403
    assert guarda(client, bruno, "/portafoglio").status_code == 403


def test_una_richiesta_non_ancora_accettata_non_da_accesso(client, amici):
    ada, _, carla = amici
    imposta(ada, doppioni="amici")
    carla.chiedi(ada)  # in attesa
    assert guarda(client, carla, "/doppioni").status_code == 403


# ---------- livello "tutti" ----------


def test_tutti_vale_anche_per_chi_non_ha_l_account(client, amici):
    ada, _, carla = amici
    imposta(ada, doppioni="tutti", valore_totale="tutti", portafoglio="tutti")
    assert guarda(client, None, "/doppioni", ospite=True).status_code == 200
    p = guarda(client, None, "", ospite=True).json()
    assert p["valore_totale"] is not None and p["n_carte"] == 2
    assert guarda(client, carla, "/wishlist").status_code == 403  # quella resta chiusa


# ---------- quanto ho pagato ----------


def test_il_prezzo_pagato_resta_solo_mio_finche_non_lo_cambio(client, amici):
    ada, bruno, carla = amici
    imposta(ada, portafoglio="tutti")  # le carte si vedono, i prezzi no
    for chi, ospite in ((bruno, False), (carla, False), (None, True)):
        r = guarda(client, chi, "/portafoglio", ospite)
        assert r.status_code == 200
        assert SEGRETO_PAGATO not in r.text
        riga = r.json()["righe"][0]
        assert riga["costo_unitario"] is None and riga["data_acquisto"] is None
        assert r.json()["prezzi_visibili"] is False

    imposta(ada, portafoglio="tutti", acquisti="amici")
    assert guarda(client, bruno, "/portafoglio").json()["righe"][0]["costo_unitario"] == (
        SEGRETO_PAGATO
    )
    assert SEGRETO_PAGATO not in guarda(client, carla, "/portafoglio").text


def test_i_prezzi_pagati_non_escono_se_il_portafoglio_e_chiuso(client, amici):
    ada, bruno, _ = amici
    imposta(ada, portafoglio="io", acquisti="tutti")
    r = guarda(client, bruno, "/portafoglio")
    assert r.status_code == 403 and SEGRETO_PAGATO not in r.text


# ---------- niente di segreto negli elenchi ----------


def test_wishlist_e_attivita_non_rivelano_target_note_prezzi_o_quantita(client, amici):
    ada, bruno, _ = amici
    imposta(ada, **{voce: "tutti" for voce in VOCI if voce != "acquisti"})
    testo = "".join(guarda(client, bruno, p).text for p in ELENCHI) + guarda(client, bruno, "").text
    for segreto in ("77.77", "segreto di ada", SEGRETO_PAGATO, "esempio.it", "password"):
        assert segreto not in testo, segreto


def test_l_email_non_esce_mai_nemmeno_all_amico(client, amici):
    ada, bruno, _ = amici
    imposta(ada, **{voce: "tutti" for voce in VOCI})
    for percorso in ("",) + ELENCHI:
        assert "ada@esempio.it" not in guarda(client, bruno, percorso).text
    assert "ada@esempio.it" not in str(bruno.chiama("GET", "/api/amici").json())
    assert "ada@esempio.it" not in str(bruno.chiama("GET", "/api/amici/richieste").json())


# ---------- anteprima ----------


def test_anteprima_come_ti_vedono_amici_e_tutti(client, amici):
    ada, bruno, carla = amici
    imposta(ada, portafoglio="amici", doppioni="tutti", wishlist="io")
    reale = {
        "bruno": guarda(client, bruno, "/portafoglio").status_code,
        "carla": guarda(client, carla, "/portafoglio").status_code,
    }
    anteprima_amici = client.get("/api/profili/ada/portafoglio?come=amici", headers=ada.h)
    anteprima_tutti = client.get("/api/profili/ada/portafoglio?come=tutti", headers=ada.h)
    # L'anteprima dà la stessa risposta di chi guarda davvero.
    assert anteprima_amici.status_code == reale["bruno"] == 200
    assert anteprima_tutti.status_code == reale["carla"] == 403
    assert client.get("/api/profili/ada/doppioni?come=tutti", headers=ada.h).status_code == 200
    assert client.get("/api/profili/ada/wishlist?come=amici", headers=ada.h).status_code == 403
    p = client.get("/api/profili/ada?come=amici", headers=ada.h).json()
    assert p["come"] == "amici" and p["e_il_mio"] is True
    assert p["sezioni"]["portafoglio"] and not p["sezioni"]["wishlist"]
    assert client.get("/api/profili/ada", headers=ada.h).json()["come"] == "io"


def test_l_anteprima_non_da_poteri_agli_altri(client, amici):
    """`?come=amici` fatto da un estraneo non lo trasforma in amico."""
    ada, bruno, carla = amici
    imposta(ada, portafoglio="amici")
    r = client.get("/api/profili/ada/portafoglio?come=amici", headers=carla.h)
    assert r.status_code == 403
    assert client.get("/api/profili/ada/portafoglio?come=amici").status_code == 403
    assert client.get("/api/profili/ada?come=amici", headers=carla.h).json()["come"] == "tutti"


# ---------- blocco ----------


def test_chi_e_bloccato_non_vede_niente_nemmeno_se_e_tutti(client, amici):
    ada, bruno, carla = amici
    imposta(ada, **{voce: "tutti" for voce in VOCI})
    ada.chiama("POST", "/api/amici/blocchi", json={"username": "carla"})
    for percorso in ("",) + ELENCHI:
        assert guarda(client, carla, percorso).status_code == 404
        assert guarda(client, bruno, percorso).status_code == 200


# ---------- validazione ----------


@pytest.mark.parametrize("voce", VOCI)
def test_livello_non_valido(client, amici, voce):
    ada, *_ = amici
    r = ada.chiama("PUT", "/api/accesso/io/privacy", json={voce: "chiunque"})
    assert r.status_code == 422


def test_i_livelli_si_vedono_nel_profilo(client, amici):
    ada, *_ = amici
    imposta(ada, wishlist="amici", doppioni="tutti")
    privacy = ada.chiama("GET", "/api/accesso/io").json()["privacy"]
    assert privacy["wishlist"] == "amici" and privacy["doppioni"] == "tutti"
    assert privacy["acquisti"] == "io"


# ---------- inviti ----------


def test_link_d_invito_personale_e_rigenerabile(client, amici):
    ada, bruno, _ = amici
    primo = ada.chiama("GET", "/api/amici/invito").json()["codice"]
    assert len(primo) >= 16
    assert ada.chiama("GET", "/api/amici/invito").json()["codice"] == primo  # stabile
    assert bruno.chiama("GET", "/api/amici/invito").json()["codice"] != primo

    pubblico = client.get(f"/api/inviti/{primo}")
    assert pubblico.status_code == 200
    assert pubblico.json()["username"] == "ada" and "email" not in pubblico.text

    nuovo = ada.chiama("POST", "/api/amici/invito/rigenera").json()["codice"]
    assert nuovo != primo
    assert client.get(f"/api/inviti/{primo}").status_code == 404
    assert client.get(f"/api/inviti/{nuovo}").status_code == 200
    assert client.get("/api/inviti/inventato").status_code == 404


def test_chi_ha_gia_l_account_apre_il_link_e_diventano_amici(client, amici):
    ada, _, carla = amici
    codice = ada.chiama("GET", "/api/amici/invito").json()["codice"]
    r = carla.chiama("POST", f"/api/amici/inviti/{codice}/accetta")
    assert r.status_code == 200 and r.json()["username"] == "ada"
    assert "ada" in carla.amici() and "carla" in ada.amici()
    # Si può riaprire senza guai.
    assert carla.chiama("POST", f"/api/amici/inviti/{codice}/accetta").status_code == 200
    assert ada.chiama("POST", f"/api/amici/inviti/{codice}/accetta").status_code == 409


def test_l_invito_trasforma_una_richiesta_in_sospeso_in_amicizia(client, amici):
    ada, _, carla = amici
    carla.chiedi(ada)
    codice = ada.chiama("GET", "/api/amici/invito").json()["codice"]
    carla.chiama("POST", f"/api/amici/inviti/{codice}/accetta")
    assert "carla" in ada.amici()
    assert ada.richieste()["ricevute"] == []


def test_invito_vecchio_o_bloccato_non_funziona(client, amici):
    ada, _, carla = amici
    codice = ada.chiama("GET", "/api/amici/invito").json()["codice"]
    ada.chiama("POST", "/api/amici/invito/rigenera")
    assert carla.chiama("POST", f"/api/amici/inviti/{codice}/accetta").status_code == 404
    nuovo = ada.chiama("GET", "/api/amici/invito").json()["codice"]
    ada.chiama("POST", "/api/amici/blocchi", json={"username": "carla"})
    assert carla.chiama("POST", f"/api/amici/inviti/{nuovo}/accetta").status_code == 404
    assert carla.amici() == []


def test_chi_apre_il_link_senza_account_si_registra_e_diventa_amico(client, amici):
    ada, *_ = amici
    codice = ada.chiama("GET", "/api/amici/invito").json()["codice"]
    r = client.post(
        "/api/accesso/registrati",
        json={
            "email": "nuovo@esempio.it",
            "password": "password-lunga",
            "nome": "Nuovo",
            "invito": codice,
            "consenso": True,
        },
    )
    assert r.status_code == 201
    nuovo = r.json()
    h = intestazione(nuovo["token"])
    amici_del_nuovo = client.get("/api/amici", headers=h).json()
    assert [a["username"] for a in amici_del_nuovo] == ["ada"]
    assert "nuovo" in [a["nome"].lower() for a in ada.chiama("GET", "/api/amici").json()]


def test_registrazione_con_invito_sbagliato_funziona_lo_stesso(client, amici):
    r = client.post(
        "/api/accesso/registrati",
        json={
            "email": "x@esempio.it",
            "password": "password-lunga",
            "invito": "non-esiste",
            "consenso": True,
        },
    )
    assert r.status_code == 201
    assert client.get("/api/amici", headers=intestazione(r.json()["token"])).json() == []


# ---------- ricerca ----------


def test_ricerca_solo_per_nome_utente_esatto(client, amici):
    ada, bruno, carla = amici
    r = carla.chiama("GET", "/api/amici/cerca", params={"username": "@Ada"})
    assert r.status_code == 200
    assert r.json()["persona"]["username"] == "ada"
    assert r.json()["amicizia"]["stato"] == "nessuno"
    assert "email" not in r.text
    # Nessuna ricerca parziale né elenco.
    assert carla.chiama("GET", "/api/amici/cerca", params={"username": "ad"}).status_code == 404
    assert carla.chiama("GET", "/api/amici/cerca", params={"username": "a*"}).status_code == 404
    assert carla.chiama("GET", "/api/amici/cerca", params={"username": ""}).status_code == 404
    assert carla.chiama("GET", "/api/amici/cerca", params={"username": "carla"}).status_code == 404
    assert (
        bruno.chiama("GET", "/api/amici/cerca", params={"username": "ada"}).json()["amicizia"][
            "stato"
        ]
        == "amici"
    )
    assert client.get("/api/amici/cerca", params={"username": "ada"}).status_code == 401


def test_ricerca_non_trova_chi_ti_ha_bloccato(client, amici):
    ada, _, carla = amici
    ada.chiama("POST", "/api/amici/blocchi", json={"username": "carla"})
    assert carla.chiama("GET", "/api/amici/cerca", params={"username": "ada"}).status_code == 404


def test_ricerca_ha_un_limite_contro_chi_raccoglie_nomi(client, amici, monkeypatch):
    _, _, carla = amici
    monkeypatch.setattr(amicizie, "MAX_RICERCHE_AL_MINUTO", 3)
    for _ in range(3):
        assert carla.chiama("GET", "/api/amici/cerca", params={"username": "x1"}).status_code == 404
    r = carla.chiama("GET", "/api/amici/cerca", params={"username": "ada"})
    assert r.status_code == 429 and "Retry-After" in r.headers


def _trovati(persona, testo):
    r = persona.chiama("GET", "/api/amici/trova", params={"q": testo})
    assert r.status_code == 200, r.text
    return [x["persona"]["username"] for x in r.json()]


def test_trova_nomi_simili_prima_quelli_che_cominciano_cosi(client, amici):
    _, _, carla = amici
    for nome in ("marco_rossi", "il_marco", "marcello", "marco"):
        Persona(client, nome)
    # "marco" prima, poi i nomi che cominciano così (il più corto prima), infine chi lo contiene.
    assert _trovati(carla, "Marc") == ["marco", "marcello", "marco_rossi", "il_marco"]
    assert _trovati(carla, "@MARCO") == ["marco", "marco_rossi", "il_marco"]
    assert _trovati(carla, "xyz") == []


def test_trova_chiede_almeno_tre_lettere_e_non_elenca_tutti(client, amici):
    _, _, carla = amici
    assert _trovati(carla, "") == []
    assert _trovati(carla, "a") == []
    assert _trovati(carla, "br") == []
    assert _trovati(carla, "bru") == ["bruno"]
    # I caratteri speciali del LIKE valgono come lettere normali, non come "qualunque cosa".
    assert _trovati(carla, "%%%") == []
    assert _trovati(carla, "___") == []


def test_trova_non_include_te_stesso_ne_chi_e_bloccato_e_non_mostra_email(client, amici):
    ada, _, carla = amici
    assert "carla" not in _trovati(carla, "carla")
    r = carla.chiama("GET", "/api/amici/trova", params={"q": "ada"})
    assert r.json()[0]["amicizia"]["stato"] == "nessuno"
    assert "email" not in r.text and "esempio.it" not in r.text
    ada.chiama("POST", "/api/amici/blocchi", json={"username": "carla"})
    assert _trovati(carla, "ada") == []
    assert _trovati(ada, "carla") == []


def test_trova_da_al_massimo_otto_risultati_e_richiede_l_accesso(client, amici):
    _, _, carla = amici
    for i in range(10):
        Persona(client, f"luca{i}")
    assert len(_trovati(carla, "luca")) == amicizie.MAX_RISULTATI_RICERCA
    assert client.get("/api/amici/trova", params={"q": "luca"}).status_code == 401


def test_trova_ha_un_limite_al_minuto(client, amici, monkeypatch):
    _, _, carla = amici
    monkeypatch.setattr(amicizie, "MAX_TROVA_AL_MINUTO", 3)
    for _ in range(3):
        assert carla.chiama("GET", "/api/amici/trova", params={"q": "ada"}).status_code == 200
    r = carla.chiama("GET", "/api/amici/trova", params={"q": "ada"})
    assert r.status_code == 429 and "Retry-After" in r.headers


# ---------- lista fiera condivisa ----------


def test_la_lista_condivisa_porta_il_nome_utente_per_aggiungere_agli_amici(client, amici):
    ada, *_ = amici
    token = ada.chiama("POST", "/api/fiera/condivisione").json()["token"]
    r = client.get(f"/api/fiera/condivisa/{token}")
    assert r.status_code == 200
    assert r.json()["username"] == "ada" and "esempio.it" not in r.text
