from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.modelli import (
    Base,
    Carta,
    Gioco,
    ImpostazioniPrivacy,
    PosizionePortafoglio,
    SetCarte,
    Ubicazione,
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


@pytest.fixture
def carta(db):
    gioco = Gioco(codice="onepiece", nome="One Piece")
    set_carte = SetCarte(gioco=gioco, codice="op01", nome="OP-01: Romance Dawn")
    carta = Carta(set_carte=set_carte, codice="OP01-051", nome="Eustass Kid")
    db.add(carta)
    db.flush()
    return carta


def nuovo_utente(db, email="mario@example.com") -> Utente:
    utente = Utente(email=email, privacy=ImpostazioniPrivacy())
    db.add(utente)
    db.flush()
    return utente


def acquisto(utente, carta, **extra) -> PosizionePortafoglio:
    campi = {
        "utente": utente,
        "carta": carta,
        "quantita": 3,
        "lingua": "it",
        "condizione": "NM",
        "costo_unitario": Decimal("1.50"),
        "spese": Decimal("2.00"),
        "data_acquisto": date(2026, 10, 1),
    }
    campi.update(extra)
    return PosizionePortafoglio(**campi)


def test_utente_ha_portafoglio_con_acquisti_e_vendite(db, carta):
    utente = nuovo_utente(db)
    posizione = acquisto(utente, carta)
    posizione.vendite.append(
        Vendita(
            quantita=1,
            prezzo_unitario=Decimal("4.00"),
            spese=Decimal("0.50"),
            data_vendita=date(2026, 10, 20),
            piattaforma="vinted_it",
        )
    )
    db.add(posizione)
    db.commit()
    letto = db.scalar(select(Utente))
    assert letto.posizioni[0].carta.codice == "OP01-051"
    assert letto.posizioni[0].vendite[0].prezzo_unitario == Decimal("4.00")


def test_i_dati_sono_privati_di_default(db):
    utente = nuovo_utente(db)
    db.commit()
    privacy = db.get(ImpostazioniPrivacy, utente.id)
    assert privacy.valore_totale == privacy.acquisti == privacy.portafoglio == "io"
    assert privacy.wishlist == privacy.doppioni == privacy.attivita == "io"


def test_email_unica(db):
    nuovo_utente(db)
    db.add(Utente(email="mario@example.com"))
    with pytest.raises(IntegrityError):
        db.flush()


@pytest.mark.parametrize(
    "extra",
    [{"quantita": 0}, {"costo_unitario": Decimal("-1")}, {"spese": Decimal("-0.01")}],
)
def test_acquisti_non_validi_rifiutati(db, carta, extra):
    db.add(acquisto(nuovo_utente(db), carta, **extra))
    with pytest.raises(IntegrityError):
        db.flush()


@pytest.mark.parametrize(
    "extra",
    [{"quantita": 0}, {"prezzo_unitario": Decimal("-1")}, {"spese": Decimal("-1")}],
)
def test_vendite_non_valide_rifiutate(db, carta, extra):
    posizione = acquisto(nuovo_utente(db), carta)
    db.add(posizione)
    db.flush()
    campi = {
        "posizione": posizione,
        "quantita": 1,
        "prezzo_unitario": Decimal("2"),
        "data_vendita": date(2026, 10, 2),
    }
    campi.update(extra)
    db.add(Vendita(**campi))
    with pytest.raises(IntegrityError):
        db.flush()


def test_ubicazione_con_tipo_non_valido_rifiutata(db):
    utente = nuovo_utente(db)
    db.add(Ubicazione(utente=utente, nome="Garage", tipo="boh"))
    with pytest.raises(IntegrityError):
        db.flush()


def test_nome_ubicazione_unico_per_utente_ma_non_tra_utenti(db):
    primo, secondo = nuovo_utente(db), nuovo_utente(db, "anna@example.com")
    db.add_all(
        [
            Ubicazione(utente=primo, nome="Raccoglitore 1", tipo="raccoglitore"),
            Ubicazione(utente=secondo, nome="Raccoglitore 1", tipo="raccoglitore"),
        ]
    )
    db.flush()
    db.add(Ubicazione(utente=primo, nome="Raccoglitore 1", tipo="scatola"))
    with pytest.raises(IntegrityError):
        db.flush()


def test_eliminando_l_ubicazione_le_carte_restano(db, carta):
    utente = nuovo_utente(db)
    cassaforte = Ubicazione(utente=utente, nome="Cassaforte", tipo="cassaforte")
    posizione = acquisto(utente, carta, ubicazione=cassaforte)
    db.add(posizione)
    db.commit()
    db.delete(cassaforte)
    db.commit()
    db.refresh(posizione)
    assert posizione.ubicazione_id is None


def test_eliminando_l_utente_sparisce_tutto_il_suo_portafoglio(db, carta):
    utente = nuovo_utente(db)
    posizione = acquisto(utente, carta)
    posizione.vendite.append(
        Vendita(quantita=1, prezzo_unitario=Decimal("2"), data_vendita=date(2026, 10, 2))
    )
    db.add(posizione)
    db.commit()
    db.delete(utente)
    db.commit()
    assert db.scalars(select(PosizionePortafoglio)).all() == []
    assert db.scalars(select(Vendita)).all() == []
    assert db.scalars(select(ImpostazioniPrivacy)).all() == []
    assert db.scalar(select(Carta)) is not None  # il catalogo non si tocca
