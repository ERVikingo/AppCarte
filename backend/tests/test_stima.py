from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.prezzi.stima import (
    OUTLIER,
    PREZZO_NON_VALIDO,
    STATO_VENDUTO,
    Offerta,
    PesiStima,
    costo_totale,
    mediana_pesata,
    peso_offerta,
    stima_prezzo,
)

OGGI = date(2026, 10, 27)

# Pesi che tolgono ogni preferenza: servono a isolare una regola per volta
PARI = PesiStima(
    peso_venduto=1.0, peso_in_vendita=1.0, moltiplicatore_italia=1.0, emivita_giorni=1e12
)


def offerte(*prezzi: str, **extra) -> list[Offerta]:
    return [Offerta(prezzo=Decimal(p), **extra) for p in prezzi]


def test_mediana_pesata_con_pesi_uguali_e_la_mediana_normale():
    assert mediana_pesata([(1, 1), (5, 1), (9, 1)]) == 5
    assert mediana_pesata([(1, 1), (5, 1), (9, 1), (11, 1)]) == 7  # media dei due centrali


def test_mediana_pesata_segue_i_pesi():
    # Il 9 pesa più di tutti gli altri insieme: vince lui
    assert mediana_pesata([(1, 1), (5, 1), (9, 10)]) == 9
    assert mediana_pesata([(9, 10), (1, 1), (5, 1)]) == 9  # l'ordine in ingresso non conta


def test_senza_offerte_non_c_e_stima():
    stima = stima_prezzo([], OGGI)
    assert stima.valore is None
    assert stima.n_usate == 0 and stima.n_offerte == 0


def test_una_sola_offerta():
    stima = stima_prezzo(offerte("4.50"), OGGI, pesi=PARI)
    assert stima.valore == Decimal("4.50")
    assert stima.minimo == stima.massimo == Decimal("4.50")


def test_la_spedizione_si_somma_al_prezzo():
    offerta = Offerta(prezzo=Decimal("2.00"), spedizione=Decimal("1.50"))
    assert costo_totale(offerta) == Decimal("3.50")
    assert costo_totale(Offerta(prezzo=Decimal("2.00"))) == Decimal("2.00")
    # Stessa carta: un annuncio a 5 con spedizione gratis costa meno di uno a 3 + 3
    stima = stima_prezzo(
        [
            Offerta(prezzo=Decimal("5.00"), spedizione=Decimal("0")),
            Offerta(prezzo=Decimal("3.00"), spedizione=Decimal("3.00")),
            Offerta(prezzo=Decimal("5.50")),
        ],
        OGGI,
        pesi=PARI,
    )
    assert stima.valore == Decimal("5.50")


def test_prezzi_zero_o_negativi_scartati():
    stima = stima_prezzo(offerte("0", "-1", "2.00", "2.20", "2.40"), OGGI, pesi=PARI)
    assert stima.scartate == {PREZZO_NON_VALIDO: 2}
    assert stima.valore == Decimal("2.20")
    assert stima.n_offerte == 5 and stima.n_usate == 3


def test_solo_offerte_non_valide():
    stima = stima_prezzo(offerte("0", "-3"), OGGI)
    assert stima.valore is None
    assert stima.scartate == {PREZZO_NON_VALIDO: 2}


def test_outlier_in_alto_scartato():
    # Un annuncio a 90 € per una carta da 1 €: probabile altra stampa o errore
    stima = stima_prezzo(offerte("1.00", "1.10", "1.05", "1.20", "0.95", "90"), OGGI, pesi=PARI)
    assert stima.scartate == {OUTLIER: 1}
    assert stima.massimo == Decimal("1.20")
    assert stima.valore == Decimal("1.05")


def test_outlier_in_basso_scartato():
    stima = stima_prezzo(offerte("10", "11", "10.50", "9.80", "10.20", "0.30"), OGGI, pesi=PARI)
    assert stima.scartate == {OUTLIER: 1}
    assert stima.minimo == Decimal("9.80")


def test_prezzi_quasi_uguali_non_vengono_scartati():
    # Dispersione quasi nulla: una differenza di pochi centesimi non è un outlier
    stima = stima_prezzo(offerte("2.00", "2.00", "2.00", "2.01", "2.02"), OGGI, pesi=PARI)
    assert stima.scartate == {}
    assert stima.n_usate == 5


def test_con_poche_offerte_non_si_cercano_outlier():
    stima = stima_prezzo(offerte("1.00", "1.10", "90"), OGGI, pesi=PARI)
    assert stima.scartate == {}
    assert stima.n_usate == 3


def test_le_vendite_concluse_pesano_piu_degli_annunci():
    cose = [
        Offerta(prezzo=Decimal("10"), stato=STATO_VENDUTO, data=OGGI),
        Offerta(prezzo=Decimal("12"), data=OGGI),
        Offerta(prezzo=Decimal("12.50"), data=OGGI),
    ]
    # Senza preferenze vince la mediana degli annunci (12); con il peso 3 per le vendite, il 10
    assert stima_prezzo(cose, OGGI, pesi=PARI).valore == Decimal("12.00")
    assert stima_prezzo(cose, OGGI).valore == Decimal("10.00")


def test_le_offerte_italiane_pesano_di_piu():
    cose = [
        Offerta(prezzo=Decimal("8"), italiana=True, data=OGGI),
        Offerta(prezzo=Decimal("10"), data=OGGI),
        Offerta(prezzo=Decimal("10.50"), data=OGGI),
    ]
    assert stima_prezzo(cose, OGGI, pesi=PARI).valore == Decimal("10.00")
    pesi = PesiStima(moltiplicatore_italia=3.0)
    assert stima_prezzo(cose, OGGI, pesi=pesi).valore == Decimal("8.00")


def test_le_offerte_recenti_pesano_piu_delle_vecchie():
    vecchie = [Offerta(prezzo=Decimal("20"), data=OGGI - timedelta(days=90)) for _ in range(2)]
    recenti = [Offerta(prezzo=Decimal("10"), data=OGGI) for _ in range(2)]
    assert peso_offerta(vecchie[0], OGGI) < peso_offerta(recenti[0], OGGI) / 4
    # Se contassero uguale la mediana sarebbe a metà (15); le vecchie pesano poco
    assert stima_prezzo([*vecchie, *recenti], OGGI, pesi=PARI).valore == Decimal("15.00")
    assert stima_prezzo([*vecchie, *recenti], OGGI).valore == Decimal("10.00")


def test_il_peso_dimezza_ogni_emivita():
    una = Offerta(prezzo=Decimal("1"), data=OGGI)
    vecchia = Offerta(prezzo=Decimal("1"), data=OGGI - timedelta(days=30))
    assert peso_offerta(vecchia, OGGI) == pytest.approx(peso_offerta(una, OGGI) / 2)


def test_offerta_senza_data_pesa_come_una_di_eta_media():
    senza = Offerta(prezzo=Decimal("1"))
    trenta_giorni = Offerta(prezzo=Decimal("1"), data=OGGI - timedelta(days=30))
    assert peso_offerta(senza, OGGI) == pytest.approx(peso_offerta(trenta_giorni, OGGI))


def test_una_data_nel_futuro_non_pesa_piu_di_oggi():
    futura = Offerta(prezzo=Decimal("1"), data=OGGI + timedelta(days=5))
    assert peso_offerta(futura, OGGI) == peso_offerta(Offerta(prezzo=Decimal("1"), data=OGGI), OGGI)


def test_la_stima_e_ripetibile_e_non_dipende_dall_ordine():
    cose = [
        Offerta(prezzo=Decimal(p), stato=s, italiana=i, data=OGGI - timedelta(days=g))
        for p, s, i, g in [
            ("1.00", STATO_VENDUTO, True, 3),
            ("1.20", "in_vendita", False, 10),
            ("0.90", STATO_VENDUTO, False, 40),
            ("1.10", "in_vendita", True, 1),
            ("1.30", "in_vendita", False, 0),
            ("1.05", STATO_VENDUTO, True, 20),
        ]
    ]
    prima = stima_prezzo(cose, OGGI)
    assert stima_prezzo(cose, OGGI) == prima
    assert stima_prezzo(list(reversed(cose)), OGGI).valore == prima.valore


def test_resoconto_di_quante_offerte_hanno_contato():
    cose = [
        Offerta(prezzo=Decimal("1.00"), stato=STATO_VENDUTO, italiana=True, data=OGGI),
        Offerta(prezzo=Decimal("1.10"), italiana=True, data=OGGI),
        Offerta(prezzo=Decimal("1.20"), data=OGGI),
    ]
    stima = stima_prezzo(cose, OGGI)
    assert (stima.n_usate, stima.n_vendute, stima.n_italiane) == (3, 1, 2)


def test_confronto_con_il_riferimento():
    stima = stima_prezzo(
        offerte("1.10", "1.20", "1.30"), OGGI, riferimento=Decimal("1.00"), pesi=PARI
    )
    assert stima.valore == Decimal("1.20")
    assert stima.scostamento_riferimento == pytest.approx(0.20)
    assert stima.divergente is False


def test_stima_molto_lontana_dal_riferimento_e_segnalata():
    stima = stima_prezzo(
        offerte("3.00", "3.10", "3.20"), OGGI, riferimento=Decimal("1.00"), pesi=PARI
    )
    assert stima.divergente is True
    assert stima.scostamento_riferimento == pytest.approx(2.10)


def test_senza_riferimento_nessun_confronto():
    stima = stima_prezzo(offerte("1", "2", "3"), OGGI)
    assert stima.scostamento_riferimento is None and stima.divergente is False
    stima = stima_prezzo(offerte("1", "2", "3"), OGGI, riferimento=Decimal("0"))
    assert stima.scostamento_riferimento is None


def test_il_risultato_e_in_centesimi():
    stima = stima_prezzo(offerte("1.006", "1.007", "1.008"), OGGI, pesi=PARI)
    assert stima.valore == Decimal("1.01")


# --- Fascia e livello di confidenza ---------------------------------------------------------


def recenti(*prezzi: str, **extra) -> list[Offerta]:
    return [Offerta(prezzo=Decimal(p), data=OGGI, **extra) for p in prezzi]


def test_la_fascia_contiene_sempre_la_stima():
    stima = stima_prezzo(offerte("90", "95", "100", "105", "110"), OGGI, pesi=PARI)
    assert stima.valore == Decimal("100.00")
    assert (stima.fascia_min, stima.fascia_max) == (Decimal("95.00"), Decimal("105.00"))
    for prezzi in (["1", "9"], ["1", "2", "9", "11"], ["5"], ["3", "3", "3"]):
        s = stima_prezzo(offerte(*prezzi), OGGI, pesi=PARI)
        assert s.fascia_min <= s.valore <= s.fascia_max


def test_la_fascia_non_esce_da_minimo_e_massimo():
    stima = stima_prezzo(offerte("2.00", "2.20", "2.40", "2.60"), OGGI, pesi=PARI)
    assert stima.minimo <= stima.fascia_min <= stima.valore <= stima.fascia_max <= stima.massimo


def test_il_quantile_pesato():
    from app.prezzi.stima import quantile_pesato

    dati = [(1, 1.0), (2, 1.0), (3, 1.0), (4, 1.0)]
    assert quantile_pesato(dati, 0.25) == 1
    assert quantile_pesato(dati, 0.75) == 3
    assert quantile_pesato(dati, 1.0) == 4
    assert quantile_pesato([(1, 1.0), (9, 10.0)], 0.25) == 9  # il 9 pesa molto di più


def test_confidenza_alta_con_molte_vendite_recenti_e_prezzi_concordi():
    cose = recenti("10.00", "10.10", "9.90", "10.05", "9.95", "10.00", "10.10", "9.90")
    cose += recenti("10.00", "10.20", "9.80", stato=STATO_VENDUTO)
    stima = stima_prezzo(cose, OGGI)
    assert stima.confidenza == "alta"
    assert "affidabile" in stima.messaggio and "11 offerte" in stima.messaggio


def test_confidenza_bassa_con_poche_offerte():
    stima = stima_prezzo(recenti("10.00", "10.10"), OGGI)
    assert stima.confidenza == "bassa"
    assert "Pochi dati (2 offerte)" in stima.messaggio
    assert stima_prezzo(recenti("10.00"), OGGI).messaggio.startswith("Pochi dati (1 offerta)")


def test_confidenza_bassa_anche_se_i_pochi_prezzi_sono_identici():
    assert stima_prezzo(recenti("5", "5"), OGGI).confidenza == "bassa"


def test_prezzi_molto_sparsi_abbassano_la_confidenza_e_lo_dicono():
    stima = stima_prezzo(recenti("1", "2", "4", "8", "16", "3", "6", "12"), OGGI, pesi=PARI)
    assert stima.confidenza == "bassa"
    assert "sparsi" in stima.messaggio


def test_offerte_vecchie_abbassano_la_confidenza():
    vecchie = [
        Offerta(prezzo=Decimal(p), data=OGGI - timedelta(days=200))
        for p in ("10.00", "10.10", "9.90", "10.05", "9.95", "10.00", "10.10", "9.90")
    ]
    assert stima_prezzo(vecchie, OGGI).confidenza != "alta"
    senza_data = offerte("10.00", "10.10", "9.90", "10.05", "9.95", "10.00", "10.10", "9.90")
    assert stima_prezzo(senza_data, OGGI).confidenza != "alta"


def test_solo_annunci_lo_dice_il_messaggio():
    stima = stima_prezzo(recenti("10", "10.1", "9.9", "10", "10.2"), OGGI)
    assert "solo su annunci" in stima.messaggio
    con_vendita = recenti("10", "10.1", "9.9", "10") + recenti("10.2", stato=STATO_VENDUTO)
    assert "solo su annunci" not in stima_prezzo(con_vendita, OGGI).messaggio


def test_le_vendite_valgono_doppio_nel_campione():
    # 6 annunci = campione 6 (sufficiente); 6 vendite = campione 12 (buono)
    annunci = recenti(*["10.00", "10.05", "9.95", "10.00", "10.05", "9.95"])
    vendite = recenti(*["10.00", "10.05", "9.95", "10.00", "10.05", "9.95"], stato=STATO_VENDUTO)
    assert stima_prezzo(annunci, OGGI).confidenza == "media"
    assert stima_prezzo(vendite, OGGI).confidenza == "alta"


def test_riferimento_divergente_toglie_la_fascia_alta():
    vendite = recenti("10.00", "10.05", "9.95", "10.00", "10.05", "9.95", stato=STATO_VENDUTO)
    normale = stima_prezzo(vendite, OGGI, riferimento=Decimal("10.00"))
    lontano = stima_prezzo(vendite, OGGI, riferimento=Decimal("2.00"))
    assert (normale.confidenza, lontano.confidenza) == ("alta", "media")
    assert "riferimento" in lontano.messaggio


def test_senza_offerte_nessuna_fascia_ne_livello():
    stima = stima_prezzo([], OGGI)
    assert stima.fascia_min is stima.fascia_max is stima.confidenza is None
    assert stima.messaggio == "Nessuna offerta utilizzabile: stima non disponibile."


def test_ogni_stima_con_valore_ha_fascia_livello_e_messaggio():
    for prezzi in (["3"], ["1", "50"], ["2", "2", "2", "2", "2", "2"]):
        s = stima_prezzo(recenti(*prezzi), OGGI)
        assert s.fascia_min is not None and s.fascia_max is not None
        assert s.confidenza in ("alta", "media", "bassa")
        assert s.messaggio
