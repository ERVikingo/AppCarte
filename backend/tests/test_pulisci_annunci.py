from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db.modelli import Annuncio, Base, RicercaEbay, RicercaVinted
from scripts.pulisci_annunci import esegui, piano

ORA = datetime(2026, 10, 30, 9, 0, tzinfo=UTC)


@pytest.fixture
def db():
    motore = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(motore)
    with Session(motore) as sessione:
        yield sessione


def annuncio(id_esterno, *, piattaforma="vinted_it", codice="OP01-001", visto=ORA, **campi):
    base = {
        "piattaforma": piattaforma,
        "id_esterno": id_esterno,
        "stato": "in_vendita",
        "titolo": "titolo",
        "url": "https://x.example",
        "prezzo": Decimal("1.00"),
        "codice_estratto": codice,
        "abbinamento": "presunta",
        "ultima_vista": visto,
    }
    base.update(campi)
    return Annuncio(**base)


def test_il_conteggio_non_cancella_niente(db):
    db.add_all([annuncio("1"), annuncio("2", abbinamento=None)])
    db.commit()
    assert piano(db) == {
        "da_scartare": 1,
        "spariti_vinted": 0,
        "spariti_ebay": 0,
        "totali_ora": 2,
    }
    assert len(db.scalars(select(Annuncio)).all()) == 2


def test_cancella_scartati_e_senza_stampa_ma_tiene_abbinati_e_incerti(db):
    db.add_all(
        [
            annuncio("abbinato"),
            annuncio("incerto", abbinamento="ambiguo"),
            annuncio("lotto", abbinamento=None, scartato_motivo="lotto"),
            annuncio("senza_codice", abbinamento=None, codice=None),
        ]
    )
    db.commit()
    fatto = esegui(db)
    assert fatto["da_scartare"] == 2 and fatto["totali_ora"] == 2
    assert {a.id_esterno for a in db.scalars(select(Annuncio))} == {"abbinato", "incerto"}


def test_cancella_gli_spariti_solo_se_la_ricerca_era_completa(db):
    prima = ORA - timedelta(days=2)
    db.add_all(
        [
            annuncio("sparito", codice="OP01-001", visto=prima),
            annuncio("ancora_li", codice="OP01-001", visto=ORA),
            annuncio("oltre_il_limite", codice="OP01-002", visto=prima),
            annuncio("mai_ricercato", codice="OP01-003", visto=prima),
            annuncio("ebay_sparito", piattaforma="ebay_it", codice="OP01-004", visto=prima),
            annuncio("ebay_oltre", piattaforma="ebay_it", codice="OP01-005", visto=prima),
        ]
    )
    db.add_all(
        [
            RicercaVinted(codice="OP01-001", ultima_ricerca=ORA, pagine_lette=1),
            # tre pagine lette = fermata dal limite: gli altri potrebbero essere oltre
            RicercaVinted(codice="OP01-002", ultima_ricerca=ORA, pagine_lette=3),
            RicercaEbay(codice="OP01-004", ultima_ricerca=ORA, chiamate=1),
            RicercaEbay(codice="OP01-005", ultima_ricerca=ORA, chiamate=2),
        ]
    )
    db.commit()
    fatto = esegui(db)
    assert (fatto["spariti_vinted"], fatto["spariti_ebay"]) == (1, 1)
    assert {a.id_esterno for a in db.scalars(select(Annuncio))} == {
        "ancora_li",
        "oltre_il_limite",
        "mai_ricercato",
        "ebay_oltre",
    }
