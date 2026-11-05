import copy

import pytest

from app.domain.regole import (
    CARTELLA_REGOLE,
    ErroreRegole,
    carica_regole_da,
    costruisci_regole,
    normalizza_testo,
)

NOMI = ("lingue", "condizioni", "finiture", "giochi", "identificativo")


@pytest.fixture(scope="module")
def r():
    return carica_regole_da()


@pytest.fixture
def dati():
    """Copia modificabile dei dati reali, per provare file sbagliati."""
    import yaml

    return {
        nome: yaml.safe_load((CARTELLA_REGOLE / f"{nome}.yaml").read_text(encoding="utf-8"))
        for nome in NOMI
    }


def test_i_file_reali_sono_validi(r):
    assert {v.codice for v in r.lingue} >= {"it", "en", "ja", "de", "fr", "es"}
    assert {v.codice for v in r.condizioni} >= {"NM", "EX", "GD", "LP"}


def test_normalizza_testo():
    assert normalizza_testo("Français — NM/M!") == "francais nm m"


@pytest.mark.parametrize(
    ("testo", "atteso"),
    [
        ("Charizard carta italiana", "it"),
        ("Pikachu ITA NM", "it"),
        ("Dracaufeu version française", "fr"),
        ("Carta giapponese rara", "ja"),
        ("Lotto JP", "ja"),
        ("English holo", "en"),
        ("Español", "es"),
    ],
)
def test_lingua(r, testo, atteso):
    esito = r.riconosci_lingua(testo)
    assert esito.stato == "trovato"
    assert esito.codice == atteso


def test_lingua_assente(r):
    assert r.riconosci_lingua("Charizard base set").stato == "assente"


def test_lingua_attiva(r):
    assert r.lingua_attiva("it") is True
    assert r.lingua_attiva("ko") is False
    assert r.lingua_attiva("zh") is True


@pytest.mark.parametrize(
    ("testo", "atteso"),
    [
        ("Carta come nuova", "NM"),
        ("Near Mint", "NM"),
        ("condizioni NM/M", "NM"),
        ("Mint", "NM"),  # MT confluisce in NM
        ("Eccellenti condizioni", "EX"),
        ("light played", "LP"),
        ("leggermente giocata", "LP"),
        ("Moderately Played", "PL"),
        ("molto rovinata", "PO"),
    ],
)
def test_condizione(r, testo, atteso):
    esito = r.riconosci_condizione(testo)
    assert esito.stato == "trovato"
    assert esito.codice == atteso


def test_vince_l_alias_piu_lungo(r):
    # "come nuova" deve battere "nuova" e "near mint" deve battere "mint"
    assert r.riconosci_condizione("come nuova").alias == "come nuova"
    assert r.riconosci_condizione("near mint").alias == "near mint"


def test_ex_nel_nome_della_carta_non_e_una_condizione(r):
    assert r.riconosci_condizione("Charizard EX full art").stato == "assente"


def test_condizione_ambigua_prudente(r):
    esito = r.riconosci_condizione("Carta in ottime condizioni")
    assert esito.stato == "ambiguo"
    assert esito.candidati == ("NM", "EX")
    assert esito.codice == "EX"  # la peggiore tra le possibili


def test_condizione_ambigua_con_regola_scarta(dati):
    dati["condizioni"]["se_ambigua"] = "scarta"
    esito = costruisci_regole(dati).riconosci_condizione("buone condizioni")
    assert esito.stato == "ambiguo"
    assert esito.codice is None


def test_condizione_attiva(r):
    assert r.condizione_attiva("MT") is True  # conta come NM
    assert r.condizione_attiva("NM") is True


@pytest.mark.parametrize(
    ("testo", "gioco", "atteso"),
    [
        ("reverse holo", "pokemon", "reverse_holo"),
        ("holo", "pokemon", "foil"),
        ("non holo", "pokemon", "normale"),
        ("foil", "onepiece", "foil"),
        ("olografica inversa", "pokemon", "reverse_holo"),
    ],
)
def test_finitura(r, testo, gioco, atteso):
    assert r.riconosci_finitura(testo, gioco).codice == atteso


def test_reverse_holo_non_esiste_per_one_piece(r):
    assert r.riconosci_finitura("reverse holo", "onepiece").codice == "foil"


def test_gioco(r):
    assert r.riconosci_gioco("Carta Pokémon TCG").codice == "pokemon"
    assert r.riconosci_gioco("One Piece Card Game OP01").codice == "onepiece"


def test_id_variante(r):
    id_variante = r.costruisci_id_variante(
        gioco="pokemon", set="SV3", numero="125", lingua="it", finitura="normale"
    )
    assert id_variante == "pokemon:sv3:125:it:normale"


def test_id_variante_rifiuta_valori_inesistenti(r):
    with pytest.raises(ErroreRegole, match="lingua"):
        r.costruisci_id_variante(
            gioco="pokemon", set="sv3", numero="1", lingua="xx", finitura="normale"
        )
    with pytest.raises(ErroreRegole, match="non esiste per il gioco"):
        r.costruisci_id_variante(
            gioco="onepiece", set="op01", numero="1", lingua="it", finitura="reverse_holo"
        )
    with pytest.raises(ErroreRegole, match="mancano"):
        r.costruisci_id_variante(gioco="pokemon", set="sv3", lingua="it", finitura="normale")


# ---- Controlli sugli errori di modifica a mano ----


def test_alias_duplicato_tra_due_lingue(dati):
    dati["lingue"]["lingue"][1]["alias"].append("ita")
    with pytest.raises(ErroreRegole, match="'ita'"):
        costruisci_regole(dati)


def test_codice_duplicato(dati):
    dati["condizioni"]["condizioni"][2]["codice"] = "NM"
    with pytest.raises(ErroreRegole, match="presente due volte"):
        costruisci_regole(dati)


def test_confluisce_in_inesistente(dati):
    dati["condizioni"]["condizioni"][0]["confluisce_in"] = "XX"
    with pytest.raises(ErroreRegole, match="XX"):
        costruisci_regole(dati)


def test_ambiguo_con_candidato_inesistente(dati):
    dati["condizioni"]["ambigui"][0]["candidati"] = ["NM", "ZZ"]
    with pytest.raises(ErroreRegole, match="ZZ"):
        costruisci_regole(dati)


def test_gioco_con_finitura_inesistente(dati):
    dati["giochi"]["giochi"][0]["finiture"].append("arcobaleno")
    with pytest.raises(ErroreRegole, match="arcobaleno"):
        costruisci_regole(dati)


def test_gioco_con_lingua_inesistente(dati):
    dati["giochi"]["giochi"][0]["lingue"] = ["klingon"]
    with pytest.raises(ErroreRegole, match="klingon"):
        costruisci_regole(dati)


def test_lingue_del_gioco():
    from app.domain.regole import regole

    assert not regole().lingua_del_gioco("onepiece", "it")
    assert regole().lingua_del_gioco("onepiece", "ja")
    assert regole().lingua_del_gioco("pokemon", "it")
    assert regole().lingua_del_gioco("gioco-sconosciuto", "it")


def test_valore_non_ammesso(dati):
    dati["lingue"]["se_non_indicata"] = "boh"
    with pytest.raises(ErroreRegole, match="non valido"):
        costruisci_regole(dati)


def test_campo_id_sconosciuto(dati):
    dati["identificativo"]["campi"].append("colore")
    with pytest.raises(ErroreRegole, match="colore"):
        costruisci_regole(dati)


def test_sezione_mancante(dati):
    dati_senza = copy.deepcopy(dati)
    del dati_senza["lingue"]["lingue"]
    with pytest.raises(ErroreRegole, match="manca"):
        costruisci_regole(dati_senza)


# ---- Condizioni usate dalle fonti di dati (es. CardTrader) ----


@pytest.mark.parametrize(
    ("testo", "atteso"),
    [
        ("Near Mint", "NM"),
        ("Mint", "NM"),  # MT confluisce in NM
        ("Slightly Played", "EX"),
        ("Moderately Played", "GD"),
        ("Played", "LP"),
        ("Heavily Played", "PL"),
        ("Poor", "PO"),
        ("  near   mint ", "NM"),
        ("SLIGHTLY PLAYED", "EX"),
    ],
)
def test_condizione_da_cardtrader(r, testo, atteso):
    esito = r.condizione_da_fonte("cardtrader", testo)
    assert esito.stato == "trovato"
    assert esito.codice == atteso


def test_la_stessa_parola_vale_diversamente_in_una_fonte_e_nel_testo_libero(r):
    # "Played" per CardTrader è LP, nel testo di un annuncio è PL
    assert r.condizione_da_fonte("cardtrader", "Played").codice == "LP"
    assert r.riconosci_condizione("carta played").codice == "PL"


@pytest.mark.parametrize("testo", ["", "Mint Plus", "ottime condizioni"])
def test_condizione_di_fonte_sconosciuta(r, testo):
    assert r.condizione_da_fonte("cardtrader", testo).stato == "assente"


def test_fonte_sconosciuta(r):
    assert r.condizione_da_fonte("altra-fonte", "Near Mint").stato == "assente"


def test_fonte_con_codice_inesistente(dati):
    dati["condizioni"]["fonti"]["cardtrader"]["Near Mint"] = "ZZ"
    with pytest.raises(ErroreRegole, match="ZZ"):
        costruisci_regole(dati)


def test_fonte_con_testo_ripetuto(dati):
    dati["condizioni"]["fonti"]["cardtrader"]["near  mint"] = "EX"
    with pytest.raises(ErroreRegole, match="due volte"):
        costruisci_regole(dati)


def test_fonte_scritta_male(dati):
    dati["condizioni"]["fonti"]["cardtrader"] = ["Near Mint", "NM"]
    with pytest.raises(ErroreRegole, match="fonti"):
        costruisci_regole(dati)


def test_senza_sezione_fonti_le_regole_funzionano_lo_stesso(dati):
    del dati["condizioni"]["fonti"]
    regole_senza = costruisci_regole(dati)
    assert regole_senza.condizione_da_fonte("cardtrader", "Near Mint").stato == "assente"
