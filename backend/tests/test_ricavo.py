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


def test_netto_di_una_carta_su_vinted():
    # 100 € - 10% (10 €) - spedizione di una carta singola
    r = ricavo_netto(Decimal("100"), canale="vinted_it")
    assert r.commissione == Decimal("10.00")
    assert r.spedizione == SPEDIZIONI["carta_singola"]
    assert r.netto == Decimal("87.50")
    assert r.lordo == Decimal("100.00")


def test_la_commissione_fissa_di_ebay_si_somma_alla_percentuale():
    r = ricavo_netto(Decimal("100"), canale="ebay_it")
    assert r.commissione == Decimal("13.35")
    assert r.netto == Decimal("84.15")


def test_di_persona_non_ha_ne_commissioni_ne_spedizione():
    r = ricavo_netto(Decimal("20"), canale="di_persona")
    assert (r.commissione, r.spedizione, r.netto) == (Decimal("0.00"),) * 2 + (Decimal("20.00"),)
    assert r.tariffe_verificate is True


def test_spedizione_diversa_per_tipo_di_prodotto():
    carta = ricavo_netto(Decimal("50"), canale="vinted_it")
    slab = ricavo_netto(Decimal("50"), canale="vinted_it", tipo_prodotto=GRADATA)
    box = ricavo_netto(Decimal("50"), canale="vinted_it", tipo_prodotto=SIGILLATO)
    assert carta.netto > slab.netto > box.netto
    assert box.spedizione == SPEDIZIONI[SIGILLATO]


def test_piu_carte_nello_stesso_ordine_dividono_spedizione_e_costo_fisso():
    sola = ricavo_netto(Decimal("5"), canale="ebay_it")
    insieme = ricavo_netto(Decimal("5"), canale="ebay_it", carte_per_spedizione=10)
    assert insieme.spedizione == Decimal("0.25")
    assert insieme.netto > sola.netto
    # 5 - 5*13% - 0.35/10 - 2.50/10 = 4.065
    assert insieme.netto == Decimal("4.06")


def test_una_carta_da_pochi_centesimi_vendendola_da_sola_va_in_perdita():
    r = ricavo_netto(Decimal("0.30"), canale="vinted_it")
    assert r.netto < 0
    assert r.conviene is False
    assert r.trattenuta_percentuale > 1


def test_trattenuta_percentuale():
    r = ricavo_netto(Decimal("100"), canale="vinted_it")
    assert r.trattenuta_percentuale == pytest.approx(0.125)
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


def test_le_tariffe_da_verificare_sono_segnalate():
    assert not CANALI["ebay_it"].tariffe_verificate
    assert ricavo_netto(Decimal("10"), canale="ebay_it").tariffe_verificate is False


def test_il_netto_non_supera_mai_il_lordo_e_cresce_col_prezzo():
    netti = [ricavo_netto(Decimal(p), canale="vinted_it").netto for p in range(1, 200, 7)]
    assert netti == sorted(netti)
    assert all(ricavo_netto(Decimal(p)).netto <= Decimal(p) for p in range(0, 200, 13))


def test_netto_di_una_stima_con_la_fascia():
    oggi = date(2026, 10, 27)
    cose = [Offerta(prezzo=Decimal(p), data=oggi) for p in ("90", "95", "100", "105", "110")]
    stima = stima_prezzo(cose, oggi)
    r = ricavo_netto_stima(stima, canale="vinted_it")
    assert r.stima.lordo == stima.valore == Decimal("100.00")
    assert r.fascia_min.netto <= r.stima.netto <= r.fascia_max.netto
    assert r.fascia_min.lordo == stima.fascia_min
    assert r.stima.netto == Decimal("87.50")


def test_senza_stima_nessun_netto():
    assert ricavo_netto_stima(stima_prezzo([], date(2026, 10, 27))) is None
