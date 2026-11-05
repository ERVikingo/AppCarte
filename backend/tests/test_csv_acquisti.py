from datetime import date
from decimal import Decimal

import pytest

from app.portafoglio import csv_acquisti
from app.portafoglio.csv_acquisti import ErroreCsv, decodifica, leggi, scrivi

INTESTAZIONE = "codice;lingua;quantita;costo_unitario"


def test_legge_una_riga_completa():
    testo = (
        "carta_id;lingua;condizione;quantita;costo_unitario;spese;data_acquisto;ubicazione;note\n"
        "7;EN;nm;2;10,50;3,5;28/10/2026;Cassaforte;regalo\n"
    )

    righe, errori = leggi(testo)

    assert errori == []
    riga = righe[0]
    assert (riga.numero, riga.carta_id, riga.lingua, riga.condizione) == (2, 7, "en", "NM")
    assert (riga.quantita, riga.costo_unitario, riga.spese) == (2, Decimal("10.50"), Decimal("3.5"))
    assert riga.data_acquisto == date(2026, 10, 28)
    assert (riga.ubicazione, riga.note) == ("Cassaforte", "regalo")


def test_separatore_virgola_e_decimali_con_punto():
    righe, errori = leggi("codice,lingua,quantita,costo_unitario\nOP01-051,en,1,10.50\n")

    assert errori == []
    assert righe[0].codice == "OP01-051" and righe[0].costo_unitario == Decimal("10.50")


def test_la_colonna_foil_e_facoltativa():
    testo = "codice,lingua,quantita,costo_unitario,foil\n124,en,1,1,si\n125,en,1,1,\n"
    righe, errori = leggi(testo)
    assert not errori and [r.foil for r in righe] == [True, False]


@pytest.mark.parametrize(
    ("testo", "atteso"),
    [("1.234,50", "1234.50"), ("1,234.50", "1234.50"), ("€ 12", "12"), ("0,5", "0.5")],
)
def test_numeri_in_vari_formati(testo, atteso):
    righe, errori = leggi(f"{INTESTAZIONE}\nOP01-051;en;1;{testo}\n")

    assert errori == [] and righe[0].costo_unitario == Decimal(atteso)


def test_le_colonne_in_piu_si_ignorano_e_le_intestazioni_sono_libere():
    righe, errori = leggi("Codice;LINGUA;Quantita;Costo_Unitario;nome\nOP01-051;en;1;5;Kid\n")

    assert errori == [] and len(righe) == 1


def test_le_righe_vuote_si_saltano_e_i_numeri_di_riga_sono_quelli_del_file():
    righe, errori = leggi(f"{INTESTAZIONE}\nOP01-051;en;1;5\n;;;\nOP01-052;en;x;5\n")

    assert len(righe) == 1
    assert [(e.riga, "intero" in e.messaggio or "numero" in e.messaggio) for e in errori] == [
        (4, True)
    ]


@pytest.mark.parametrize(
    "riga",
    ["OP01-051;;1;5", "OP01-051;en;;5", "OP01-051;en;1;", "OP01-051;en;1,5;5", "OP01-051;en;1;abc"],
)
def test_righe_con_dati_mancanti_o_sbagliati(riga):
    righe, errori = leggi(f"{INTESTAZIONE}\n{riga}\n")

    assert righe == [] and len(errori) == 1 and errori[0].riga == 2


def test_data_non_valida():
    _, errori = leggi(f"{INTESTAZIONE};data_acquisto\nOP01-051;en;1;5;ieri\n")

    assert "data" in errori[0].messaggio


def test_riga_senza_carta():
    _, errori = leggi("carta_id;codice;lingua;quantita;costo_unitario\n;;en;1;5\n")

    assert "carta_id" in errori[0].messaggio


@pytest.mark.parametrize(
    "testo",
    ["", "   \n", "lingua;quantita;costo_unitario\nen;1;5\n", "codice;lingua;quantita\nX;en;1\n"],
)
def test_file_non_leggibile(testo):
    with pytest.raises(ErroreCsv):
        leggi(testo)


def test_troppe_righe(monkeypatch):
    monkeypatch.setattr(csv_acquisti, "MAX_RIGHE", 2)

    with pytest.raises(ErroreCsv):
        leggi(f"{INTESTAZIONE}\nA;en;1;1\nB;en;1;1\nC;en;1;1\n")


def test_file_troppo_grande():
    with pytest.raises(ErroreCsv):
        decodifica(b"x" * (csv_acquisti.MAX_BYTE + 1))


def test_decodifica_utf8_con_bom_e_windows_1252():
    assert decodifica("﻿codice".encode()) == "codice"
    assert decodifica("perché".encode("cp1252")) == "perché"


def test_scrive_e_rilegge_lo_stesso_acquisto():
    riga = {
        "carta_id": 7,
        "codice": "OP01-051",
        "nome": "Kid",
        "set": "op01",
        "lingua": "en",
        "condizione": "NM",
        "quantita": 2,
        "costo_unitario": Decimal("10.5"),
        "spese": Decimal("3"),
        "data_acquisto": date(2026, 10, 28),
        "ubicazione": "Cassaforte",
        "note": 'a; b "c"',
        "copie_vendute": 0,
    }

    testo = scrivi([riga])
    letti, errori = leggi(testo)

    assert testo.splitlines()[1].count(";") >= 13
    assert "10,50" in testo and "2026-10-28" in testo
    assert errori == []
    assert (letti[0].carta_id, letti[0].quantita, letti[0].costo_unitario) == (
        7,
        2,
        Decimal("10.5"),
    )
    assert letti[0].note == 'a; b "c"'


def test_le_formule_non_passano_dal_foglio_di_calcolo():
    testo = scrivi([{"carta_id": 1, "note": '=HYPERLINK("http://x")', "ubicazione": "+39"}])

    assert "'=HYPERLINK" in testo and "'+39" in testo
    assert ";=HYPERLINK" not in testo


def test_l_apostrofo_di_protezione_si_toglie_alla_rilettura():
    testo = scrivi(
        [
            {
                "carta_id": 1,
                "lingua": "en",
                "quantita": 1,
                "costo_unitario": Decimal("1"),
                "note": "=somma",
            }
        ]
    )

    letti, _ = leggi(testo)

    assert letti[0].note == "=somma"
