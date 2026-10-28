from decimal import Decimal

import pytest

from app.prezzi.gradate import (
    Grading,
    etichetta_grading,
    leggi_grading,
    riepiloga_gradate,
    voto_valido,
)


@pytest.mark.parametrize(
    ("descrizione", "societa", "voto"),
    [
        ("PSA 9", "PSA", "9.0"),  # dai dati veri di CardTrader
        ("[PSA 9.0] ^_^ Experience and Passion at your Service ^_^", "PSA", "9.0"),
        ("BGS 9.5", "BGS", "9.5"),
        ("psa 10", "PSA", "10.0"),
        ("PSA10", "PSA", "10.0"),
        ("CGC: 8,5", "CGC", "8.5"),
        ("Carta in ottime condizioni, gradata BGS-9", "BGS", "9.0"),
        ("graded SGC 7", "SGC", "7.0"),
        ("GRAAD 9", "GRAAD", "9.0"),
        ("PSA 9 PSA 9", "PSA", "9.0"),  # lo stesso voto ripetuto non è ambiguo
    ],
)
def test_legge_societa_e_voto(descrizione, societa, voto):
    assert leggi_grading(descrizione) == Grading(societa, Decimal(voto))


@pytest.mark.parametrize(
    "descrizione",
    [
        None,
        "",
        "Carta bellissima",
        "[AiGrad 9.0]",  # non è una società che conosciamo
        "PSA",  # niente voto
        "PSA 11",
        "PSA 10.5",
        "PSA 9.3",  # i voti vanno a mezzo punto
        "PSA 0",
        "PSA 9, prima BGS 8.5",  # due valutazioni: non si sa quale vale
        "PSA 9 BGS 9",
        "SUPSA 9",  # la società deve essere una parola intera
        "PSA 912345",
        "APPLE 9",  # "AP" dentro un'altra parola
    ],
)
def test_non_si_inventa_un_voto(descrizione):
    assert leggi_grading(descrizione) is None


def test_etichette():
    assert etichetta_grading("PSA", Decimal("9.0")) == "PSA 9"
    assert etichetta_grading("BGS", Decimal("9.5")) == "BGS 9.5"
    assert Grading("PSA", Decimal("10.0")).etichetta == "PSA 10"


@pytest.mark.parametrize(
    ("voto", "valido"),
    [("1", True), ("9.5", True), ("10", True), ("0.5", False), ("10.5", False), ("9.3", False)],
)
def test_voto_valido(voto, valido):
    assert voto_valido(Decimal(voto)) is valido


def offerta(cent, descrizione, lingua="jp", graded=True, **extra):
    return {
        "price": {"cents": cent, "currency": "EUR"},
        "graded": graded,
        "description": descrizione,
        "properties_hash": {"onepiece_language": lingua, "condition": "Near Mint"},
        **extra,
    }


def test_le_offerte_si_raggruppano_per_lingua_societa_e_voto():
    esito = riepiloga_gradate(
        [
            offerta(4564, "PSA 9"),
            offerta(5063, "[PSA 9.0] ciao"),
            offerta(6000, "PSA 9"),
            offerta(9000, "PSA 10"),
            offerta(4000, "BGS 9"),
            offerta(3000, "PSA 9", lingua="en"),
        ]
    )
    chiavi = [(r.lingua_fonte, r.grading.etichetta, r.n_offerte) for r in esito.riepiloghi]
    assert chiavi == [
        ("en", "PSA 9", 1),
        ("jp", "BGS 9", 1),
        ("jp", "PSA 9", 3),
        ("jp", "PSA 10", 1),
    ]
    psa9 = next(
        r
        for r in esito.riepiloghi
        if r.lingua_fonte == "jp" and r.grading.voto == 9 and r.grading.societa == "PSA"
    )
    assert (psa9.minimo, psa9.mediana, psa9.massimo) == (
        Decimal("45.64"),
        Decimal("50.63"),
        Decimal("60.00"),
    )
    assert psa9.mercato == Decimal("50.63")  # mediana delle 3 più basse = tutte e tre


def test_le_carte_non_gradate_non_entrano():
    esito = riepiloga_gradate([offerta(100, "PSA 9", graded=False), offerta(200, "PSA 9")])
    assert [r.n_offerte for r in esito.riepiloghi] == [1]


def test_le_offerte_non_chiare_si_contano_ma_non_entrano_nei_prezzi():
    esito = riepiloga_gradate(
        [offerta(100, "[AiGrad 9.0]"), offerta(200, "gradata ottima"), offerta(300, "PSA 8")]
    )
    assert esito.non_riconosciute == 2
    assert [r.grading.etichetta for r in esito.riepiloghi] == ["PSA 8"]


def test_bundle_valute_diverse_e_senza_lingua_scartati():
    esito = riepiloga_gradate(
        [
            offerta(100, "PSA 9", bundle_size=2),
            {**offerta(100, "PSA 9"), "price": {"cents": 100, "currency": "USD"}},
            {**offerta(100, "PSA 9"), "properties_hash": {}},
        ]
    )
    assert esito.riepiloghi == [] and esito.non_riconosciute == 0
