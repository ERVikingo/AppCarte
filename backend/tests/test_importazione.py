from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session

from app.cardtrader.client import ErroreCardTrader
from app.db.modelli import (
    Base,
    Carta,
    Gioco,
    PrezzoFoil,
    PrezzoGiornaliero,
    PrezzoGradata,
    SetCarte,
)
from app.importazione.cardtrader import importa_gioco
from app.prezzi.riepilogo import riepiloga_offerte

OGGI = date(2026, 10, 25)


def offerta(cent, lingua="en", condizione="Near Mint", graded=False, bundle=1, **proprieta):
    props = {"onepiece_language": lingua, "condition": condizione, **proprieta}
    return {
        "price": {"cents": cent, "currency": "EUR"},
        "graded": graded,
        "bundle_size": bundle,
        "properties_hash": props,
    }


class ClientFinto:
    def __init__(self, blueprint, offerte, espansioni=None):
        self._blueprint = blueprint
        self._offerte = offerte
        self._espansioni = espansioni or [
            {"id": 3332, "game_id": 15, "code": "op01", "name": "OP-01: Romance Dawn"}
        ]
        self.offerte_per_set = {}

    def giochi(self):
        return [{"id": 15, "name": "One Piece", "display_name": "One Piece"}]

    def espansioni(self):
        return self._espansioni

    def categorie(self, game_id=None):
        return [
            {"id": 192, "name": "One Piece Single Card"},
            {"id": 194, "name": "One Piece Boosters"},
            {"id": 197, "name": "One Piece Sleeves"},
        ]

    def blueprint(self, expansion_id):
        if isinstance(self._blueprint, Exception):
            raise self._blueprint
        return self._blueprint

    def offerte(self, *, expansion_id=None, **_):
        return self._offerte


BLUEPRINT = [
    {
        "id": 1,
        "category_id": 192,
        "name": 'Eustass"Captain"Kid',
        "version": "Fixed Reprint",
        "image_url": "https://img/1.jpg",
        "card_market_ids": [690858],
        "tcg_player_id": 454575,
        "fixed_properties": {"collector_number": "OP01-051", "onepiece_rarity": "Super Rare"},
    },
    # Nessuna proprietà fissa: codice e rarità arrivano dalle offerte
    {"id": 2, "category_id": 192, "name": "Jack", "version": None, "fixed_properties": {}},
    # Nessuna offerta e nessuna proprietà: la carta esiste lo stesso
    {
        "id": 3,
        "category_id": 192,
        "name": "Carta senza dati",
        "version": "",
        "fixed_properties": {},
    },
    # Una bustina di protezione: non è né una carta né un sigillato, non va importata
    {"id": 4, "category_id": 197, "name": "Sleeves OP-01", "version": None, "fixed_properties": {}},
]

OFFERTE = {
    "1": [
        offerta(100),
        offerta(200),
        offerta(300),
        offerta(400),
        offerta(50, lingua="jp"),
        offerta(30, lingua="kr"),
        offerta(40, lingua="zh-CN"),
        offerta(999999, graded=True),  # gradata: esclusa
        offerta(1, bundle=4),  # bundle: escluso
        offerta(250, condizione="Slightly Played"),
    ],
    "2": [offerta(19, collector_number="OP01-102", onepiece_rarity="Rare")],
    "3": [],
    "4": [offerta(450, lingua="en")],
}


@pytest.fixture
def db():
    motore = create_engine("sqlite:///:memory:")

    @event.listens_for(motore, "connect")
    def abilita_chiavi_esterne(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(motore)
    with Session(motore) as sessione:
        yield sessione


def conta(db, modello):
    return db.scalar(select(func.count()).select_from(modello))


def prezzo(db, codice, lingua, condizione="Near Mint", data=OGGI):
    return db.scalar(
        select(PrezzoGiornaliero)
        .join(Carta)
        .where(
            Carta.codice == codice,
            PrezzoGiornaliero.lingua == lingua,
            PrezzoGiornaliero.condizione_originale == condizione,
            PrezzoGiornaliero.data == data,
        )
    )


def test_importa_gioco_set_e_carte(db):
    risultato = importa_gioco(ClientFinto(BLUEPRINT, OFFERTE), db, "one piece", oggi=OGGI)
    assert not risultato.errori
    gioco = db.scalar(select(Gioco))
    assert (gioco.codice, gioco.nome, gioco.cardtrader_id) == ("onepiece", "One Piece", 15)
    assert db.scalar(select(SetCarte)).codice == "op01"
    assert conta(db, Carta) == 3
    kid = db.scalar(select(Carta).where(Carta.cardtrader_id == 1))
    assert (kid.codice, kid.rarita, kid.versione) == ("OP01-051", "Super Rare", "Fixed Reprint")
    assert kid.cardmarket_ids == [690858]
    assert kid.tcgplayer_id == "454575"


def test_codice_e_rarita_dalle_offerte_quando_mancano_le_proprieta_fisse(db):
    importa_gioco(ClientFinto(BLUEPRINT, OFFERTE), db, "one piece", oggi=OGGI)
    jack = db.scalar(select(Carta).where(Carta.cardtrader_id == 2))
    assert (jack.codice, jack.rarita) == ("OP01-102", "Rare")


def test_carta_senza_dati_viene_creata_lo_stesso(db):
    importa_gioco(ClientFinto(BLUEPRINT, OFFERTE), db, "one piece", oggi=OGGI)
    vuota = db.scalar(select(Carta).where(Carta.cardtrader_id == 3))
    assert (vuota.codice, vuota.versione) == ("", None)
    assert vuota.prezzi == []


def test_prezzi_per_lingua_e_condizione_con_codici_nostri(db):
    importa_gioco(ClientFinto(BLUEPRINT, OFFERTE), db, "one piece", oggi=OGGI)
    en = prezzo(db, "OP01-051", "en")
    assert (en.n_offerte, en.prezzo_min, en.prezzo_mediana, en.prezzo_max) == (
        4,  # niente gradata e niente bundle
        Decimal("1.00"),
        Decimal("2.50"),
        Decimal("4.00"),
    )
    assert prezzo(db, "OP01-051", "ja").prezzo_mediana == Decimal("0.50")  # jp -> ja
    assert prezzo(db, "OP01-051", "ko").prezzo_mediana == Decimal("0.30")  # kr -> ko
    assert prezzo(db, "OP01-051", "zh").prezzo_mediana == Decimal("0.40")  # zh-CN -> zh
    assert prezzo(db, "OP01-051", "en", "Slightly Played").prezzo_mediana == Decimal("2.50")
    assert prezzo(db, "OP01-051", "en").fonte == "cardtrader"
    assert prezzo(db, "OP01-051", "en").condizione == "NM"


def test_rilanciare_lo_stesso_giorno_non_duplica_e_aggiorna(db):
    importa_gioco(ClientFinto(BLUEPRINT, OFFERTE), db, "one piece", oggi=OGGI)
    carte, prezzi = conta(db, Carta), conta(db, PrezzoGiornaliero)

    nuove = {**OFFERTE, "1": [offerta(500), offerta(700)]}
    risultato = importa_gioco(ClientFinto(BLUEPRINT, nuove), db, "one piece", oggi=OGGI)

    assert conta(db, Carta) == carte
    assert conta(db, PrezzoGiornaliero) == prezzi + 0  # non cresce
    assert risultato.set_importati[0].prezzi_nuovi == 0
    assert prezzo(db, "OP01-051", "en").prezzo_mediana == Decimal("6.00")


def test_un_nuovo_giorno_aggiunge_una_riga_per_lo_storico(db):
    importa_gioco(ClientFinto(BLUEPRINT, OFFERTE), db, "one piece", oggi=OGGI)
    prima = conta(db, PrezzoGiornaliero)
    domani = date(2026, 10, 26)
    nuove = {**OFFERTE, "1": [offerta(120)]}
    importa_gioco(ClientFinto(BLUEPRINT, nuove), db, "one piece", oggi=domani)

    # Il giorno dopo ogni gruppo con offerte (carta 1 in inglese e carta 2) ha una riga nuova
    assert conta(db, PrezzoGiornaliero) == prima + 2
    assert prezzo(db, "OP01-051", "en", data=OGGI).prezzo_mediana == Decimal("2.50")
    assert prezzo(db, "OP01-051", "en", data=domani).prezzo_mediana == Decimal("1.20")


def test_un_codice_gia_noto_non_viene_cancellato(db):
    importa_gioco(ClientFinto(BLUEPRINT, OFFERTE), db, "one piece", oggi=OGGI)
    senza_dati = [{**BLUEPRINT[0], "fixed_properties": {}}] + BLUEPRINT[1:]
    importa_gioco(ClientFinto(senza_dati, {"1": [], "2": [], "3": []}), db, "one piece", oggi=OGGI)
    kid = db.scalar(select(Carta).where(Carta.cardtrader_id == 1))
    assert (kid.codice, kid.rarita) == ("OP01-051", "Super Rare")


def test_un_set_in_errore_non_ferma_gli_altri(db):
    class ClientConUnErrore(ClientFinto):
        def blueprint(self, expansion_id):
            if expansion_id == 1:
                raise ErroreCardTrader("boom")
            return super().blueprint(expansion_id)

    espansioni = [
        {"id": 1, "game_id": 15, "code": "aaa", "name": "Set rotto"},
        {"id": 2, "game_id": 15, "code": "op01", "name": "OP-01"},
    ]
    risultato = importa_gioco(
        ClientConUnErrore(BLUEPRINT, OFFERTE, espansioni), db, "one piece", oggi=OGGI
    )
    assert list(risultato.errori) == ["aaa"]
    assert [s.codice for s in risultato.set_importati] == ["op01"]
    assert conta(db, Carta) == 3


def test_importa_un_solo_set(db):
    espansioni = [
        {"id": 1, "game_id": 15, "code": "op01", "name": "OP-01"},
        {"id": 2, "game_id": 15, "code": "op02", "name": "OP-02"},
    ]
    risultato = importa_gioco(
        ClientFinto(BLUEPRINT, OFFERTE, espansioni), db, "one piece", solo_set="OP02", oggi=OGGI
    )
    assert [s.codice for s in risultato.set_importati] == ["op02"]
    with pytest.raises(ErroreCardTrader, match="non trovato"):
        importa_gioco(ClientFinto(BLUEPRINT, OFFERTE), db, "one piece", solo_set="xx")


def test_riepilogo_mediana_arrotondata_e_gruppi():
    righe = riepiloga_offerte([offerta(100), offerta(201), offerta(100, lingua="jp")])
    en = next(r for r in righe if r.lingua_fonte == "en")
    assert (en.n_offerte, en.minimo, en.mediana, en.massimo) == (
        2,
        Decimal("1.00"),
        Decimal("1.50"),  # 1.505 arrotondato al centesimo pari
        Decimal("2.01"),
    )
    assert len(righe) == 2


def test_riepilogo_ignora_valute_diverse_da_euro_e_offerte_senza_lingua():
    usd = {**offerta(100), "price": {"cents": 100, "currency": "USD"}}
    senza_lingua = {"price": {"cents": 100, "currency": "EUR"}, "properties_hash": {}}
    assert riepiloga_offerte([usd, senza_lingua]) == []


def test_gli_accessori_non_diventano_carte_ne_sigillati(db):
    risultato = importa_gioco(ClientFinto(BLUEPRINT, OFFERTE), db, "one piece", oggi=OGGI)
    assert conta(db, Carta) == 3
    assert db.scalar(select(Carta).where(Carta.cardtrader_id == 4)) is None
    assert risultato.set_importati[0].prodotti_saltati == 1


def test_senza_categoria_carte_singole_si_ferma(db):
    class SenzaCategoria(ClientFinto):
        def categorie(self, game_id=None):
            return [{"id": 194, "name": "One Piece Boosters"}]

    with pytest.raises(ErroreCardTrader, match="carte singole"):
        importa_gioco(SenzaCategoria(BLUEPRINT, OFFERTE), db, "one piece", oggi=OGGI)
    assert conta(db, Carta) == 0


def test_la_condizione_nostra_deriva_dalla_scala_di_cardtrader(db):
    importa_gioco(ClientFinto(BLUEPRINT, OFFERTE), db, "one piece", oggi=OGGI)
    assert prezzo(db, "OP01-051", "en", "Near Mint").condizione == "NM"
    assert prezzo(db, "OP01-051", "en", "Slightly Played").condizione == "EX"


def test_rilanciando_si_aggiornano_anche_i_prezzi_gia_salvati(db):
    importa_gioco(ClientFinto(BLUEPRINT, OFFERTE), db, "one piece", oggi=OGGI)
    for riga in db.scalars(select(PrezzoGiornaliero)):
        riga.condizione = None
    db.commit()

    importa_gioco(ClientFinto(BLUEPRINT, OFFERTE), db, "one piece", oggi=OGGI)
    assert prezzo(db, "OP01-051", "en", "Slightly Played").condizione == "EX"
    assert (
        db.scalar(
            select(func.count())
            .select_from(PrezzoGiornaliero)
            .where(PrezzoGiornaliero.condizione.is_(None))
        )
        == 0
    )


def test_condizione_sconosciuta_resta_vuota_e_viene_segnalata(db, caplog):
    nuove = {"1": [offerta(100, condizione="Mint Plus Plus")], "2": [], "3": []}
    with caplog.at_level("WARNING"):
        importa_gioco(ClientFinto(BLUEPRINT, nuove), db, "one piece", oggi=OGGI)
    assert prezzo(db, "OP01-051", "en", "Mint Plus Plus").condizione is None
    assert "Mint Plus Plus" in caplog.text


def test_offerta_senza_condizione_non_e_un_avviso(db, caplog):
    nuove = {"1": [offerta(100, condizione="")], "2": [], "3": []}
    with caplog.at_level("WARNING"):
        importa_gioco(ClientFinto(BLUEPRINT, nuove), db, "one piece", oggi=OGGI)
    assert prezzo(db, "OP01-051", "en", "").condizione is None
    assert "senza corrispondenza" not in caplog.text


def test_una_carta_spostata_in_un_altro_set_non_da_errore(db):
    primo = [{"id": 1, "game_id": 15, "code": "aaa", "name": "Set A"}]
    importa_gioco(ClientFinto(BLUEPRINT, OFFERTE, primo), db, "one piece", oggi=OGGI)
    prima = db.scalar(select(Carta).where(Carta.cardtrader_id == 1)).id

    # CardTrader sposta le carte nel set B: stesse carte, set diverso
    secondo = [{"id": 2, "game_id": 15, "code": "bbb", "name": "Set B"}]
    risultato = importa_gioco(ClientFinto(BLUEPRINT, OFFERTE, secondo), db, "one piece", oggi=OGGI)

    assert not risultato.errori
    assert conta(db, Carta) == 3  # nessun doppione
    spostata = db.scalar(select(Carta).where(Carta.cardtrader_id == 1))
    assert spostata.id == prima
    assert spostata.set_carte.codice == "bbb"


def test_un_errore_del_database_su_un_set_non_ferma_gli_altri(db, monkeypatch):
    from sqlalchemy.exc import IntegrityError

    from app.importazione import cardtrader as modulo

    originale = modulo.importa_set

    def con_errore_sul_primo(ct, db_, gioco, espansione, *args, **kwargs):
        if espansione["code"] == "aaa":
            raise IntegrityError("INSERT", {}, Exception("doppione"))
        return originale(ct, db_, gioco, espansione, *args, **kwargs)

    monkeypatch.setattr(modulo, "importa_set", con_errore_sul_primo)
    espansioni = [
        {"id": 1, "game_id": 15, "code": "aaa", "name": "Set rotto"},
        {"id": 2, "game_id": 15, "code": "op01", "name": "OP-01"},
    ]
    risultato = importa_gioco(
        ClientFinto(BLUEPRINT, OFFERTE, espansioni), db, "one piece", oggi=OGGI
    )
    assert list(risultato.errori) == ["aaa"]
    assert [s.codice for s in risultato.set_importati] == ["op01"]
    assert conta(db, Carta) == 3


# ---- Prezzo di mercato: mediana delle 3 offerte più basse ----

# Offerte vere di Sogeking OP03-122a in inglese, Near Mint (CardTrader, 28/10/2026)
SOGEKING_EN = [2016, 2025, 2258, 2530, 2739, 3552, 3603, 3956, 4052, 6064, 9064]


def test_prezzo_di_mercato_su_offerte_sparse():
    (en,) = riepiloga_offerte([offerta(c) for c in SOGEKING_EN])
    assert en.mediana == Decimal("35.52")  # le offerte care alzano la mediana
    assert en.mercato == Decimal("20.25")  # dove si compra davvero: 20,16 · 20,25 · 22,58


def test_prezzo_di_mercato_su_offerte_compatte_resta_vicino_alla_mediana():
    (jp,) = riepiloga_offerte(
        [offerta(c, lingua="jp") for c in (2474, 2474, 2475, 2485, 2640, 3241, 5063)]
    )
    assert (jp.mediana, jp.mercato) == (Decimal("24.85"), Decimal("24.74"))


@pytest.mark.parametrize(
    ("centesimi", "atteso"),
    [
        ((500, 2000, 2100, 2200, 3000), "20.00"),  # un'offerta isolata in basso non conta
        ((11, 34, 1000064), "0.34"),  # né una "parcheggiata" a 10.000 €
        ((18, 18, 1000064), "0.18"),
        ((11, 1000064), "0.11"),  # 2 offerte lontanissime: la più bassa
        ((1524, 1827), "16.76"),  # 2 offerte vicine: la media
        ((1676,), "16.76"),
        ((1000, 1100, 1200), "11.00"),
    ],
)
def test_prezzo_di_mercato_resiste_alle_offerte_assurde(centesimi, atteso):
    (riga,) = riepiloga_offerte([offerta(c) for c in centesimi])
    assert riga.mercato == Decimal(atteso)


def test_l_import_salva_il_prezzo_di_mercato(db):
    importa_gioco(ClientFinto(BLUEPRINT, OFFERTE), db, "one piece", oggi=OGGI)
    righe = db.scalars(select(PrezzoGiornaliero)).all()
    assert righe and all(r.prezzo_mercato is not None for r in righe)
    assert all(r.valore == r.prezzo_mercato for r in righe)


# --- Prodotti sigillati e carte gradate --------------------------------------------------------


def gradata(cent, descrizione, lingua="jp"):
    return {**offerta(cent, lingua=lingua, graded=True), "description": descrizione}


class ClientConSigillati(ClientFinto):
    def categorie(self, game_id=None):
        return [
            {"id": 192, "name": "One Piece Single Card"},
            {"id": 193, "name": "One Piece Booster Boxes"},
            {"id": 194, "name": "One Piece Boosters"},
            {"id": 197, "name": "One Piece Sleeves"},
        ]


def senza_condizione(cent, lingua="jp"):
    """I sigillati non hanno una condizione: l'offerta porta solo la lingua."""
    return {
        "price": {"cents": cent, "currency": "EUR"},
        "graded": False,
        "bundle_size": 1,
        "properties_hash": {"onepiece_language": lingua},
    }


BLUEPRINT_SIGILLATI = [
    *BLUEPRINT,
    {
        "id": 5,
        "category_id": 194,
        "name": "Romance Dawn Booster",
        "version": "",
        "fixed_properties": {},
    },
    {
        "id": 6,
        "category_id": 193,
        "name": "Romance Dawn Booster Box",
        "version": "Asian",
        "fixed_properties": {},
    },
]


def importa_con_sigillati(db, offerte_extra=None):
    offerte = {
        **OFFERTE,
        "5": [senza_condizione(805), senza_condizione(900), senza_condizione(1200)],
        "6": [senza_condizione(7864, "zh-CN"), senza_condizione(8000, "zh-CN")],
        **(offerte_extra or {}),
    }
    return importa_gioco(
        ClientConSigillati(BLUEPRINT_SIGILLATI, offerte), db, "one piece", oggi=OGGI
    )


@pytest.mark.parametrize(
    ("categoria", "tipo"),
    [
        ("One Piece Booster Boxes", "box"),
        ("One Piece Boosters", "bustina"),
        ("One Piece Starter Decks", "mazzo"),
        ("One Piece Tins", "tin"),
        ("One Piece Cases & Displays", "case"),
        ("One Piece Bundles & Sets", "box"),
        ("One Piece Extra - Box Sets", "box"),
        ("One Piece Single Card", None),
        ("One Piece Sleeves", None),
        ("One Piece Playmats", None),
        ("One Piece Storage & Deck Boxes", None),
        ("One Piece Albums", None),
        ("One Piece DON Token", None),
        ("Lorcana Booster Boxes", "box"),
        ("Lorcana Bundles & Prerelease Kits", "box"),
        ("Lorcana Cases & Displays", "case"),
        ("Lorcana Starter Decks", "mazzo"),
        ("Lorcana Singles", None),
        ("Lorcana Complete Sets", None),
        ("Lorcana Token", None),
    ],
)
def test_il_tipo_di_sigillato_dalla_categoria(categoria, tipo):
    from app.importazione.cardtrader import tipo_sigillato

    assert tipo_sigillato(categoria) == tipo


def test_i_sigillati_si_importano_con_il_loro_tipo(db):
    risultato = importa_con_sigillati(db)
    bustina = db.scalar(select(Carta).where(Carta.cardtrader_id == 5))
    box = db.scalar(select(Carta).where(Carta.cardtrader_id == 6))
    assert (bustina.tipo, bustina.codice, bustina.nome) == ("bustina", "", "Romance Dawn Booster")
    assert (box.tipo, box.versione) == ("box", "Asian")
    assert db.scalar(select(Carta).where(Carta.cardtrader_id == 1)).tipo == "carta"
    # Le sleeves restano fuori
    assert db.scalar(select(Carta).where(Carta.cardtrader_id == 4)) is None
    parziale = risultato.set_importati[0]
    assert (parziale.carte_nuove, parziale.sigillati_nuovi, parziale.prodotti_saltati) == (3, 2, 1)


def test_i_sigillati_hanno_il_prezzo_per_lingua_come_nuovi(db):
    importa_con_sigillati(db)
    riga = db.scalar(
        select(PrezzoGiornaliero)
        .join(Carta)
        .where(Carta.cardtrader_id == 5, PrezzoGiornaliero.lingua == "ja")
    )
    assert (riga.condizione, riga.condizione_originale) == ("NM", "")
    assert riga.n_offerte == 3
    assert riga.valore == Decimal("9.00")  # mediana delle 3 più basse
    cinese = db.scalar(select(PrezzoGiornaliero).join(Carta).where(Carta.cardtrader_id == 6))
    assert cinese.lingua == "zh" and cinese.condizione == "NM"


def test_rilanciare_l_importazione_non_duplica_sigillati_e_gradate(db):
    extra = {"1": [*OFFERTE["1"], gradata(4564, "PSA 9"), gradata(5063, "PSA 9")]}
    importa_con_sigillati(db, extra)
    carte, prezzi, gradate = (
        conta(db, Carta),
        conta(db, PrezzoGiornaliero),
        conta(db, PrezzoGradata),
    )
    importa_con_sigillati(db, extra)
    assert (conta(db, Carta), conta(db, PrezzoGiornaliero), conta(db, PrezzoGradata)) == (
        carte,
        prezzi,
        gradate,
    )


def test_le_gradate_hanno_prezzi_separati_per_societa_e_voto(db):
    extra = {
        "1": [
            *OFFERTE["1"],
            gradata(4564, "PSA 9"),
            gradata(5063, "[PSA 9.0] ciao"),
            gradata(9000, "PSA 10"),
            gradata(4000, "BGS 9.5"),
            gradata(1234, "[AiGrad 9.0]"),  # società sconosciuta: non entra
        ]
    }
    risultato = importa_con_sigillati(db, extra)
    righe = db.scalars(select(PrezzoGradata).join(Carta).where(Carta.cardtrader_id == 1)).all()
    chiavi = {(r.lingua, r.societa, r.voto): r.n_offerte for r in righe}
    assert chiavi == {
        ("ja", "PSA", Decimal("9.0")): 2,
        ("ja", "PSA", Decimal("10.0")): 1,
        ("ja", "BGS", Decimal("9.5")): 1,
    }
    psa9 = next(r for r in righe if r.societa == "PSA" and r.voto == 9)
    assert psa9.valore == Decimal("48.14")  # mediana delle 2 offerte più basse (45,64 e 50,63)
    parziale = risultato.set_importati[0]
    assert parziale.prezzi_gradate == 3
    # La gradata senza descrizione già presente in OFFERTE e quella "AiGrad" non si capiscono
    assert parziale.gradate_non_riconosciute == 2
    # E non sporcano i prezzi delle raw
    assert prezzo(db, "OP01-051", "en", "Near Mint").n_offerte == 4


def test_i_sigillati_non_hanno_prezzi_gradati(db):
    extra = {"5": [senza_condizione(805), gradata(9999, "PSA 10")]}
    importa_con_sigillati(db, extra)
    assert conta(db, PrezzoGradata) == 0


def test_due_lingue_della_fonte_che_per_noi_sono_una_non_vanno_in_conflitto(db):
    """Pokémon, set m2: offerte in zh-CN e zh-TW sulla stessa carta. Vince la riga più ricca."""
    offerte = {
        "1": [
            offerta(500, lingua="zh-CN"),
            offerta(900, lingua="zh-TW"),
            offerta(1000, lingua="zh-TW"),
        ]
    }
    risultato = importa_gioco(ClientFinto(BLUEPRINT, offerte), db, "one piece", oggi=OGGI)
    assert risultato.errori == {}
    (riga,) = db.scalars(select(PrezzoGiornaliero).where(PrezzoGiornaliero.lingua == "zh")).all()
    assert riga.n_offerte == 2 and float(riga.prezzo_min) == 9.0


# ---- Lorcana: la foil costa un'altra cifra, ma Enchanted e simili esistono solo foil ----


class ClientLorcana(ClientFinto):
    def giochi(self):
        return [{"id": 18, "name": "Lorcana", "display_name": "Disney Lorcana"}]

    def espansioni(self):
        return [{"id": 3777, "game_id": 18, "code": "lor5", "name": "Shimmering Skies"}]

    def categorie(self, game_id=None):
        return [
            {"id": 214, "name": "Lorcana Singles"},
            {"id": 215, "name": "Lorcana Booster Boxes"},
            {"id": 217, "name": "Lorcana Bundles & Prerelease Kits"},
            {"id": 220, "name": "Lorcana Playmats"},
        ]


def proprieta_foil(predefinita="false"):
    return {
        "name": "lorcana_foil",
        "type": "boolean",
        "default_value": predefinita,
        "possible_values": [True, False],
    }


def carta_lorcana(id_carta, codice, rarita, *modificabili):
    return {
        "id": id_carta,
        "category_id": 214,
        "name": f"Carta {codice}",
        "version": "",
        "fixed_properties": {"collector_number": codice, "lorcana_rarity": rarita},
        "editable_properties": [{"name": "condition"}, *modificabili],
    }


def offerta_lorcana(cent, lingua="en", foil=False):
    return {
        "price": {"cents": cent, "currency": "EUR"},
        "graded": False,
        "bundle_size": 1,
        "properties_hash": {
            "condition": "Near Mint",
            "lorcana_language": lingua,
            "lorcana_foil": foil,
        },
    }


def importa_lorcana(db, blueprint, offerte):
    return importa_gioco(ClientLorcana(blueprint, offerte), db, "lorcana", oggi=OGGI)


def test_lorcana_entra_col_suo_codice_e_la_sua_rarita(db):
    importa_lorcana(db, [carta_lorcana(1, "124", "Rare", proprieta_foil())], {})
    assert db.scalar(select(Gioco)).codice == "lorcana"
    assert db.scalar(select(Carta)).rarita == "Rare"


def test_lorcana_la_foil_non_fa_il_prezzo_della_normale(db):
    offerte = {
        "1": [
            offerta_lorcana(127),
            offerta_lorcana(422, foil=True),
            offerta_lorcana(430, foil=True),
        ]
    }
    importa_lorcana(db, [carta_lorcana(1, "124", "Rare", proprieta_foil())], offerte)
    riga = prezzo(db, "124", "en")
    assert riga.n_offerte == 1 and float(riga.prezzo_mercato) == 1.27
    foil = db.scalar(select(PrezzoFoil))
    assert foil.n_offerte == 2 and foil.condizione == "NM" and float(foil.prezzo_mercato) == 4.26
    assert db.scalar(select(Carta)).foil_a_parte is True


def test_lorcana_rilanciando_i_prezzi_foil_non_si_duplicano(db):
    offerte = {"1": [offerta_lorcana(127), offerta_lorcana(422, foil=True)]}
    blueprint = [carta_lorcana(1, "124", "Rare", proprieta_foil())]
    importa_lorcana(db, blueprint, dict(offerte))
    importa_lorcana(db, blueprint, {"1": [offerta_lorcana(127), offerta_lorcana(500, foil=True)]})
    assert conta(db, PrezzoFoil) == 1
    assert float(db.scalar(select(PrezzoFoil)).prezzo_mercato) == 5.0


def test_lorcana_una_enchanted_esiste_solo_foil_e_ha_il_suo_prezzo(db):
    offerte = {"1": [offerta_lorcana(20000, foil=True), offerta_lorcana(21000, foil=True)]}
    importa_lorcana(db, [carta_lorcana(1, "205", "Enchanted")], offerte)
    assert float(prezzo(db, "205", "en").prezzo_mercato) == 205.0
    assert conta(db, PrezzoFoil) == 0 and db.scalar(select(Carta)).foil_a_parte is False


def test_lorcana_se_la_foil_e_gia_attiva_e_la_stampa_normale(db):
    offerte = {"1": [offerta_lorcana(300, foil=True)]}
    importa_lorcana(db, [carta_lorcana(1, "007", "Common", proprieta_foil("true"))], offerte)
    assert float(prezzo(db, "007", "en").prezzo_mercato) == 3.0


def test_lorcana_c_e_in_italiano_e_le_lingue_si_traducono(db):
    offerte = {
        "1": [offerta_lorcana(50, "it"), offerta_lorcana(60, "jp"), offerta_lorcana(70, "zh-CN")]
    }
    importa_lorcana(db, [carta_lorcana(1, "124", "Rare", proprieta_foil())], offerte)
    assert {p.lingua for p in db.scalars(select(PrezzoGiornaliero))} == {"it", "ja", "zh"}


def test_una_versione_troppo_lunga_si_taglia():
    from app.importazione.cardtrader import LUNGHEZZA_VERSIONE, _dati_carta

    dati = _dati_carta({"name": "Turtwig", "version": "x" * 300}, [])
    assert dati["versione"] == "x" * LUNGHEZZA_VERSIONE
