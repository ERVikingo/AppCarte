"""Scelta della stampa: casi presi dagli annunci veri della prima passata (OP-01, 27/10/2026).

Le stampe e i prezzi sono quelli di CardTrader di quel giorno, semplificati.
"""

import pytest

from app.mercato.stampe import (
    ALT,
    ALTRO_SET,
    AMBIGUO,
    DEDOTTA,
    INDIZI,
    PRESUNTA,
    PREZZO_ANOMALO,
    SENZA_CARTA,
    SP,
    UNICA,
    WANTED,
    Stampa,
    leggi_indizi,
    scegli_stampa,
    set_di_origine,
)

KID = [
    Stampa(1, "OP01-051", "op01", "Fixed Reprint", "Super Rare", prezzi={"ja": 0.11}),
    Stampa(2, "OP01-051f", "prb01", "Full Art", "Super Rare", prezzi={"ja": 2.98}),
    Stampa(3, "OP01-051a", "op01", "Alternate Art | Fixed Reprint", "Alternate Art"),
    Stampa(4, "OP01-051e", "p-errata", 'Pre-Errata Card | Missing Text "Up to"', "Super Rare"),
    Stampa(5, "OP01-051", "op03", "WANTED | Alternate Art", "Alternate Art", prezzi={"ja": 42.74}),
    Stampa(6, "OP01-051ae", "p-errata", "Alternate Art | Pre-Errata Card", "Alternate Art"),
]

SHANKS = [
    Stampa(10, "OP01-120", "op01", "Secret Rare", "Secret Rare", prezzi={"en": 1.09}),
    Stampa(11, "OP01-120", "prb01", "Reprint | missing pen symbol", "Secret Rare"),
    Stampa(12, "OP01-120a", "prb01", "Alternate Art", "Alternate Art", prezzi={"en": 14.21}),
    Stampa(
        13,
        "OP01-120a",
        "op01",
        "Alternate Art",
        "Alternate Art",
        prezzi={"en": 32.53},
        set_nome="OP-01: Romance Dawn",
    ),
    Stampa(14, "OP01-120m", "op01", "Manga Panel Alternate Art | Secret Rare", "Alternate Art"),
    Stampa(15, "OP01-120m", "prb01", "Manga Panel Alternate Art | Reprint", "Alternate Art"),
    Stampa(16, "OP01-120", "op-chp", "Limited Serial Numbered", "Promo"),
]

SANJI = [
    Stampa(20, "OP01-013", "op01", "Foil Rare", "Rare", prezzi={"en": 0.18}),
    Stampa(21, "OP01-013", "rpack", "Non-Foil | Revision Pack", "Rare", prezzi={"en": 0.24}),
    Stampa(22, "OP01-013a", "op01", "Alternate Art | Errata", "Alternate Art", {"en": 15.2}),
    Stampa(23, "OP01-013", "bandai", "1st Anniversary Set", "Promo", prezzi={"en": 170.64}),
]

VERGO = [
    Stampa(30, "OP02-099", "op02", None, "Super Rare", prezzi={"ja": 0.56}),
    Stampa(31, "OP02-099a", "op02", "Alternate Art", "Alternate Art", prezzi={"ja": 6.14}),
    Stampa(32, "OP02-099", "op04", "Alternate Art", "Alternate Art", prezzi={"ja": 50.12}),
    Stampa(33, "OP02-099a", "prb01", "Alternate Art", "Alternate Art", prezzi={"ja": 6.12}),
]


def scegli(titolo, prezzo, stampe, codice=None, lingua=None):
    return scegli_stampa(titolo, codice or stampe[0].codice[:8], prezzo, lingua, stampe)


# ---- Tratti delle stampe ----


def test_tratti_delle_stampe():
    assert KID[0].tratti() == frozenset()  # la stampa base non ha tratti distintivi
    assert KID[4].tratti() == {ALT, WANTED, SP, ALTRO_SET}
    assert VERGO[2].tratti() == {ALT, SP, ALTRO_SET}  # Alternate Art in OP04 = SP
    assert VERGO[3].tratti() == {ALT, ALTRO_SET}  # la PRB è una ristampa, non una SP
    special = Stampa(40, "OP14-029", "op16", "Special Rare", "Special Rare")
    assert {SP, ALT} <= special.tratti()  # CardTrader non dice "Alternate Art", ma lo è


# ---- Indizi del titolo ----


@pytest.mark.parametrize(
    ("titolo", "tratti"),
    [
        ("Sanji (OP01-013) (V.2) jap", {ALT}),
        ("Luffy SR AA V2 OP01-024", {ALT}),
        ("Kaido OP01-094 SR alt Cinese", {ALT}),
        ("Vergo SP OP02-099 Japonaise – Carte Parallèle", {SP, ALT}),
        ("Kid wanted sp op01-051 jap", {WANTED, SP}),
        ("Cavendish op01-008 boxtopper", {"box_topper"}),
        ('NAMI OP01-016 "For Asia" giapponese', {"for_asia"}),
        ("Luffy OP01-003 Demo Not for Sale", {"demo", "promo"}),
        ("Shanks sec op01-120", set()),  # la rarità non è una versione
        ("Monkey D. Luffy OP01-024 Holo Foil", set()),
    ],
)
def test_indizi(titolo, tratti):
    assert leggi_indizi(titolo, "OP01-000").tratti == tratti


def test_set_citati_e_set_del_codice():
    assert leggi_indizi("Kid op01-051 PRB01", "OP01-051").set_citati == {"prb01"}
    assert leggi_indizi("Luffy OP01-024 Romance Dawn OP01", "OP01-024").set_citati == set()
    assert leggi_indizi("Zoro op01-001 25th collection", "OP01-001").set_citati == {"eb02"}


# ---- Scelta ----


def test_senza_indizi_si_presume_la_stampa_base():
    s = scegli("Kid op01-051 jap", 1.5, KID, lingua="ja")
    assert (s.esito, s.carta_id) == (PRESUNTA, 1)


def test_wanted_sp():
    s = scegli("Kid wanted sp op01-051 jap", 39.0, KID, lingua="ja")
    assert (s.esito, s.carta_id) == (INDIZI, 5)


def test_alt_art_senza_set_e_incerta_se_anche_la_ristampa_ha_la_sua_alt_art():
    # OP01-120 ha un'Alternate Art in OP-01 e una in PRB-01, con disegni e prezzi diversi:
    # "AA" da solo non basta a scegliere (caso vero: Yamato OP04-112 in OP-04 e PRB-01)
    s = scegli("English OP01-120 Shanks SEC AA V2 OP01", 85.0, SHANKS)
    assert (s.esito, s.carta_id) == (AMBIGUO, None)


def test_alt_art_con_il_nome_del_set_di_origine():
    s = scegli("English OP01-120 Shanks SEC AA V2 Romance Dawn OP01", 85.0, SHANKS)
    assert (s.esito, s.carta_id) == (INDIZI, 13)


def test_alt_art_della_ristampa_se_il_titolo_cita_il_set():
    s = scegli("Shanks op01-120 alt art prb01", 20.0, SHANKS)
    assert (s.esito, s.carta_id) == (INDIZI, 12)


def test_manga():
    s = scegli("Shanks op01-120 manga alt", 900.0, SHANKS)
    assert (s.esito, s.carta_id) == (INDIZI, 14)


def test_sp_e_parallel():
    s = scegli("Vergo SP OP02-099 Japonaise – Carte Parallèle", 59.0, VERGO, lingua="ja")
    assert (s.esito, s.carta_id) == (INDIZI, 32)


def test_v2_e_alternate_art():
    s = scegli("Sanji (OP01-013) (V.2) jap", 15.9, SANJI)
    assert (s.esito, s.carta_id) == (INDIZI, 22)


def test_box_topper_chiamata_alternate_art_da_cardtrader():
    stampe = [
        Stampa(50, "OP01-034", "op01", None, "Common"),
        Stampa(51, "OP01-034a", "op01", "Alternate Art", "Alternate Art"),
    ]
    s = scegli("Inuarashi op01-034 boxtopper", 2.5, stampe)
    assert (s.esito, s.carta_id) == (INDIZI, 51)


def test_indizio_senza_stampa_corrispondente_resta_ambiguo():
    s = scegli("Kid op01-051 manga", 500.0, KID)
    assert (s.esito, s.carta_id) == (AMBIGUO, None)


def test_promo_senza_altro_resta_ambiguo():
    stampe = [
        Stampa(60, "OP01-016", "op01", None, "Rare"),
        Stampa(61, "OP01-016", "jp-promo", "Non-Foil | Matching Battle", "Promo"),
        Stampa(62, "OP01-016", "promo", "Foil | Gift Collection 2023", "Promo"),
    ]
    assert scegli("Nami OP01-016 (Promo)", 95.0, stampe).esito == AMBIGUO


@pytest.mark.parametrize(
    "titolo",
    ["carte one piece Sanji OP01-013", "Sanji op01-013", "One Piece - Sanji OP01-013"],
)
def test_senza_indizi_ma_prezzo_da_altra_stampa(titolo):
    # base a 0,18 €: a 15 € l'unica stampa del set con un prezzo vicino è l'Alternate Art
    s = scegli(titolo, 14.9, SANJI, lingua="en")
    assert (s.esito, s.carta_id) == (DEDOTTA, 22)
    # a 170 € sarebbe il 1st Anniversary Set, che è di un altro set: non si deduce
    s = scegli(titolo, 170.0, SANJI, lingua="en")
    assert (s.esito, s.carta_id) == (PREZZO_ANOMALO, None)
    assert s.stampa.id == 20  # la stampa che sarebbe stata scelta, per capire il caso


def test_non_si_deduce_se_anche_una_ristampa_ha_un_prezzo_vicino():
    mihawk = [
        Stampa(110, "OP01-070", "op01", "Fixed Reprint", "Super Rare", prezzi={"en": 1.39}),
        Stampa(111, "OP01-070a", "prb01", "Alternate Art", "Alternate Art", {"en": 12.58}),
        Stampa(112, "OP01-070a", "op01", "Alternate Art", "Alternate Art", {"en": 72.12}),
    ]
    assert scegli("Dracule Mihawk op01-070", 14.9, mihawk).esito == PREZZO_ANOMALO


def test_eb04_ha_la_stampa_base_in_op15():
    # CardTrader mette le EB04 nei set OP14/OP15: la base non è "di un altro set"
    stampe = [
        Stampa(120, "EB04-007", "op15", None, "Super Rare", prezzi={"en": 21.76}),
        Stampa(121, "EB04-007a", "op15", "Alternate Art", "Alternate Art", {"en": 58.65}),
        Stampa(122, "EB04-007s", "op17", "Special Rare", "Special Rare", {"en": 369.64}),
    ]
    assert set_di_origine("EB04-007", stampe) == "op15"
    assert scegli("Zoro eb04-007", 18.0, stampe).carta_id == 120
    assert scegli("Zoro eb04-007 alt art", 50.0, stampe).carta_id == 121
    assert scegli("SP Haki Roronoa Zoro EB04 007", 400.0, stampe).carta_id == 122


def test_alt_quando_l_unica_illustrazione_diversa_e_la_sp():
    stampe = [
        Stampa(130, "EB04-003", "op15", None, "Rare", prezzi={"en": 0.29}),
        Stampa(131, "EB04-003a", "op15", "Special Rare", "Special Rare", {"en": 100.64}),
    ]
    s = scegli("Smoker & Tashigi (EB04-003) (V.2)", 70.0, stampe)
    assert (s.esito, s.carta_id) == (INDIZI, 131)


def test_v1_e_la_stampa_base():
    s = scegli("Sanji (OP01-013) (V.1)", 1.0, SANJI, lingua="en")
    assert (s.esito, s.carta_id) == (INDIZI, 20)


def test_tr_e_treasure_rare():
    stampe = [
        Stampa(140, "OP16-042", "op16", None, "Rare", prezzi={"ja": 2.48}),
        Stampa(141, "OP16-042tr", "op16", "Treasure Rare | Japanese Exclusive", "Treasure Rare"),
    ]
    assert scegli("Prisoner of Impel Down TR op16-042", 29.9, stampe).carta_id == 141


def test_versione_scritta_nel_titolo():
    stampe = [
        Stampa(150, "PRB02-006", "prb02", None, "Rare", prezzi={"en": 5.06}),
        Stampa(151, "PRB02-006a", "prb02", "Alternate Art", "Alternate Art", {"en": 30.4}),
        Stampa(152, "PRB02-006", "promo", "Welcome Pack Vol.1", "Promo", prezzi={"en": 3.0}),
        Stampa(153, "PRB02-006", "promo", "ROUND1 Promo", "Promo", prezzi={"en": 108.84}),
    ]
    s = scegli("Roronoa Zoro Round 1 PRB02-006", 49.99, stampe)
    assert (s.esito, s.carta_id) == (INDIZI, 153)


def test_promo_con_codice_p():
    stampe = [
        Stampa(160, "P-041", "promo", None, "Promo", prezzi={"ja": 80.0}),
        Stampa(161, "P-041", "jp-promo", "Bandai Card Game Fest 23-24", "Promo", {"ja": 95.0}),
    ]
    assert set_di_origine("P-041", stampe) == "promo"
    s = scegli("Luffy P-041 Bandai Card Game Fest 23-24 JP", 95.0, stampe)
    assert (s.esito, s.carta_id) == (INDIZI, 161)


def test_prezzo_basso_e_plausibile_anche_con_la_spedizione():
    assert scegli("Sanji op01-013", 2.5, SANJI, lingua="en").esito == PRESUNTA


def test_prezzo_troppo_basso_per_la_stampa():
    s = scegli("Shanks op01-120 alt art Romance Dawn", 1.0, SHANKS)
    assert (s.esito, s.carta_id) == (PREZZO_ANOMALO, None)


def test_con_gli_indizi_il_margine_di_prezzo_e_piu_largo():
    # Alternate Art a 32,53 €: chi la mette a 150 € chiede tanto, ma è ancora quella stampa
    assert scegli("Shanks op01-120 alt art Romance Dawn", 150.0, SHANKS).esito == INDIZI


def test_senza_prezzi_cardtrader_non_si_scarta():
    stampe = [Stampa(70, "OP01-051", "op01"), Stampa(71, "OP01-051a", "op01", "Alternate Art")]
    assert scegli("Kid op01-051", 999.0, stampe).esito == PRESUNTA


def test_stampa_unica():
    s = scegli("Xebec Op17-055 Holo Foil Jap", 1.5, [Stampa(80, "OP17-055", "op17")])
    assert (s.esito, s.carta_id) == (UNICA, 80)


def test_doppioni_di_cardtrader_contano_come_una_stampa():
    stampe = [
        Stampa(90, "OP05-119", "op05", "Secret Rare", "Secret Rare"),
        Stampa(91, "OP05-119", "op11", "Special Rare ", "Special Rare"),
        Stampa(92, "OP05-119", "op11", "Special Rare", "Special Rare", prezzi={"en": 300.0}),
    ]
    s = scegli("Luffy op05-119 SP", 280.0, stampe)
    assert (s.esito, s.carta_id) == (INDIZI, 92)  # quella con i prezzi


def test_set_citato_per_nome():
    stampe = [
        Stampa(100, "ST03-009", "st03", "Foil Super Rare", "Super Rare"),
        Stampa(101, "ST03-009p", "st03", "Super Pre-Release Stamp", "Super Rare"),
        Stampa(
            102,
            "ST03-009",
            "op03",
            "WANTED | Alternate Art",
            "Alternate Art",
            set_nome="OP-03: Pillars of Strength",
        ),
    ]
    s = scegli("One Piece Card Game- Pillars Of Strength- Doflamingo ST03-009", 100.0, stampe)
    assert (s.esito, s.carta_id) == (INDIZI, 102)
    # e senza nome del set si va sulla base, non sul timbro Pre-Release
    assert scegli("Doflamingo ST03-009", 1.0, stampe).carta_id == 100


def test_codice_non_nel_database():
    assert scegli_stampa("Zoro op01-025", "OP01-025", 3.0, None, []).esito == SENZA_CARTA


# ---- Promo: "promo" da solo non basta (caso vero: Usopp OP10-042) ----

USOPP = [
    Stampa(170, "OP10-042", "op10", None, "Leader", prezzi={"ja": 0.29}),
    Stampa(171, "OP10-042a", "op10", "Alternate Art", "Alternate Art", {"ja": 18.76}),
    Stampa(
        172,
        "OP10-042",
        "op-pcc",
        "One Piece Base Shop | Limited Card Collection Vol.1",
        "Promo",
        {"ja": 14.2},
    ),
    Stampa(173, "OP10-042", "promo", "Playmat Limited Edition Vol.3", "Leader", {"en": 125.63}),
    Stampa(174, "OP10-042", "op-chp", "Flame-Flame Fruit Coliseum Promo", "Special Rare"),
    Stampa(175, "OP10-042", "jp-promo", "For Asia Stamp", "Special Rare"),
]


@pytest.mark.parametrize(
    "titolo",
    ["Card one piece OP10-042 God ussop leader promo jp", "Usopp op10-042 promo"],
)
def test_promo_generico_con_piu_promo_resta_incerto(titolo):
    s = scegli(titolo, 44.9, USOPP)
    assert (s.esito, s.carta_id) == (AMBIGUO, None)


@pytest.mark.parametrize(
    "titolo",
    [
        "Usopp [Base Shop] OP10-042 One Piece Japanese Promo",
        "Usopp op10-042 base shop",
        "Usopp OP10-042 Leader Promo One Piece Base Shop Limited Vol.1",
    ],
)
def test_base_shop_scritto_nel_titolo(titolo):
    s = scegli(titolo, 20.0, USOPP)
    assert (s.esito, s.carta_id) == (INDIZI, 172)


def test_promo_generico_con_una_sola_promo_basta():
    stampe = [
        Stampa(180, "OP13-057", "op13", None, "Rare", prezzi={"fr": 0.3}),
        Stampa(181, "OP13-057", "promo", "Treasure Campaign Pack", "Promo", {"fr": 4.0}),
    ]
    assert scegli("Je ne suis pas né homme op13-057 fr promo", 5.0, stampe).carta_id == 181


# ---- OP13-118 (29/10/2026): una promo con prezzi solo in altre lingue non blocca la deduzione ----

LUFFY_OP13 = [
    Stampa(
        57, "OP13-118", "op13", "3rd Anniversary Set", "Promo", prezzi={"zh": 88.64, "en": 195.64}
    ),
    Stampa(1117, "OP13-118", "op-chp", "Championship 25-26", "Promo"),
    Stampa(
        4419,
        "OP13-118a",
        "op13",
        "Secret Rare | Alternate Art",
        "Secret Rare",
        prezzi={"zh": 107.73, "fr": 100.64, "ja": 56.26, "en": 80.64},
    ),
    Stampa(
        4428,
        "OP13-118",
        "op13",
        "Secret Rare",
        "Secret Rare",
        prezzi={"zh": 18.37, "ja": 10.12, "en": 25.56},
    ),
]


def test_alternate_art_giapponese_senza_indizi_non_e_bloccata_da_una_promo_senza_prezzo_ja():
    # "sec Jap" a 69,99 €: la base JP costa 10 €, l'Alternate Art JP 56 €. La 3rd Anniversary ha
    # solo prezzi EN e ZH e non è un'alternativa per un annuncio giapponese
    s = scegli_stampa("Monkey D Luffy Op13-118 sec Jap", "OP13-118", 69.99, "ja", LUFFY_OP13)

    assert (s.esito, s.carta_id) == (DEDOTTA, 4419)


def test_la_base_a_un_prezzo_da_base_resta_presunta():
    s = scegli_stampa("Monkey D Luffy Op13-118 sec Jap", "OP13-118", 12.0, "ja", LUFFY_OP13)

    assert (s.esito, s.carta_id) == (PRESUNTA, 4428)


def test_senza_lingua_la_promo_con_prezzi_vicini_blocca_ancora():
    # Senza lingua si confrontano tutte le lingue: la promo a 88 € resta una candidata
    s = scegli_stampa("Monkey D Luffy Op13-118 sec", "OP13-118", 85.0, None, LUFFY_OP13)

    assert s.esito == PREZZO_ANOMALO
