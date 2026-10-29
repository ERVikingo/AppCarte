"""Amicizie, blocchi e profilo pubblico (/api/amici, /api/profili, nome utente)."""

# Le fixture (db, client, chiave) sono quelle dei test di accesso: ruff le vede come ridefinite.
# ruff: noqa: F811

import pytest
from sqlalchemy import select

from app.api import amicizie
from app.db.modelli import Amicizia, Blocco, Utente
from app.nome_utente import NomeUtenteNonValido, controlla
from tests.test_accesso import chiave, client, db, intestazione, registra  # noqa: F401


class Persona:
    def __init__(self, client, nome: str):
        r = registra(client, email=f"{nome}@esempio.it", nome=nome.capitalize())
        self.client = client
        self.id = r.json()["utente"]["id"]
        self.nome = nome
        self.h = intestazione(r.json()["token"])
        assert self.chiama("PUT", "/api/accesso/io/nome-utente", json={"username": nome}).is_success

    def chiama(self, metodo, percorso, **kw):
        r = self.client.request(metodo, percorso, headers=self.h, **kw)
        return r

    def chiedi(self, altro):
        return self.chiama("POST", "/api/amici/richieste", json={"username": altro.nome})

    def richieste(self):
        return self.chiama("GET", "/api/amici/richieste").json()

    def amici(self):
        return [a["username"] for a in self.chiama("GET", "/api/amici").json()]


@pytest.fixture
def ada(client):
    return Persona(client, "ada")


@pytest.fixture
def bruno(client):
    return Persona(client, "bruno")


@pytest.fixture
def carla(client):
    return Persona(client, "carla")


# ---------- nome utente ----------


@pytest.mark.parametrize("nome", ["abc", "Re_dei_Pirati", "@rufy99", "a" * 20])
def test_nomi_validi(nome):
    assert controlla(nome) == nome.lower().removeprefix("@")


@pytest.mark.parametrize(
    "nome",
    ["ab", "a" * 21, "con spazio", "àccento", "admin", "Supporto", "carte", "n1gg3r", "f_u_c_k"],
)
def test_nomi_non_validi(nome):
    with pytest.raises(NomeUtenteNonValido):
        controlla(nome)


def test_imposta_nome_utente_e_profilo(client):
    r = registra(client)
    h = intestazione(r.json()["token"])
    assert r.json()["utente"]["username"] is None
    r = client.put("/api/accesso/io/nome-utente", json={"username": "@RedeiPirati"}, headers=h)
    assert r.status_code == 200
    assert r.json()["username"] == "redeipirati"
    assert client.get("/api/accesso/io", headers=h).json()["username"] == "redeipirati"
    # Può cambiarlo, e rimettere il proprio non è "già preso".
    assert client.put(
        "/api/accesso/io/nome-utente", json={"username": "redeipirati"}, headers=h
    ).is_success
    assert client.put(
        "/api/accesso/io/nome-utente", json={"username": "altro_nome"}, headers=h
    ).is_success


def test_nome_utente_unico_senza_badare_alle_maiuscole(client, ada):
    altro = registra(client, email="x@esempio.it", nome="X")
    h = intestazione(altro.json()["token"])
    r = client.put("/api/accesso/io/nome-utente", json={"username": "ADA"}, headers=h)
    assert r.status_code == 409
    r = client.put("/api/accesso/io/nome-utente", json={"username": "admin"}, headers=h)
    assert r.status_code == 422


def test_disponibilita_mentre_si_scrive(client, ada):
    def chiedi(nome):
        r = client.get("/api/accesso/nome-utente/disponibile", params={"nome": nome}, headers=ada.h)
        assert r.status_code == 200
        return r.json()

    assert chiedi("libero_1") == {"username": "libero_1", "disponibile": True, "motivo": None}
    assert chiedi("Ada")["disponibile"] is True  # è il mio
    pronto = chiedi("admin")
    assert pronto["disponibile"] is False and "riservato" in pronto["motivo"]
    altro = registra(client, email="y@esempio.it", nome="Y")
    h = intestazione(altro.json()["token"])
    r = client.get("/api/accesso/nome-utente/disponibile", params={"nome": "ada"}, headers=h)
    assert r.json()["disponibile"] is False
    assert (
        client.get("/api/accesso/nome-utente/disponibile", params={"nome": "ada"}).status_code
        == 401
    )


# ---------- amicizie ----------


def test_due_account_diventano_amici_e_si_tolgono(ada, bruno):
    r = ada.chiedi(bruno)
    assert r.status_code == 201 and r.json()["stato"] == "richiesta_inviata"

    # Ognuno vede solo la propria parte della richiesta.
    assert [x["persona"]["username"] for x in ada.richieste()["inviate"]] == ["bruno"]
    assert ada.richieste()["ricevute"] == []
    ricevute = bruno.richieste()["ricevute"]
    assert [x["persona"]["username"] for x in ricevute] == ["ada"] and bruno.richieste()[
        "inviate"
    ] == []
    # E le persone non portano mai l'email.
    assert "email" not in ricevute[0]["persona"]

    # Chi ha chiesto non può accettare da solo.
    rid = ricevute[0]["id"]
    assert ada.chiama("POST", f"/api/amici/richieste/{rid}/accetta").status_code == 404
    assert ada.amici() == []

    assert bruno.chiama("POST", f"/api/amici/richieste/{rid}/accetta").json()["username"] == "ada"
    assert ada.amici() == ["bruno"] and bruno.amici() == ["ada"]
    assert ada.richieste() == {"ricevute": [], "inviate": []}

    assert ada.chiama("DELETE", f"/api/amici/{bruno.id}").status_code == 204
    assert ada.amici() == [] and bruno.amici() == []
    assert bruno.chiama("DELETE", f"/api/amici/{ada.id}").status_code == 404


def test_un_terzo_non_vede_ne_tocca_le_richieste(ada, bruno, carla):
    ada.chiedi(bruno)
    rid = bruno.richieste()["ricevute"][0]["id"]
    assert carla.richieste() == {"ricevute": [], "inviate": []}
    assert carla.chiama("POST", f"/api/amici/richieste/{rid}/accetta").status_code == 404
    assert carla.chiama("POST", f"/api/amici/richieste/{rid}/rifiuta").status_code == 404
    assert carla.chiama("DELETE", f"/api/amici/richieste/{rid}").status_code == 404
    assert ada.chiama("DELETE", f"/api/amici/{bruno.id}").status_code == 404  # non ancora amici


def test_annullare_la_richiesta(ada, bruno):
    ada.chiedi(bruno)
    rid = ada.richieste()["inviate"][0]["id"]
    # Il destinatario non può "annullare": può solo rifiutare.
    assert bruno.chiama("DELETE", f"/api/amici/richieste/{rid}").status_code == 404
    assert ada.chiama("DELETE", f"/api/amici/richieste/{rid}").status_code == 204
    assert bruno.richieste()["ricevute"] == []
    assert ada.chiedi(bruno).status_code == 201  # e si può rifare


def test_rifiutata_chi_ha_chiesto_non_puo_insistere(ada, bruno):
    ada.chiedi(bruno)
    rid = bruno.richieste()["ricevute"][0]["id"]
    assert bruno.chiama("POST", f"/api/amici/richieste/{rid}/rifiuta").status_code == 204
    assert bruno.richieste()["ricevute"] == [] and ada.richieste()["inviate"] == []
    assert ada.chiedi(bruno).status_code == 409
    # Bruno invece può ripensarci: la sua richiesta sostituisce quella rifiutata.
    assert bruno.chiedi(ada).status_code == 201
    assert [x["persona"]["username"] for x in ada.richieste()["ricevute"]] == ["bruno"]


def test_richieste_incrociate_diventano_amicizia(ada, bruno, db):
    ada.chiedi(bruno)
    r = bruno.chiedi(ada)
    assert r.status_code == 201 and r.json()["stato"] == "amici"
    assert ada.amici() == ["bruno"] and bruno.amici() == ["ada"]
    assert len(db.scalars(select(Amicizia)).all()) == 1


def test_richieste_doppie_o_a_se_stessi(ada, bruno):
    assert ada.chiedi(ada).status_code == 404
    assert (
        ada.chiama("POST", "/api/amici/richieste", json={"username": "nessuno"}).status_code == 404
    )
    assert ada.chiedi(bruno).status_code == 201
    assert ada.chiedi(bruno).status_code == 409
    rid = bruno.richieste()["ricevute"][0]["id"]
    bruno.chiama("POST", f"/api/amici/richieste/{rid}/accetta")
    assert ada.chiedi(bruno).status_code == 409 and bruno.chiedi(ada).status_code == 409
    # Una richiesta già gestita non si accetta due volte.
    assert bruno.chiama("POST", f"/api/amici/richieste/{rid}/accetta").status_code == 404


# ---------- blocchi ----------


def test_il_blocco_vale_subito(client, ada, bruno):
    ada.chiedi(bruno)
    rid = bruno.richieste()["ricevute"][0]["id"]
    bruno.chiama("POST", f"/api/amici/richieste/{rid}/accetta")
    assert client.get("/api/profili/ada", headers=bruno.h).status_code == 200

    r = ada.chiama("POST", "/api/amici/blocchi", json={"username": "bruno"})
    assert r.status_code == 201 and r.json()["username"] == "bruno"

    # L'amicizia si scioglie e per Bruno Ada è come se non esistesse.
    assert ada.amici() == [] and bruno.amici() == []
    assert client.get("/api/profili/ada", headers=bruno.h).status_code == 404
    assert bruno.chiedi(ada).status_code == 404
    # Chi blocca non vede più nemmeno lui il profilo di chi ha bloccato, né può chiedergli amicizia.
    assert client.get("/api/profili/bruno", headers=ada.h).status_code == 404
    assert ada.chiedi(bruno).status_code == 404
    # Gli altri vedono ancora tutto.
    assert [b["username"] for b in ada.chiama("GET", "/api/amici/blocchi").json()] == ["bruno"]
    assert bruno.chiama("GET", "/api/amici/blocchi").json() == []


def test_il_blocco_cancella_le_richieste_in_sospeso(ada, bruno, db):
    bruno.chiedi(ada)
    ada.chiama("POST", "/api/amici/blocchi", json={"username": "bruno"})
    assert ada.richieste() == {"ricevute": [], "inviate": []}
    assert bruno.richieste() == {"ricevute": [], "inviate": []}
    assert db.scalars(select(Amicizia)).all() == []


def test_sbloccare_ripristina_la_visibilita_ma_non_l_amicizia(client, ada, bruno):
    ada.chiama("POST", "/api/amici/blocchi", json={"username": "bruno"})
    # Bloccare due volte non è un errore.
    assert ada.chiama("POST", "/api/amici/blocchi", json={"username": "bruno"}).status_code == 201
    assert ada.chiama("DELETE", f"/api/amici/blocchi/{bruno.id}").status_code == 204
    assert ada.chiama("DELETE", f"/api/amici/blocchi/{bruno.id}").status_code == 404
    assert client.get("/api/profili/ada", headers=bruno.h).status_code == 200
    assert ada.amici() == []
    assert bruno.chiedi(ada).status_code == 201


def test_non_ci_si_blocca_da_soli(ada):
    assert ada.chiama("POST", "/api/amici/blocchi", json={"username": "ada"}).status_code == 404


# ---------- limiti anti-spam ----------


def test_limite_di_richieste_in_attesa(client, ada, monkeypatch):
    monkeypatch.setattr(amicizie, "MAX_RICHIESTE_IN_ATTESA", 2)
    for i in range(3):
        Persona(client, f"amico{i}")
    assert ada.chiama("POST", "/api/amici/richieste", json={"username": "amico0"}).is_success
    assert ada.chiama("POST", "/api/amici/richieste", json={"username": "amico1"}).is_success
    r = ada.chiama("POST", "/api/amici/richieste", json={"username": "amico2"})
    assert r.status_code == 429 and "in attesa" in r.json()["detail"]
    # Annullandone una si può farne un'altra.
    rid = ada.richieste()["inviate"][0]["id"]
    ada.chiama("DELETE", f"/api/amici/richieste/{rid}")
    assert ada.chiama("POST", "/api/amici/richieste", json={"username": "amico2"}).is_success


def test_limite_di_richieste_al_giorno(client, ada, monkeypatch):
    monkeypatch.setattr(amicizie, "MAX_RICHIESTE_AL_GIORNO", 2)
    for i in range(3):
        Persona(client, f"amico{i}")
    for i in range(2):
        assert ada.chiama("POST", "/api/amici/richieste", json={"username": f"amico{i}"}).is_success
        rid = ada.richieste()["inviate"][0]["id"]
        ada.chiama("DELETE", f"/api/amici/richieste/{rid}")  # annullare non libera il limite
    r = ada.chiama("POST", "/api/amici/richieste", json={"username": "amico2"})
    assert r.status_code == 429 and "Retry-After" in r.headers


# ---------- cancellazione account ----------


def test_cancellando_l_account_spariscono_amicizie_richieste_e_blocchi(ada, bruno, carla, db):
    ada.chiedi(bruno)
    rid = bruno.richieste()["ricevute"][0]["id"]
    bruno.chiama("POST", f"/api/amici/richieste/{rid}/accetta")  # ada-bruno amici
    carla.chiedi(ada)  # carla -> ada in attesa
    ada.chiedi(carla)  # incrocio: diventano amici
    bruno.chiama("POST", "/api/amici/blocchi", json={"username": "carla"})
    ada.chiama("POST", "/api/amici/blocchi", json={"username": "carla"})

    db.delete(db.get(Utente, ada.id))
    db.commit()

    assert (
        db.scalars(
            select(Amicizia).where(
                (Amicizia.richiedente_id == ada.id) | (Amicizia.destinatario_id == ada.id)
            )
        ).all()
        == []
    )
    assert (
        db.scalars(
            select(Blocco).where((Blocco.bloccante_id == ada.id) | (Blocco.bloccato_id == ada.id))
        ).all()
        == []
    )
    # Gli altri restano, con le loro cose (il blocco di bruno su carla non c'entrava).
    assert bruno.amici() == []
    assert [b["username"] for b in bruno.chiama("GET", "/api/amici/blocchi").json()] == ["carla"]


# ---------- profilo pubblico ----------


def test_profilo_pubblico_mostra_solo_cio_che_e_scelto(client, ada):
    r = client.get("/api/profili/Ada")  # anche da ospite, senza badare alle maiuscole
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["username"] == "ada" and corpo["nome"] == "Ada"
    assert corpo["valore_totale"] is None and corpo["n_carte"] is None  # privacy: tutto chiuso
    assert corpo["amicizia"] == {"stato": "nessuno", "richiesta_id": None}
    assert "email" not in corpo and "esempio.it" not in r.text

    ada.chiama(
        "PUT",
        "/api/accesso/io/privacy",
        json={"valore_totale_visibile": True, "portafoglio_visibile": True},
    )
    corpo = client.get("/api/profili/ada").json()
    assert corpo["valore_totale"] == "0.00" or float(corpo["valore_totale"]) == 0
    assert corpo["n_carte"] == 0


def test_profilo_pubblico_rapporto_con_chi_guarda(client, ada, bruno):
    mio = client.get("/api/profili/ada", headers=ada.h).json()
    assert mio["e_il_mio"] is True
    assert client.get("/api/profili/ada", headers=bruno.h).json()["amicizia"]["stato"] == "nessuno"
    ada.chiedi(bruno)
    assert client.get("/api/profili/bruno", headers=ada.h).json()["amicizia"]["stato"] == (
        "richiesta_inviata"
    )
    assert client.get("/api/profili/ada", headers=bruno.h).json()["amicizia"]["stato"] == (
        "richiesta_ricevuta"
    )
    # Un token sbagliato non rompe la pagina: si guarda da ospite.
    assert client.get("/api/profili/ada", headers={"Authorization": "Bearer x"}).status_code == 200


def test_profilo_pubblico_inesistente_o_senza_nome(client):
    assert client.get("/api/profili/nessuno").status_code == 404
    registra(client)  # senza nome utente: nessuna pagina
    assert client.get("/api/profili/mattia").status_code == 404
