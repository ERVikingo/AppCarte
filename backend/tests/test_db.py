from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.modelli import Annuncio, Base, Carta, Gioco, PrezzoGiornaliero, SetCarte


@pytest.fixture
def db():
    motore = create_engine("sqlite:///:memory:")

    @event.listens_for(motore, "connect")
    def abilita_chiavi_esterne(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(motore)
    with Session(motore) as sessione:
        yield sessione


def crea_carta(db: Session, **extra) -> Carta:
    gioco = db.scalar(select(Gioco).where(Gioco.codice == "onepiece"))
    if gioco is None:
        gioco = Gioco(codice="onepiece", nome="One Piece", cardtrader_id=15)
        db.add(gioco)
    set_carte = db.scalar(select(SetCarte).where(SetCarte.codice == "op01"))
    if set_carte is None:
        set_carte = SetCarte(gioco=gioco, codice="op01", nome="OP-01: Romance Dawn")
        db.add(set_carte)
    carta = Carta(
        set_carte=set_carte,
        codice="OP01-051",
        nome='Eustass"Captain"Kid',
        rarita="Super Rare",
        cardmarket_ids=[690858, 768299],
        **extra,
    )
    db.add(carta)
    db.flush()
    return carta


def test_gerarchia_gioco_set_carta(db):
    carta = crea_carta(db, cardtrader_id=244562, versione="Fixed Reprint")
    db.commit()
    assert carta.set_carte.gioco.codice == "onepiece"
    assert carta.set_carte.carte == [carta]
    assert carta.cardmarket_ids == [690858, 768299]


def test_la_stessa_carta_di_cardtrader_non_si_inserisce_due_volte(db):
    crea_carta(db, cardtrader_id=1)
    with pytest.raises(IntegrityError):
        crea_carta(db, cardtrader_id=1)


def test_set_con_lo_stesso_codice_nello_stesso_gioco(db):
    carta = crea_carta(db)
    db.add(SetCarte(gioco=carta.set_carte.gioco, codice="op01", nome="Doppione"))
    with pytest.raises(IntegrityError):
        db.flush()


def test_prezzi_giornalieri_per_il_grafico(db):
    carta = crea_carta(db)
    for giorno, mediana in [(1, "1.10"), (2, "1.20"), (3, "1.05")]:
        db.add(
            PrezzoGiornaliero(
                carta=carta,
                data=date(2026, 10, giorno),
                lingua="en",
                condizione_originale="Near Mint",
                fonte="cardtrader",
                n_offerte=81,
                prezzo_min=Decimal("0.11"),
                prezzo_mediana=Decimal(mediana),
                prezzo_max=Decimal("9.99"),
            )
        )
    db.commit()
    serie = db.scalars(
        select(PrezzoGiornaliero.prezzo_mediana)
        .where(PrezzoGiornaliero.carta_id == carta.id)
        .order_by(PrezzoGiornaliero.data)
    ).all()
    assert serie == [Decimal("1.10"), Decimal("1.20"), Decimal("1.05")]


def prezzo(carta, **extra):
    campi = {
        "carta": carta,
        "data": date(2026, 10, 1),
        "lingua": "en",
        "condizione_originale": "Near Mint",
        "fonte": "cardtrader",
        "n_offerte": 5,
        "prezzo_min": Decimal("1"),
        "prezzo_mediana": Decimal("2"),
        "prezzo_max": Decimal("3"),
    }
    campi.update(extra)
    return PrezzoGiornaliero(**campi)


def test_un_solo_prezzo_al_giorno_per_carta_lingua_condizione_fonte(db):
    carta = crea_carta(db)
    db.add(prezzo(carta))
    db.flush()
    db.add(prezzo(carta))
    with pytest.raises(IntegrityError):
        db.flush()


def test_lo_stesso_giorno_lingue_e_condizioni_diverse_convivono(db):
    carta = crea_carta(db)
    db.add_all(
        [
            prezzo(carta),
            prezzo(carta, lingua="jp"),
            prezzo(carta, condizione_originale="Slightly Played"),
        ]
    )
    db.flush()


def test_prezzi_negativi_rifiutati(db):
    carta = crea_carta(db)
    db.add(prezzo(carta, prezzo_min=Decimal("-1")))
    with pytest.raises(IntegrityError):
        db.flush()


def annuncio(**extra):
    campi = {
        "piattaforma": "ebay_it",
        "id_esterno": "123",
        "stato": "venduto",
        "titolo": "One Piece OP01-051 NM",
        "url": "https://www.ebay.it/itm/123",
        "prezzo": Decimal("4.50"),
    }
    campi.update(extra)
    return Annuncio(**campi)


def test_annuncio_senza_carta_abbinata_e_ammesso(db):
    db.add(annuncio())
    db.commit()
    assert db.scalar(select(Annuncio)).carta_id is None


def test_annuncio_con_stato_non_valido_rifiutato(db):
    db.add(annuncio(stato="boh"))
    with pytest.raises(IntegrityError):
        db.flush()


def test_annuncio_non_si_ripete_sulla_stessa_piattaforma(db):
    db.add(annuncio())
    db.flush()
    db.add(annuncio())
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()
    db.add_all([annuncio(), annuncio(piattaforma="vinted_it")])
    db.flush()  # stesso id su un'altra piattaforma va bene
