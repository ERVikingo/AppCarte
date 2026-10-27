from datetime import date
from decimal import Decimal

import pytest

from app.prezzi.ricavo import (
    CANALI,
    GRADATA,
    SIGILLATO,
    SPEDIZIONI,
    ErroreRicavo,
    ricavo_netto,
    ricavo_netto_stima,
)
from app.prezzi.stima import Offerta, stima_prezzo

GRATIS = {"spedizione_a_carico_venditore": True}


def test_su_vinted_e_su_ebay_privati_il_venditore_incassa_tutto():
    # Le pagine ufficiali (27/10/2026): nessuna commissione per chi vende
    for canale in ("vinted_it", "ebay_it"):
        r = ricavo_netto(Decimal("100"), canale=canale)
        assert (r.commissione, r.spedizione, r.netto) == (Decimal("0.00"),) * 2 + (
            Decimal("100.00"),
        )
        assert r.tariffe_verificate is True


def test_cardtrader_trattiene_una_percentuale():
    diretta = ricavo_netto(Decimal("100"), canale="cardtrader")
    zero = ricavo_netto(Decimal("100"), canale="cardtrader_zero")
    assert diretta.commissione == Decimal("5.30") and diretta.netto == Decimal("94.70")
    assert zero.commissione == Decimal("7.30") and zero.netto == Decimal("92.70")
    assert diretta.tariffe_verificate is False  # pagina ufficiale non letta: da ricontrollare


def test_ogni_canale_ha_la_fonte_tranne_di_persona():
    for chiave, canale in CANALI.items():
        assert canale.fonte.startswith("https://") or chiave == "di_persona"


def test_la_spedizione_si_toglie_solo_se_la_paga_il_venditore():
    pagata_da_chi_compra = ricavo_netto(Decimal("50"), canale="vinted_it")
    gratis = ricavo_netto(Decimal("50"), canale="vinted_it", **GRATIS)
    assert pagata_da_chi_compra.spedizione == Decimal("0.00")
    assert gratis.spedizione == SPEDIZIONI["carta_singola"]
    assert gratis.netto == Decimal("47.50")


def test_di_persona_non_ha_mai_spedizione():
    r = ricavo_netto(Decimal("20"), canale="di_persona", **GRATIS)
    assert (r.commissione, r.spedizione, r.netto) == (Decimal("0.00"),) * 2 + (Decimal("20.00"),)


def test_spedizione_diversa_per_tipo_di_prodotto():
    carta = ricavo_netto(Decimal("50"), canale="vinted_it", **GRATIS)
    slab = ricavo_netto(Decimal("50"), canale="vinted_it", tipo_prodotto=GRADATA, **GRATIS)
    box = ricavo_netto(Decimal("50"), canale="vinted_it", tipo_prodotto=SIGILLATO, **GRATIS)
    assert carta.netto > slab.netto > box.netto
    assert box.spedizione == SPEDIZIONI[SIGILLATO]


def test_piu_carte_nello_stesso_ordine_dividono_la_spedizione():
    sola = ricavo_netto(Decimal("5"), canale="cardtrader", **GRATIS)
    insieme = ricavo_netto(Decimal("5"), canale="cardtrader", carte_per_spedizione=10, **GRATIS)
    assert insieme.spedizione == Decimal("0.25")
    assert insieme.netto > sola.netto
    # 5 - 5*5,3% - 2,50/10 = 4,485
    assert insieme.netto == Decimal("4.48")


def test_una_carta_da_pochi_centesimi_spedita_da_sola_va_in_perdita():
    r = ricavo_netto(Decimal("0.30"), canale="vinted_it", **GRATIS)
    assert r.netto < 0
    assert r.conviene is False
    assert r.trattenuta_percentuale > 1


def test_trattenuta_percentuale():
    r = ricavo_netto(Decimal("100"), canale="cardtrader")
    assert r.trattenuta_percentuale == pytest.approx(0.053)
    assert ricavo_netto(Decimal("0"), canale="vinted_it").trattenuta_percentuale == 0.0


def test_prezzo_zero_ammesso_ma_non_negativo():
    assert ricavo_netto(Decimal("0")).conviene is False
    with pytest.raises(ErroreRicavo):
        ricavo_netto(Decimal("-1"))


@pytest.mark.parametrize(
    "extra",
    [{"canale": "amazon"}, {"tipo_prodotto": "peluche"}, {"carte_per_spedizione": 0}],
)
def test_valori_sconosciuti_rifiutati(extra):
    with pytest.raises(ErroreRicavo):
        ricavo_netto(Decimal("10"), **extra)


def test_il_netto_non_supera_mai_il_lordo_e_cresce_col_prezzo():
    netti = [ricavo_netto(Decimal(p), canale="cardtrader").netto for p in range(1, 200, 7)]
    assert netti == sorted(netti)
    assert all(ricavo_netto(Decimal(p), **GRATIS).netto <= Decimal(p) for p in range(0, 200, 13))


def test_netto_di_una_stima_con_la_fascia():
    oggi = date(2026, 10, 27)
    cose = [Offerta(prezzo=Decimal(p), data=oggi) for p in ("90", "95", "100", "105", "110")]
    stima = stima_prezzo(cose, oggi)
    r = ricavo_netto_stima(stima, canale="cardtrader")
    assert r.stima.lordo == stima.valore == Decimal("100.00")
    assert r.fascia_min.netto <= r.stima.netto <= r.fascia_max.netto
    assert r.fascia_min.lordo == stima.fascia_min
    assert r.stima.netto == Decimal("94.70")
    con_spedizione = ricavo_netto_stima(stima, canale="cardtrader", **GRATIS)
    assert con_spedizione.stima.netto == Decimal("92.20")


def test_senza_stima_nessun_netto():
    assert ricavo_netto_stima(stima_prezzo([], date(2026, 10, 27))) is None
