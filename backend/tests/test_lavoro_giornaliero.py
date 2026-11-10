from contextlib import nullcontext
from datetime import date
from decimal import Decimal

import fakeredis
import pytest
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session

from app.cache import CacheRedis
from app.cardtrader.client import ErroreCardTrader
from app.db.modelli import (
    Base,
    Carta,
    DesiderioWishlist,
    Gioco,
    PrezzoFoil,
    PrezzoGiornaliero,
    SetCarte,
    Utente,
)
from app.lavori.import_giornaliero import (
    esegui_import_giornaliero,
    giochi_da_ambiente,
    riduci_storico,
    storico_ridotto_da_ambiente,
)
from scripts.scheduler import crea_scheduler, leggi_orario
from tests.test_importazione import BLUEPRINT, OFFERTE, ClientFinto

OGGI = date(2026, 10, 25)


@pytest.fixture
def db():
    motore = create_engine("sqlite:///:memory:")

    @event.listens_for(motore, "connect")
    def abilita_chiavi_esterne(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(motore)
    with Session(motore) as sessione:
        yield sessione


@pytest.fixture
def cache():
    return CacheRedis(fakeredis.FakeRedis())


def esegui(client, db, cache=None, giochi=("one piece",)):
    return esegui_import_giornaliero(
        list(giochi),
        crea_client=lambda: nullcontext(client),
        crea_sessione=lambda: nullcontext(db),
        cache=cache,
        oggi=OGGI,
        pausa_prima_di_riprovare=0,
        attendi=lambda _: None,
    )


def conta(db, modello):
    return db.scalar(select(func.count()).select_from(modello))


def test_importa_e_riassume(db, cache):
    esito = esegui(ClientFinto(BLUEPRINT, OFFERTE), db, cache)
    assert esito.ok
    assert esito.set_importati == 1
    assert esito.carte_nuove == 3
    assert esito.prezzi == conta(db, PrezzoGiornaliero) > 0
    assert conta(db, Carta) == 3


def test_funziona_anche_senza_redis(db):
    assert esegui(ClientFinto(BLUEPRINT, OFFERTE), db, cache=None).ok


def test_il_blocco_viene_rilasciato_e_il_lavoro_si_puo_rilanciare(db, cache):
    client = ClientFinto(BLUEPRINT, OFFERTE)
    assert esegui(client, db, cache).eseguito
    secondo = esegui(client, db, cache)
    assert secondo.eseguito
    assert secondo.carte_nuove == 0  # tutto già presente, nessun doppione
    assert conta(db, Carta) == 3


def test_se_un_altro_lavoro_e_in_corso_questo_salta(db, cache):
    with cache.blocco("import_giornaliero", 60):
        esito = esegui(ClientFinto(BLUEPRINT, OFFERTE), db, cache)
    assert esito.eseguito is False
    assert not esito.ok
    assert conta(db, Carta) == 0


def test_il_blocco_viene_rilasciato_anche_se_il_lavoro_va_in_errore(db, cache):
    class ClientRotto(ClientFinto):
        def giochi(self):
            raise RuntimeError("database giù")

    with pytest.raises(RuntimeError):
        esegui(ClientRotto(BLUEPRINT, OFFERTE), db, cache)
    assert esegui(ClientFinto(BLUEPRINT, OFFERTE), db, cache).eseguito


def test_un_set_in_errore_viene_ritentato_e_recuperato(db, cache):
    class FallisceUnaVolta(ClientFinto):
        tentativi = 0

        def blueprint(self, expansion_id):
            FallisceUnaVolta.tentativi += 1
            if FallisceUnaVolta.tentativi == 1:
                raise ErroreCardTrader("errore temporaneo")
            return super().blueprint(expansion_id)

    esito = esegui(FallisceUnaVolta(BLUEPRINT, OFFERTE), db, cache)
    assert esito.ok
    assert esito.errori == {}
    assert esito.set_importati == 1
    assert conta(db, Carta) == 3


def test_un_set_sempre_in_errore_viene_segnalato(db, cache):
    class Sempre(ClientFinto):
        def blueprint(self, expansion_id):
            raise ErroreCardTrader("set rotto")

    esito = esegui(Sempre(BLUEPRINT, OFFERTE), db, cache)
    assert not esito.ok
    assert list(esito.errori) == ["one piece/op01"]
    assert "set rotto" in esito.errori["one piece/op01"]


def test_il_secondo_set_viene_importato_anche_se_il_primo_e_rotto(db, cache):
    class PrimoRotto(ClientFinto):
        def blueprint(self, expansion_id):
            if expansion_id == 1:
                raise ErroreCardTrader("rotto")
            return super().blueprint(expansion_id)

    espansioni = [
        {"id": 1, "game_id": 15, "code": "aaa", "name": "Rotto"},
        {"id": 2, "game_id": 15, "code": "op01", "name": "OP-01"},
    ]
    esito = esegui(PrimoRotto(BLUEPRINT, OFFERTE, espansioni), db, cache)
    assert esito.set_importati == 1
    assert list(esito.errori) == ["one piece/aaa"]


def test_giochi_da_ambiente(monkeypatch):
    monkeypatch.delenv("IMPORT_GIOCHI", raising=False)
    assert giochi_da_ambiente() == ["one piece"]
    monkeypatch.setenv("IMPORT_GIOCHI", " one piece , pokemon ,, ")
    assert giochi_da_ambiente() == ["one piece", "pokemon"]


# ---- Scheduler ----


@pytest.mark.parametrize(
    ("testo", "atteso"), [("03:30", (3, 30)), ("0:5", (0, 5)), (" 23:59 ", (23, 59))]
)
def test_leggi_orario(testo, atteso):
    assert leggi_orario(testo) == atteso


@pytest.mark.parametrize("testo", ["", "3", "25:00", "10:61", "aa:bb", "10-30"])
def test_leggi_orario_non_valido(testo):
    with pytest.raises(ValueError, match="IMPORT_ORARIO"):
        leggi_orario(testo)


def test_lo_scheduler_pianifica_una_volta_al_giorno_all_ora_stabilita(monkeypatch):
    monkeypatch.setenv("IMPORT_ORARIO", "04:15")
    monkeypatch.setenv("IMPORT_FUSO", "Europe/Rome")
    job = crea_scheduler().get_job("import_giornaliero")
    assert job is not None
    descrizione = str(job.trigger)
    assert "hour='4'" in descrizione and "minute='15'" in descrizione
    assert str(job.trigger.timezone) == "Europe/Rome"
    assert job.max_instances == 1


def test_senza_interruttore_lo_scheduler_non_pianifica_vinted(monkeypatch):
    monkeypatch.delenv("VINTED_ABILITATO", raising=False)
    ids = {j.id for j in crea_scheduler().get_jobs()}
    assert ids == {"import_giornaliero"}


def test_con_l_interruttore_pianifica_le_passate_vinted(monkeypatch):
    monkeypatch.setenv("VINTED_ABILITATO", "true")
    monkeypatch.setenv("VINTED_ORARI", "09:30, 15:30")
    ids = {j.id for j in crea_scheduler().get_jobs()}
    assert ids == {"import_giornaliero", "vinted_0930", "vinted_1530"}


def _prezzo(carta, giorno, condizione="NM", lingua="en"):
    return PrezzoGiornaliero(
        carta=carta,
        data=giorno,
        lingua=lingua,
        condizione=condizione,
        condizione_originale=condizione,
        fonte="cardtrader",
        n_offerte=3,
        prezzo_min=Decimal("1"),
        prezzo_mediana=Decimal("2"),
        prezzo_max=Decimal("3"),
    )


def test_storico_ridotto_tiene_ultimo_giorno_e_near_mint_delle_carte_usate(db):
    pokemon = Gioco(codice="pokemon", nome="Pokémon", cardtrader_id=5)
    onepiece = Gioco(codice="onepiece", nome="One Piece", cardtrader_id=15)
    base = SetCarte(gioco=pokemon, codice="base", nome="Base Set")
    op01 = SetCarte(gioco=onepiece, codice="op01", nome="Romance Dawn")
    pikachu = Carta(set_carte=base, codice="58", nome="Pikachu")
    charizard = Carta(set_carte=base, codice="4", nome="Charizard")
    errore = Carta(set_carte=base, codice="1", nome="Set in errore oggi")
    luffy = Carta(set_carte=op01, codice="OP01-024", nome="Luffy")
    utente = Utente(email="a@example.com", password_hash="x")
    ieri, oggi = date(2026, 11, 1), date(2026, 11, 2)
    db.add_all([pokemon, onepiece, base, op01, pikachu, charizard, errore, luffy, utente])
    db.flush()
    db.add(DesiderioWishlist(utente_id=utente.id, carta_id=charizard.id))
    for carta in (pikachu, charizard, luffy):
        db.add_all([_prezzo(carta, ieri), _prezzo(carta, ieri, "EX"), _prezzo(carta, oggi)])
    db.add(_prezzo(errore, ieri))
    db.commit()

    db.add(
        PrezzoFoil(
            carta=pikachu,
            data=ieri,
            lingua="en",
            condizione="NM",
            condizione_originale="Near Mint",
            fonte="cardtrader",
            n_offerte=1,
            prezzo_min=1,
            prezzo_mediana=1,
            prezzo_max=1,
            prezzo_mercato=1,
        )
    )
    db.add(
        PrezzoFoil(
            carta=pikachu,
            data=oggi,
            lingua="en",
            condizione="NM",
            condizione_originale="Near Mint",
            fonte="cardtrader",
            n_offerte=1,
            prezzo_min=1,
            prezzo_mediana=1,
            prezzo_max=1,
            prezzo_mercato=1,
        )
    )
    db.commit()

    assert riduci_storico(db, "pokemon") == 4
    assert [p.data for p in db.scalars(select(PrezzoFoil))] == [oggi]

    rimasti = {(p.carta.nome, p.data, p.condizione) for p in db.scalars(select(PrezzoGiornaliero))}
    assert rimasti == {
        ("Pikachu", oggi, "NM"),
        ("Charizard", ieri, "NM"),
        ("Charizard", oggi, "NM"),
        ("Set in errore oggi", ieri, "NM"),
        ("Luffy", ieri, "NM"),
        ("Luffy", ieri, "EX"),
        ("Luffy", oggi, "NM"),
    }


def test_il_lavoro_riduce_lo_storico_solo_dei_giochi_indicati(db):
    esegui_import_giornaliero(
        ["one piece"],
        crea_client=lambda: nullcontext(ClientFinto(BLUEPRINT, OFFERTE)),
        crea_sessione=lambda: nullcontext(db),
        oggi=date(2026, 10, 24),
        pausa_prima_di_riprovare=0,
        attendi=lambda _: None,
    )
    prima = conta(db, PrezzoGiornaliero)
    esito = esegui_import_giornaliero(
        ["one piece"],
        crea_client=lambda: nullcontext(ClientFinto(BLUEPRINT, OFFERTE)),
        crea_sessione=lambda: nullcontext(db),
        oggi=OGGI,
        storico_ridotto=("onepiece",),
        pausa_prima_di_riprovare=0,
        attendi=lambda _: None,
    )
    assert esito.prezzi_tolti == prima
    assert conta(db, PrezzoGiornaliero) == prima
    assert {p.data for p in db.scalars(select(PrezzoGiornaliero))} == {OGGI}


def test_storico_ridotto_da_ambiente(monkeypatch):
    monkeypatch.delenv("STORICO_RIDOTTO", raising=False)
    assert storico_ridotto_da_ambiente() == ("pokemon",)
    monkeypatch.setenv("STORICO_RIDOTTO", "")
    assert storico_ridotto_da_ambiente() == ()
    monkeypatch.setenv("STORICO_RIDOTTO", " Pokemon , onepiece ")
    assert storico_ridotto_da_ambiente() == ("pokemon", "onepiece")
