import pytest
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session

from app.db.dati_esempio import EMAIL_UTENTE_ESEMPIO, carica_dati_esempio
from app.db.modelli import (
    Annuncio,
    Base,
    Carta,
    PosizionePortafoglio,
    PrezzoGiornaliero,
    Utente,
    Vendita,
)


@pytest.fixture
def db():
    motore = create_engine("sqlite:///:memory:")

    @event.listens_for(motore, "connect")
    def abilita_chiavi_esterne(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(motore)
    with Session(motore) as sessione:
        yield sessione


def conta(db, modello) -> int:
    return db.scalar(select(func.count()).select_from(modello))


def test_carica_carte_prezzi_annunci_e_portafoglio(db):
    assert carica_dati_esempio(db) is True
    assert conta(db, Carta) == 4
    assert conta(db, PrezzoGiornaliero) == 4 * 2 * 7
    assert conta(db, Annuncio) == 4
    assert conta(db, PosizionePortafoglio) == 2
    assert conta(db, Vendita) == 1
    utente = db.scalar(select(Utente))
    assert utente.email == EMAIL_UTENTE_ESEMPIO
    assert not utente.privacy.portafoglio_visibile


def test_stesso_codice_in_piu_stampe_come_nei_dati_veri(db):
    carica_dati_esempio(db)
    stampe = db.scalars(select(Carta).where(Carta.codice == "OP01-051")).all()
    assert {s.versione for s in stampe} == {None, "Alternate Art"}


def test_non_si_carica_due_volte(db):
    carica_dati_esempio(db)
    assert carica_dati_esempio(db) is False
    assert conta(db, Carta) == 4


def test_non_si_tocca_un_database_con_carte(db):
    from app.db.modelli import Gioco, SetCarte

    gioco = Gioco(codice="pokemon", nome="Pokémon")
    db.add(Carta(set_carte=SetCarte(gioco=gioco, codice="x", nome="X"), codice="X-1", nome="N"))
    db.commit()
    assert carica_dati_esempio(db) is False
    assert conta(db, Carta) == 1
    assert conta(db, Utente) == 0
