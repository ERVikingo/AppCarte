from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.portafoglio.calcolo import (
    AVVISO_CONDIZIONE_IPOTIZZATA,
    AVVISO_POCHE_OFFERTE,
    AVVISO_PREZZO_DATATO,
    AVVISO_SENZA_PREZZO,
    PosizioneAperta,
    PrezzoRiferimento,
    VenditaFatta,
    affidabilita,
    calcola_riepilogo,
    costo_residuo,
    esito_vendita,
    percentuale,
    totale_realizzato,
)

OGGI = date(2026, 10, 28)


def D(valore: str) -> Decimal:
    return Decimal(valore)


def posizione(
    id=1,
    carta_id=1,
    quantita=2,
    vendute=0,
    lingua="en",
    condizione="NM",
    costo="10.00",
    spese="3.50",
    codice="OP01-051",
    nome="Kid",
) -> PosizioneAperta:
    return PosizioneAperta(
        id=id,
        carta_id=carta_id,
        codice=codice,
        nome=nome,
        quantita=quantita,
        vendute=vendute,
        lingua=lingua,
        condizione=condizione,
        costo_unitario=D(costo),
        spese=D(spese),
    )


def prezzo(mediana="15.00", n=20, data=OGGI) -> PrezzoRiferimento:
    return PrezzoRiferimento(mediana=D(mediana), n_offerte=n, data=data)


# ---- Costo ----


def test_costo_con_spese_su_tutte_le_copie():
    # 2 copie x 10,00 + 3,50 di spese = 23,50
    assert costo_residuo(posizione()) == D("23.50")


def test_le_spese_si_dividono_in_proporzione_alle_copie_rimaste():
    # 4 copie, 1 venduta: restano 3. Costo 3 x 10 = 30, spese 8 x 3/4 = 6 -> 36,00
    p = posizione(quantita=4, vendute=1, spese="8.00")
    assert costo_residuo(p) == D("36.00")


def test_una_posizione_venduta_del_tutto_non_ha_costo():
    assert costo_residuo(posizione(quantita=2, vendute=2)) == D("0")


def test_copie_non_va_sotto_zero():
    assert posizione(quantita=2, vendute=5).copie == 0


# ---- Valore e profitto ----


def test_valore_e_profitto_latente_semplici():
    r = calcola_riepilogo([posizione()], {(1, "en", "NM"): prezzo("15.00")})
    riga = r.righe[0]
    assert riga.valore == D("30.00")  # 2 x 15
    assert riga.profitto == D("6.50")  # 30 - 23,50
    assert riga.profitto_percentuale == D("27.7")  # 6,50 / 23,50
    assert (r.costo_totale, r.valore_totale, r.profitto_latente) == (
        D("23.50"),
        D("30.00"),
        D("6.50"),
    )
    assert r.profitto_latente_percentuale == D("27.7")


def test_una_perdita_ha_il_segno_meno():
    r = calcola_riepilogo([posizione()], {(1, "en", "NM"): prezzo("5.00")})
    assert r.profitto_latente == D("-13.50")  # 10 - 23,50
    assert r.profitto_latente_percentuale == D("-57.4")


def test_vale_solo_per_le_copie_rimaste():
    p = posizione(quantita=4, vendute=1, spese="8.00")  # costo 36,00, 3 copie
    r = calcola_riepilogo([p], {(1, "en", "NM"): prezzo("20.00")})
    assert r.righe[0].copie == 3
    assert r.valore_totale == D("60.00")
    assert r.profitto_latente == D("24.00")
    assert r.n_copie == 3


def test_le_posizioni_vendute_del_tutto_sono_escluse():
    r = calcola_riepilogo(
        [posizione(id=1, quantita=2, vendute=2), posizione(id=2, carta_id=2)],
        {(1, "en", "NM"): prezzo(), (2, "en", "NM"): prezzo()},
    )
    assert [riga.posizione_id for riga in r.righe] == [2]
    assert r.n_posizioni == 1


def test_il_prezzo_dipende_da_lingua_e_condizione():
    prezzi = {
        (1, "en", "NM"): prezzo("15.00"),
        (1, "ja", "NM"): prezzo("4.00"),
        (1, "en", "EX"): prezzo("9.00"),
    }
    r = calcola_riepilogo(
        [
            posizione(id=1, lingua="en", condizione="NM", quantita=1, spese="0"),
            posizione(id=2, lingua="ja", condizione="NM", quantita=1, spese="0"),
            posizione(id=3, lingua="en", condizione="EX", quantita=1, spese="0"),
        ],
        prezzi,
    )
    valori = {riga.posizione_id: riga.valore for riga in r.righe}
    assert valori == {1: D("15.00"), 2: D("4.00"), 3: D("9.00")}


# ---- Quello che non si sa ----


def test_senza_prezzo_la_posizione_resta_fuori_dal_valore_e_dal_confronto():
    r = calcola_riepilogo(
        [posizione(id=1), posizione(id=2, carta_id=2, quantita=1, costo="100.00", spese="0")],
        {(1, "en", "NM"): prezzo("15.00")},
    )
    assert r.n_senza_prezzo == 1
    assert r.costo_totale == D("123.50")  # 23,50 + 100
    assert r.costo_valutato == D("23.50")
    assert r.costo_senza_prezzo == D("100.00")
    assert r.valore_totale == D("30.00")
    # Il profitto confronta il valore con il costo delle sole posizioni valutate:
    # non diventa -93,50 solo perché una carta non ha prezzo
    assert r.profitto_latente == D("6.50")
    senza = next(riga for riga in r.righe if riga.posizione_id == 2)
    assert senza.valore is None and AVVISO_SENZA_PREZZO in senza.avvisi


def test_non_si_usa_il_prezzo_di_un_altra_condizione():
    r = calcola_riepilogo([posizione(condizione="EX")], {(1, "en", "NM"): prezzo()})
    assert r.righe[0].valore is None
    assert AVVISO_SENZA_PREZZO in r.righe[0].avvisi


def test_senza_condizione_si_usa_near_mint_e_lo_si_segnala():
    r = calcola_riepilogo([posizione(condizione=None)], {(1, "en", "NM"): prezzo("15.00")})
    riga = r.righe[0]
    assert riga.condizione is None and riga.condizione_usata == "NM"
    assert riga.valore == D("30.00")
    assert AVVISO_CONDIZIONE_IPOTIZZATA in riga.avvisi


def test_poche_offerte_sono_segnalate():
    r = calcola_riepilogo([posizione()], {(1, "en", "NM"): prezzo(n=2)})
    assert r.righe[0].affidabilita == "bassa"
    assert AVVISO_POCHE_OFFERTE in r.righe[0].avvisi
    sicuro = calcola_riepilogo([posizione()], {(1, "en", "NM"): prezzo(n=50)})
    assert sicuro.righe[0].affidabilita == "alta" and not sicuro.righe[0].avvisi


@pytest.mark.parametrize(
    ("offerte", "livello"),
    [(1, "bassa"), (2, "bassa"), (3, "media"), (9, "media"), (10, "alta"), (500, "alta")],
)
def test_livelli_di_affidabilita(offerte, livello):
    assert affidabilita(offerte) == livello


def test_un_prezzo_vecchio_rispetto_agli_altri_e_segnalato():
    prezzi = {
        (1, "en", "NM"): prezzo(data=OGGI),
        (2, "en", "NM"): prezzo(data=OGGI - timedelta(days=10)),
    }
    r = calcola_riepilogo([posizione(id=1), posizione(id=2, carta_id=2)], prezzi)
    avvisi = {riga.posizione_id: riga.avvisi for riga in r.righe}
    assert AVVISO_PREZZO_DATATO not in avvisi[1]
    assert AVVISO_PREZZO_DATATO in avvisi[2]
    assert r.data_prezzo_piu_recente == OGGI


# ---- Al netto delle commissioni ----


def test_valore_e_profitto_al_netto_delle_commissioni():
    r = calcola_riepilogo([posizione()], {(1, "en", "NM"): prezzo("15.00")}, commissione=D("0.10"))
    assert r.valore_netto == D("27.00")  # 30 - 10%
    assert r.profitto_latente_netto == D("3.50")  # 27 - 23,50
    assert r.profitto_latente_netto_percentuale == D("14.9")


def test_senza_commissione_il_netto_e_uguale_al_lordo():
    r = calcola_riepilogo([posizione()], {(1, "en", "NM"): prezzo()}, commissione=D("0"))
    assert r.valore_netto == r.valore_totale
    assert r.profitto_latente_netto == r.profitto_latente


def test_la_commissione_puo_trasformare_un_guadagno_in_perdita():
    r = calcola_riepilogo([posizione()], {(1, "en", "NM"): prezzo("12.00")}, commissione=D("0.13"))
    assert r.profitto_latente == D("0.50")  # lordo: 24 - 23,50
    assert r.profitto_latente_netto < 0  # netto: 20,88 - 23,50


# ---- Casi limite ----


def test_portafoglio_vuoto():
    r = calcola_riepilogo([], {})
    assert (r.n_posizioni, r.n_copie, r.valore_totale, r.costo_totale) == (0, 0, D("0"), D("0"))
    assert r.profitto_latente_percentuale is None and r.righe == []


def test_acquisto_gratuito_non_da_una_percentuale():
    r = calcola_riepilogo([posizione(costo="0", spese="0")], {(1, "en", "NM"): prezzo("15.00")})
    assert r.profitto_latente == D("30.00")
    assert r.profitto_latente_percentuale is None  # non si divide per zero


def test_percentuale_con_base_zero():
    assert percentuale(D("5"), D("0")) is None


def test_ordine_delle_righe_per_valore_poi_senza_prezzo():
    prezzi = {(1, "en", "NM"): prezzo("5.00"), (2, "en", "NM"): prezzo("50.00")}
    r = calcola_riepilogo(
        [posizione(id=1), posizione(id=2, carta_id=2), posizione(id=3, carta_id=3)], prezzi
    )
    assert [riga.posizione_id for riga in r.righe] == [2, 1, 3]


def test_arrotondamento_al_centesimo():
    # 3 copie a 0,335 di mediana = 1,005 -> 1,00 (arrotondamento al pari)
    r = calcola_riepilogo(
        [posizione(quantita=3, costo="0", spese="0")], {(1, "en", "NM"): prezzo("0.335")}
    )
    assert r.valore_totale == D("1.00")


# ---- Profitto realizzato ----


def vendita(
    quantita=2, prezzo="20.00", spese="3.00", acquistate=4, costo="10.00", spese_acq="8.00"
):
    return VenditaFatta(
        id=1,
        quantita=quantita,
        prezzo_unitario=D(prezzo),
        spese=D(spese),
        quantita_acquistata=acquistate,
        costo_unitario=D(costo),
        spese_acquisto=D(spese_acq),
    )


def test_profitto_realizzato():
    e = esito_vendita(vendita())
    assert (e.ricavo, e.costo, e.profitto) == (D("40.00"), D("24.00"), D("13.00"))
    assert e.profitto_percentuale == D("54.2")


def test_vendita_in_perdita():
    assert esito_vendita(vendita(prezzo="5.00", spese="0")).profitto == D("-14.00")


def test_realizzato_e_latente_si_dividono_le_spese_dell_acquisto():
    # 4 copie: 2 vendute (costo 24,00) + 2 rimaste (costo 24,00) = costo dell'acquisto, 48,00
    rimaste = costo_residuo(posizione(quantita=4, vendute=2, spese="8.00"))
    assert esito_vendita(vendita()).costo + rimaste == D("48.00")


def test_totale_realizzato():
    a, b = esito_vendita(vendita()), esito_vendita(vendita(prezzo="5.00", spese="0"))
    t = totale_realizzato([(2, a), (2, b)])
    assert (t.n_vendite, t.n_copie) == (2, 4)
    assert (t.ricavo, t.spese, t.costo) == (D("50.00"), D("3.00"), D("48.00"))
    assert t.profitto == D("-1.00")


def test_totale_realizzato_senza_vendite():
    t = totale_realizzato([])
    assert t.profitto == 0 and t.profitto_percentuale is None
