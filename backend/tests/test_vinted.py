import re
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import fakeredis
import pytest
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session

from app.cache import CacheRedis
from app.db.modelli import (
    Annuncio,
    Base,
    Carta,
    Gioco,
    PrezzoGiornaliero,
    RicercaVinted,
    SetCarte,
)
from app.mercato import vinted
from app.mercato.abbinamento import analizza_titolo, estrai_codici, motivo_di_scarto
from app.mercato.pagina_vinted import leggi_pagina, leggi_prezzo, leggi_titolo_completo
from app.mercato.vinted import (
    RisultatoPassata,
    ScaricatoreVinted,
    VintedBloccato,
    VintedSpento,
    esegui_passata,
    misure,
    richiesta_bloccata,
)

ORA = datetime(2026, 10, 27, 9, 30, tzinfo=UTC)


def pagina_html(*annunci: tuple[str, str]) -> str:
    """Una pagina di catalogo finta. Ogni annuncio è (id, valore dell'attributo title)."""
    righe = [
        f'<div class="feed-grid__item"><a class="new-item-box__overlay '
        f'new-item-box__overlay--clickable" '
        f'href="https://www.vinted.it/items/{i}-carta?referrer=catalog" '
        f'title="{t}"></a></div>'
        for i, t in annunci
    ]
    return "<html><body>" + "".join(righe) + "</body></html>"


# ---- Lettura della pagina ----


@pytest.mark.parametrize(
    ("testo", "atteso"),
    [
        ("4.90", Decimal("4.90")),
        ("4,90", Decimal("4.90")),
        ("1.234,50", Decimal("1234.50")),
        ("1,234.50", Decimal("1234.50")),
        ("1,250", Decimal("1250")),
        ("1.250.000", Decimal("1250000")),
        ("12", Decimal("12")),
        (" 3,5 ", Decimal("3.5")),
        ("", None),
        ("abc", None),
        ("€", None),
    ],
)
def test_leggi_prezzo(testo, atteso):
    assert leggi_prezzo(testo) == atteso


def test_titolo_completo():
    r = leggi_titolo_completo(
        "Kid wanted sp op01-051 jap, Brand: OnePiece, Condizioni: Ottime, 39.00 €, 41.65 €"
    )
    assert r == (
        "Kid wanted sp op01-051 jap",
        "OnePiece",
        "Ottime",
        Decimal("39.00"),
        Decimal("41.65"),
    )


def test_titolo_con_virgole_dentro():
    r = leggi_titolo_completo(
        "Luffy, Zoro, Nami op01 lotto, Brand: OnePiece, Condizioni: Buone, 5.00 €, 5.90 €"
    )
    assert r[0] == "Luffy, Zoro, Nami op01 lotto"
    assert r[2] == "Buone"


def test_titolo_senza_marca_e_senza_condizioni():
    r = leggi_titolo_completo("Carta singola, 2.50 €, 3.20 €")
    assert r == ("Carta singola", None, None, Decimal("2.50"), Decimal("3.20"))


def test_titolo_con_un_solo_prezzo_e_con_taglia():
    r = leggi_titolo_completo("Carta, Brand: X, Taglia: M, Condizioni: Ottime, 2,50 €")
    assert r == ("Carta", "X", "Ottime", Decimal("2.50"), None)


def test_titolo_senza_prezzo_non_si_legge():
    assert leggi_titolo_completo("Carta senza prezzo, Brand: X") is None


def test_leggi_pagina_estrae_id_url_e_campi():
    html = pagina_html(
        ("111", "Nami op09-050 jap, Brand: OnePiece, Condizioni: Ottime, 4.90 €, 5.85 €"),
        ("222", "Zoro &amp; Sanji op01-025, Brand: OnePiece, Condizioni: Buone, 7.00 €, 7.95 €"),
    )
    annunci = leggi_pagina(html)
    assert [a.id_esterno for a in annunci] == ["111", "222"]
    assert annunci[0].url == "https://www.vinted.it/items/111-carta"  # senza ?referrer=
    assert annunci[0].prezzo == Decimal("4.90")
    assert annunci[0].prezzo_con_protezione == Decimal("5.85")
    assert annunci[1].titolo == "Zoro & Sanji op01-025"  # &amp; letto come &


def test_leggi_pagina_senza_doppioni_e_ignora_il_resto():
    html = pagina_html(("1", "A, 1.00 €"), ("1", "A bis, 9.00 €"), ("2", "illeggibile"))
    html += '<a href="/altro" class="altro">x</a>'
    assert [a.id_esterno for a in leggi_pagina(html)] == ["1"]


def test_leggi_pagina_non_legge_utenti_ne_foto():
    html = (
        '<div class="feed-grid__item"><a class="x item-box__overlay" href="/items/5-x" '
        'title="Carta, Brand: B, Condizioni: Ottime, 1.00 €, 1.50 €"></a>'
        '<img src="https://images.vinted.net/foto.jpg"><a href="/member/99-mario">mario</a></div>'
    )
    (a,) = leggi_pagina(html)
    campi = {*a.__dataclass_fields__}
    assert campi == {
        "id_esterno",
        "titolo",
        "url",
        "prezzo",
        "prezzo_con_protezione",
        "condizione",
        "marca",
    }


# ---- Codici, rumore e lingua ----


@pytest.mark.parametrize(
    ("titolo", "atteso"),
    [
        ("Kid wanted sp op01-051 jap", ["OP01-051"]),
        ("Op01 051 Kid Wanted PSA 9", ["OP01-051"]),
        ("One Piece TCG OP11 022", ["OP11-022"]),
        ("monkey d luffy op1-001", ["OP01-001"]),
        ("OP-01-001 leader", ["OP01-001"]),
        ("ST01-012 straw hat", ["ST01-012"]),
        ("EB01-006 e OP05-119", ["EB01-006", "OP05-119"]),
        ("op01-051 op01-051 doppione", ["OP01-051"]),
        ("Carte One Piece", []),
        ("Charlotte Brulee St34 x4", []),  # codice di set senza numero di carta
        ("prezzo 2025-051 euro", []),
    ],
)
def test_estrai_codici(titolo, atteso):
    assert estrai_codici(titolo) == atteso


@pytest.mark.parametrize(
    ("titolo", "motivo"),
    [
        ("Kid op01-051 jap", None),
        ("Kid op01-051 box topper", None),  # una versione di carta, non una scatola
        ("Op01 051 Kid Wanted PSA 9", "gradata"),
        ("Ivankov op02-051 alt art EN psa 10", "gradata"),
        ("X2 monkey d luffy op16-095", "lotto"),
        ("2x zoro op01-025", "lotto"),
        ("lotto carte one piece", "lotto"),
        ("Lot de 4 Nami OP01-016 – One Piece Card Game", "lotto"),
        ("Lot of 10 one piece cards", "lotto"),
        ("Charlotte Brulee x4", "lotto"),
        ("zoro op01-025 e nami op01-016", "lotto"),
        ("Kid op01-051 x1", None),
        ("OP01 box sigillato", "prodotto_sigillato"),
        ("one piece display op05", "prodotto_sigillato"),
        ("bustina op01", "prodotto_sigillato"),
        ("sleeves one piece", "accessorio"),
        ("playmat zoro", "accessorio"),
        ("Shanks OP09-004 Gold - Custodia con Artwork Esteso per Carte One Piece", "accessorio"),
        ("Shanks OP09-004 Wanted - Custodia estesa per carte One Piece", "accessorio"),
        ("Shanks OP09-004 SR Eng NM in custodia rigida", None),
        ("proxy luffy op01-001", "falsa"),
        ("replica carta op01-001", "falsa"),
        ("pokemon charizard", "altro_gioco"),
        ("lorcana elsa", "altro_gioco"),
    ],
)
def test_motivo_di_scarto(titolo, motivo):
    assert motivo_di_scarto(titolo) == motivo


def test_analisi_titolo_completa():
    a = analizza_titolo("Kid wanted sp op01-051 jap")
    assert (a.codice, a.lingua, a.scartato_motivo) == ("OP01-051", "ja", None)
    lotto = analizza_titolo("Zoro op01-025 e Nami op01-016 en")
    assert lotto.codice is None and lotto.codici == ["OP01-025", "OP01-016"]
    assert lotto.scartato_motivo == "lotto"


# ---- Rilevamento dei blocchi ----


def test_blocchi_riconosciuti():
    assert richiesta_bloccata(403, "")
    assert richiesta_bloccata(429, "troppe richieste")
    assert richiesta_bloccata(200, "<html>datadome: verifica di non essere un robot</html>")
    assert richiesta_bloccata(200, '<iframe src="https://geo.captcha-delivery.com/x"></iframe>')


def test_pagina_vera_con_lo_script_datadome_non_e_un_blocco():
    pagina_grande = "datadome " + "x" * 200_000 + "item-box__overlay"
    assert not richiesta_bloccata(200, pagina_grande)
    assert not richiesta_bloccata(200, pagina_html(("1", "A, 1.00 €")))


# ---- Scaricatore ----


class Registro:
    def __init__(self, *risposte):
        self.risposte = list(risposte)
        self.chiamate = []

    def __call__(self, url, parametri):
        self.chiamate.append(dict(parametri))
        return self.risposte.pop(0) if len(self.risposte) > 1 else self.risposte[0]


BUONA = (200, pagina_html(("1", "A, 1.00 €")))
BLOCCO = (403, "bloccato")


def scaricatore(modalita="auto", onesta=None, browser=None):
    pause = []
    s = ScaricatoreVinted(
        modalita,
        onesta=onesta or Registro(BUONA),
        browser=browser or Registro(BUONA),
        attendi=pause.append,
        casuale=lambda a, b: a,
    )
    s.pause = pause
    return s


def test_richiesta_onesta_se_va_bene():
    onesta, browser = Registro(BUONA), Registro(BUONA)
    s = scaricatore(onesta=onesta, browser=browser)
    assert "item-box" in s.pagina("one piece op01")
    assert len(onesta.chiamate) == 1 and browser.chiamate == []
    assert s.modalita_usata == "onesta"


def test_parametri_della_ricerca_e_pagine():
    onesta = Registro(BUONA)
    s = scaricatore(onesta=onesta)
    s.pagina("one piece op01", 1)
    s.pagina("one piece op01", 3)
    assert onesta.chiamate[0] == {"search_text": "one piece op01", "order": "newest_first"}
    assert onesta.chiamate[1]["page"] == 3 and "page" not in onesta.chiamate[0]


def test_pausa_tra_le_richieste_ma_non_prima_della_prima():
    s = scaricatore()
    s.pagina("a")
    assert s.pause == []
    s.pagina("a", 2)
    assert s.pause == [3.0]


def test_se_la_richiesta_onesta_e_bloccata_in_auto_riprova_come_browser():
    onesta, browser = Registro(BLOCCO), Registro(BUONA)
    s = scaricatore("auto", onesta, browser)
    assert "item-box" in s.pagina("a")
    assert s.modalita_usata == "browser"
    s.pagina("a", 2)  # da qui in poi resta in modalità browser
    assert len(onesta.chiamate) == 1 and len(browser.chiamate) == 2


def test_se_anche_il_browser_e_bloccato_ci_si_ferma():
    s = scaricatore("auto", Registro(BLOCCO), Registro(BLOCCO))
    with pytest.raises(VintedBloccato):
        s.pagina("a")
    assert s.richieste == 2  # una onesta e una come browser, poi basta


def test_in_modalita_onesta_non_usa_mai_il_browser():
    browser = Registro(BUONA)
    s = scaricatore("onesto", Registro(BLOCCO), browser)
    with pytest.raises(VintedBloccato):
        s.pagina("a")
    assert browser.chiamate == []


def test_in_modalita_browser_parte_subito_come_browser():
    onesta, browser = Registro(BUONA), Registro(BUONA)
    s = scaricatore("browser", onesta, browser)
    s.pagina("a")
    assert onesta.chiamate == [] and len(browser.chiamate) == 1


def test_stato_inatteso_ferma_il_pilota():
    s = scaricatore(onesta=Registro((500, "errore")))
    with pytest.raises(VintedBloccato, match="500"):
        s.pagina("a")


def test_modalita_non_valida():
    with pytest.raises(ValueError):
        ScaricatoreVinted("furbo")


# ---- Passata completa sul database ----


@pytest.fixture
def db():
    motore = create_engine("sqlite:///:memory:")

    @event.listens_for(motore, "connect")
    def abilita_chiavi_esterne(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(motore)
    with Session(motore) as sessione:
        gioco = Gioco(codice="onepiece", nome="One Piece")
        op01 = SetCarte(gioco=gioco, codice="op01", nome="OP-01")
        sessione.add_all(
            [
                Carta(set_carte=op01, codice="OP01-001", nome="Luffy"),  # una sola stampa
                Carta(set_carte=op01, codice="OP01-051", nome="Kid"),  # base e Alternate Art
                Carta(set_carte=op01, codice="OP01-051a", nome="Kid", versione="Alternate Art"),
                Carta(set_carte=op01, codice="OP01-064", nome="Alvida"),
                Carta(set_carte=op01, codice="OP01-064b", nome="Alvida", versione="Box Topper"),
            ]
        )
        sessione.commit()
        yield sessione


@pytest.fixture(autouse=True)
def pilota_acceso(monkeypatch):
    monkeypatch.setenv("VINTED_ABILITATO", "true")


class PagineFinte(ScaricatoreVinted):
    """Scaricatore che restituisce pagine già pronte, senza rete."""

    def __init__(self, pagine, errore_alla_pagina=None):
        super().__init__("auto", pausa=(0, 0), attendi=lambda _: None)
        self._pagine = pagine
        self._errore = errore_alla_pagina

    def pagina(self, testo, numero=1):
        self.richieste += 1
        if self._errore == numero:
            raise VintedBloccato("bloccato")
        return self._pagine[numero - 1] if numero <= len(self._pagine) else pagina_html()


PAGINA_1 = pagina_html(
    ("1", "Luffy op01-001 jap, Brand: OnePiece, Condizioni: Ottime, 4.00 €, 4.90 €"),
    ("2", "Kid op01-051 en, Brand: OnePiece, Condizioni: Buone, 9.00 €, 9.95 €"),
    ("3", "Alvida op01-064, Brand: OnePiece, Condizioni: Ottime, 2.00 €, 2.80 €"),
    ("4", "Zoro op01-025, Brand: OnePiece, Condizioni: Ottime, 3.00 €, 3.80 €"),
    ("5", "Nami op01-016 PSA 10, Brand: OnePiece, Condizioni: Ottime, 80.00 €, 85.00 €"),
    ("6", "Lotto 30 carte one piece, Brand: OnePiece, Condizioni: Buone, 20.00 €, 21.50 €"),
    ("7", "Carte One Piece, Brand: OnePiece, Condizioni: Ottime, 5.00 €, 5.90 €"),
)


def test_passata_salva_annunci_e_conta(db):
    r = esegui_passata(db, PagineFinte([PAGINA_1]), "op01", ora=ORA)
    assert (r.pagine_lette, r.visti, r.nuovi, r.aggiornati) == (1, 7, 4, 0)
    assert r.non_salvati == 3  # la gradata, il lotto e l'annuncio senza codice
    assert db.scalar(select(func.count()).select_from(Annuncio)) == 4
    assert r.con_codice == 4  # annunci con un solo codice e non scartati
    # OP01-001 ha una sola stampa; Kid e Alvida senza indizi vanno sulla stampa base;
    # OP01-025 non è nel database di prova
    assert r.abbinamenti == {"unica": 1, "presunta": 2, "senza_carta": 1}
    assert r.scartati == {"gradata": 1, "lotto": 1}
    assert not r.fermata_per_blocco and not r.saltata


def test_i_campi_salvati(db):
    esegui_passata(db, PagineFinte([PAGINA_1]), "op01", ora=ORA)
    luffy = db.scalar(select(Annuncio).where(Annuncio.id_esterno == "1"))
    assert (luffy.piattaforma, luffy.stato, luffy.valuta) == ("vinted_it", "in_vendita", "EUR")
    assert luffy.prezzo == Decimal("4.00")
    assert luffy.lingua == "ja"
    assert luffy.condizione_originale == "Ottime"
    assert luffy.codice_estratto == "OP01-001"
    assert luffy.carta_id is not None and luffy.abbinamento == "unica"
    assert luffy.scartato_motivo is None
    assert luffy.url == "https://www.vinted.it/items/1-carta"
    assert luffy.spedizione is None


def carta(db, codice):
    return db.scalar(select(Carta).where(Carta.codice == codice))


def test_uno_scartato_o_senza_codice_non_si_salva(db):
    esegui_passata(db, PagineFinte([PAGINA_1]), "op01", ora=ORA)
    salvati = {a.id_esterno for a in db.scalars(select(Annuncio))}
    # 5 è la gradata, 6 il lotto, 7 non ha codice: non servono a nessun prezzo
    assert salvati == {"1", "2", "3", "4"}


def test_un_annuncio_gia_salvato_che_ora_e_da_scartare_si_cancella(db):
    esegui_passata(db, PagineFinte([PAGINA_1]), "op01", ora=ORA)
    ora_e_un_lotto = pagina_html(
        ("1", "Lotto 30 carte one piece op01-001, Brand: OnePiece, Condizioni: Ottime, 4.00 €"),
    )
    r = esegui_passata(db, PagineFinte([ora_e_un_lotto]), "op01", ora=ORA + timedelta(hours=6))
    assert r.rimossi == 1 and r.non_salvati == 1
    assert db.scalar(select(Annuncio).where(Annuncio.id_esterno == "1")) is None


def test_un_annuncio_rimasto_uguale_si_segna_visto_senza_toccare_il_resto(db):
    esegui_passata(db, PagineFinte([PAGINA_1]), "op01", ora=ORA)
    dopo = ORA + timedelta(hours=6)
    r = esegui_passata(db, PagineFinte([PAGINA_1]), "op01", ora=dopo)
    assert (r.nuovi, r.aggiornati) == (0, 4)
    for a in db.scalars(select(Annuncio)):
        assert a.ultima_vista.replace(tzinfo=UTC) == dopo


def test_la_stampa_si_sceglie_dagli_indizi_del_titolo(db):
    pagina = pagina_html(
        ("1", "Kid op01-051 en, Brand: OnePiece, Condizioni: Buone, 9.00 €, 9.95 €"),
        ("2", "Kid op01-051 alt art, Brand: OnePiece, Condizioni: Buone, 30.00 €, 31.95 €"),
        ("3", "Alvida op01-064 boxtopper, Brand: OnePiece, Condizioni: Ottime, 2.00 €, 2.80 €"),
        ("4", "Kid op01-051 manga, Brand: OnePiece, Condizioni: Ottime, 500.00 €, 510.00 €"),
    )
    esegui_passata(db, PagineFinte([pagina]), "op01", ora=ORA)
    annunci = {a.id_esterno: a for a in db.scalars(select(Annuncio))}
    assert (annunci["1"].carta_id, annunci["1"].abbinamento) == (
        carta(db, "OP01-051").id,
        "presunta",
    )
    assert (annunci["2"].carta_id, annunci["2"].abbinamento) == (
        carta(db, "OP01-051a").id,
        "indizi",
    )
    assert annunci["3"].carta_id == carta(db, "OP01-064b").id
    # nessuna stampa "manga" per Kid nel database: si resta incerti, senza carta
    assert (annunci["4"].carta_id, annunci["4"].abbinamento) == (None, "ambiguo")


def test_prezzo_lontano_da_cardtrader_non_si_abbina(db):
    db.add(
        PrezzoGiornaliero(
            carta=carta(db, "OP01-051"),
            data=ORA.date(),
            lingua="en",
            condizione="NM",
            condizione_originale="Near Mint",
            fonte="cardtrader",
            n_offerte=50,
            prezzo_min=Decimal("0.10"),
            prezzo_mediana=Decimal("0.20"),
            prezzo_max=Decimal("2.00"),
        )
    )
    db.commit()
    pagina = pagina_html(
        ("1", "Kid op01-051, Brand: OnePiece, Condizioni: Buone, 1.50 €, 2.00 €"),
        ("2", "Kid op01-051, Brand: OnePiece, Condizioni: Buone, 90.00 €, 95.00 €"),
    )
    esegui_passata(db, PagineFinte([pagina]), "op01", ora=ORA)
    annunci = {a.id_esterno: a for a in db.scalars(select(Annuncio))}
    assert annunci["1"].abbinamento == "presunta"
    assert (annunci["2"].carta_id, annunci["2"].abbinamento) == (None, "prezzo_anomalo")


def test_secondo_passaggio_aggiorna_senza_duplicare(db):
    esegui_passata(db, PagineFinte([PAGINA_1]), "op01", ora=ORA)
    nuova = pagina_html(
        ("1", "Luffy op01-001 jap, Brand: OnePiece, Condizioni: Ottime, 3.50 €, 4.40 €"),
        ("8", "Luffy op01-001 en, Brand: OnePiece, Condizioni: Ottime, 6.00 €, 6.90 €"),
    )
    dopo = datetime(2026, 10, 27, 15, 30, tzinfo=UTC)
    r = esegui_passata(db, PagineFinte([nuova]), "op01", ora=dopo)
    assert (r.nuovi, r.aggiornati) == (1, 1)
    assert db.scalar(select(func.count()).select_from(Annuncio)) == 5
    luffy = db.scalar(select(Annuncio).where(Annuncio.id_esterno == "1"))
    assert luffy.prezzo == Decimal("3.50")
    assert luffy.ultima_vista.replace(tzinfo=UTC) == dopo
    vecchio = db.scalar(select(Annuncio).where(Annuncio.id_esterno == "2"))
    assert vecchio.ultima_vista.replace(tzinfo=UTC) == ORA  # non visto nel secondo giro


def test_si_ferma_quando_i_risultati_finiscono(db):
    s = PagineFinte([PAGINA_1, PAGINA_1])  # la seconda pagina ripete la prima
    r = esegui_passata(db, s, "op01", pagine=5, ora=ORA)
    assert r.pagine_lette == 1


def test_rispetta_il_numero_massimo_di_pagine(db):
    pagine = [
        pagina_html(*[(str(10 * n + k), f"Carta {n}{k}, 1.00 €, 1.50 €") for k in range(3)])
        for n in range(1, 4)
    ]
    r = esegui_passata(db, PagineFinte(pagine), "op01", pagine=2, ora=ORA)
    assert r.pagine_lette == 2 and r.visti == 6


def test_con_il_pilota_spento_non_fa_nulla(db, monkeypatch):
    monkeypatch.setenv("VINTED_ABILITATO", "false")
    s = PagineFinte([PAGINA_1])
    with pytest.raises(VintedSpento):
        esegui_passata(db, s, "op01", ora=ORA)
    assert s.richieste == 0


def test_blocco_a_meta_ferma_la_passata_e_la_ricorda(db):
    cache = CacheRedis(fakeredis.FakeRedis())
    s = PagineFinte([PAGINA_1, PAGINA_1], errore_alla_pagina=2)
    r = esegui_passata(db, s, "op01", pagine=5, ora=ORA, cache=cache)
    assert r.fermata_per_blocco and r.pagine_lette == 1 and r.nuovi == 4  # quel che c'era è salvato
    assert cache.leggi(vinted.CHIAVE_BLOCCO) is not None


def test_dopo_un_blocco_le_passate_successive_non_provano_nemmeno(db):
    cache = CacheRedis(fakeredis.FakeRedis())
    esegui_passata(db, PagineFinte([PAGINA_1], errore_alla_pagina=1), "op01", ora=ORA, cache=cache)
    s = PagineFinte([PAGINA_1])
    r = esegui_passata(db, s, "op01", ora=ORA, cache=cache)
    assert r.saltata and r.fermata_per_blocco
    assert s.richieste == 0


def test_ricerca_per_set():
    assert vinted._ricerca_per_set("op01") == "one piece op01"
    assert vinted._ricerca_per_set("EB-01") == "one piece eb01"


def test_misure(db):
    esegui_passata(db, PagineFinte([PAGINA_1]), "op01", ora=ORA)
    m = misure(db)
    assert m["annunci_totali"] == 4  # gli scartati e quelli senza codice non si salvano
    assert m["con_codice"] == 4
    assert m["abbinati_a_una_carta"] == 3
    assert m["abbinamento_alla_stampa"] == {"presunta": 2, "unica": 1, "senza_carta": 1}
    assert m["scartati_per_motivo"] == {"(vuoto)": 4}  # nessuno scartato
    assert m["lingue"]["ja"] == 1
    assert m["condizioni_vinted"]["Ottime"] == 3
    assert m["ultima_passata"].startswith("2026-10-27")


def test_risultato_ha_valori_di_partenza_sensati():
    r = RisultatoPassata(set_codice="op01", ricerca="one piece op01")
    assert r.scartati == {} and r.modalita_usata == "onesta" and not r.saltata


# ---- Casi emersi dalla prima passata vera ----


@pytest.mark.parametrize(
    ("titolo", "atteso"),
    [
        ("Perona - Op01 - 077", ["OP01-077"]),
        ("Oden - Op01 - 031", ["OP01-031"]),
        ("Kid op01-051a alt art", ["OP01-051"]),
        ("Doflamingo OP01 – 060", ["OP01-060"]),  # trattino lungo
        ("op01-0512 non è un codice", []),
        ("Monkey D.Luffy OP01-24", ["OP01-024"]),  # numero senza lo zero
        ("Boa Hancock op01-78", ["OP01-078"]),
        ("op01 24 euro", []),  # senza trattino attaccato non si legge
    ],
)
def test_codici_con_trattini_spaziati_e_lettera_finale(titolo, atteso):
    assert estrai_codici(titolo) == atteso


@pytest.mark.parametrize(
    ("titolo", "motivo"),
    [
        ("Doflamingo Leader AA OP01-060 PSA10 Eng", "gradata"),
        ("Zoro op01-025 BGS 9.5", "gradata"),
        ("Blister op17 lot de 10", "prodotto_sigillato"),
        ("Deck démo de Zoro rouge OP01", "prodotto_sigillato"),
        ("Set - One Piece Card Game – Premium Card Collection Film RED", "prodotto_sigillato"),
        ("One piece Set promo 4th anniversario completo", "lotto"),
        ("Shikishi One piece Luffy promo quadro panel manga", "accessorio"),
        ("Perona - Op01 - 077", None),
        ("Otama OP01-006 Alternate Art – Akatsu 9,5 Mint", "gradata"),
        ("Baby 5 OP05-034 Japonaise Gradée Nova 9.5 Mint One Piece", "gradata"),
        ("Carte One Piece Trafalgar Law ENG OP01-047 CCC Grading 10", "gradata"),
        ("Carte One Piece Pérona OP01 077 gradé9.5 Akatsu", "gradata"),
        ("Boa Hancock #OP01-078 graad 9.5", "gradata"),
        ("Yamato OP01-121 10 Gem mint", "gradata"),
        ("Luffy OP01-003 Romance Dawn Leader Alt Art CCG 10", "gradata"),
        ("Portgas D. Ace op02-013", None),  # "ace" non è un ente di gradazione
        ("Don!! Gold EB04-061 V2 Jap", "carta_don"),
        ("DON!! Tony tony Chopper prb02", "carta_don"),
        ("Nico robin don gold prb02 eng one piece", "carta_don"),
        ("Carte One Piece Don gold Zeus Prb02", "carta_don"),
        ("One Piece Don Quijote Rosinante OP05-030 R", None),  # nome vero
        ("Don Krieg OP15-001 leader", None),
        ("Monkey D Luffy - CA 10 - Japon - OP13-118", "gradata"),
        ("Vinsmoke Reiju – EB03-031 SR | NXR 9.5", "gradata"),
        ("Monkey D. Luffy P-159 Promo PCG 10 Pristine", "gradata"),
        ("Sanji OP06-119 noté 10 JAP", "gradata"),
        ("Portgas D. Ace - Wanted - OP13-119 - Beckett 9 - FR", "gradata"),
        ("Luffy op13 118 Alternative AiGrading 10 Eng", "gradata"),
        ("Honesty Impact OP11-018 Alternate Art GEM MT 10 ENG", "gradata"),
        ("Monkey D.Luffy Op09-061 eng - Ace 9", "gradata"),
        ("Monkey D. Luffy ST21-001 L – Vertex 9.5", "gradata"),
        ("Portgas D. Ace OP13-119 SR", None),  # Ace senza voto è il personaggio
        ("Rocks D. Xebec OP11-118 EN Costo 10 Forza 12000", None),
        ("Op13 083 Saint Jaygarcia Saturn et autres", "lotto"),
        ("Carte one piece varie alt", "lotto"),
        ("Koby Hina 15 Stück in englisch", "lotto"),
        ("Carte one piece op01-016 2 cartes", "lotto"),
        # Dalla validazione dei prezzi: la rivista con la promo dentro non è la carta
        (
            "Weekly Shonen Jump N.33 2026 One Piece 29th Anniversary + Promo Luffy P-159 JP",
            "rivista",
        ),
        ("V Jump vol 12 con carta promo Luffy", "rivista"),
        ("Rivista One Piece Magazine con carta Nami", "rivista"),
        ("Luffy P-041 Saikyo Jump promo", None),  # è la versione della carta
        ("Monkey D. Luffy P-159 Shonen Jump Promo jap", None),
    ],
)
def test_rumore_emerso_dal_campione_vero(titolo, motivo):
    assert motivo_di_scarto(titolo) == motivo


def test_de_non_e_tedesco():
    assert analizza_titolo("Lot de 10 cartes one piece op01").lingua != "de"
    assert analizza_titolo("Luffy op01-001 deutsch").lingua == "de"


def test_riclassifica_rilegge_i_titoli_salvati_senza_rete(db):
    esegui_passata(db, PagineFinte([PAGINA_1]), "op01", ora=ORA)
    kid = db.scalar(select(Annuncio).where(Annuncio.id_esterno == "2"))
    kid.codice_estratto, kid.scartato_motivo = (
        None,
        "lotto",
    )  # come se le vecchie regole avessero sbagliato
    db.commit()

    cambiati = vinted.riclassifica_annunci(db)
    assert cambiati == 1
    db.refresh(kid)
    assert (kid.codice_estratto, kid.scartato_motivo) == ("OP01-051", None)
    assert vinted.riclassifica_annunci(db) == 0  # già a posto


def test_riclassifica_aggiorna_l_abbinamento_alla_stampa(db):
    esegui_passata(db, PagineFinte([PAGINA_1]), "op01", ora=ORA)
    kid = db.scalar(select(Annuncio).where(Annuncio.id_esterno == "2"))
    kid.carta_id, kid.abbinamento = None, None  # come i dati salvati prima di stampe.py
    db.commit()
    assert vinted.riclassifica_annunci(db) == 1
    db.refresh(kid)
    assert (kid.carta_id, kid.abbinamento) == (carta(db, "OP01-051").id, "presunta")


# ---- Scansione per codice ----


class RicercheFinte(ScaricatoreVinted):
    """Risponde in base al testo cercato: {ricerca: [pagina1, pagina2, ...]}."""

    def __init__(self, risultati, blocca_alla_ricerca=None, annunci=None, rete_giu=()):
        super().__init__("auto", pausa=(0, 0), attendi=lambda _: None)
        self._risultati = risultati
        self._blocca = blocca_alla_ricerca
        self._annunci = annunci or {}  # id dell'annuncio -> esito della sua pagina
        self._rete_giu = list(rete_giu)  # ricerche che falliscono, una volta ciascuna
        self.cercati: list[tuple[str, int]] = []
        self.aperti: list[str] = []

    def stato_annuncio(self, url):
        self.richieste += 1
        id_esterno = re.search(r"/items/(\d+)", url).group(1)
        self.aperti.append(id_esterno)
        esito = self._annunci.get(id_esterno, vinted.ATTIVO)
        if isinstance(esito, Exception):
            raise esito
        return esito

    def pagina(self, testo, numero=1):
        self.richieste += 1
        if testo == self._blocca:
            raise VintedBloccato("bloccato")
        if testo in self._rete_giu:
            self._rete_giu.remove(testo)
            raise vinted.ErroreRete("timeout")
        self.cercati.append((testo, numero))
        pagine = self._risultati.get(testo, [])
        return pagine[numero - 1] if numero <= len(pagine) else pagina_html()


def pagina_di(prefisso, quanti, titolo="Carta, 2.00 €"):
    """Una pagina con `quanti` annunci; gli id sono numerici come su Vinted."""
    return pagina_html(*[(f"{prefisso}{i}", titolo) for i in range(quanti)])


def prezzo_nm(carta, valore):
    return PrezzoGiornaliero(
        carta=carta,
        data=ORA.date(),
        lingua="en",
        condizione="NM",
        condizione_originale="Near Mint",
        fonte="cardtrader",
        n_offerte=10,
        prezzo_min=Decimal(valore),
        prezzo_mediana=Decimal(valore),
        prezzo_max=Decimal(valore),
    )


def test_la_coda_parte_dai_codici_piu_cari_mai_cercati(db):
    db.add_all([prezzo_nm(carta(db, "OP01-051a"), "40.00"), prezzo_nm(carta(db, "OP01-064"), "3")])
    db.commit()
    assert vinted.coda_codici(db, ORA) == ["OP01-051", "OP01-064", "OP01-001"]


def test_la_scansione_cerca_ogni_codice_e_salva_il_progresso(db):
    db.add(prezzo_nm(carta(db, "OP01-051"), "10.00"))
    db.commit()
    ricerche = RicercheFinte(
        {
            "one piece OP01-051": [
                pagina_html(
                    ("1", "Kid op01-051 en, Brand: OnePiece, Condizioni: Buone, 1.00 €, 1.50 €"),
                    ("2", "Kid op01-051 alt art, Brand: OnePiece, Condizioni: Buone, 9.00 €"),
                )
            ]
        }
    )
    r = vinted.esegui_scansione(db, ricerche, quanti=2, ora=ORA)
    assert r.codici_cercati == 2 and r.codici_in_coda == 1  # resta OP01-064
    assert [t for t, _ in ricerche.cercati] == ["one piece OP01-051", "one piece OP01-001"]
    assert r.nuovi == 2 and r.abbinamenti == {"presunta": 1, "indizi": 1}
    salvata = db.get(RicercaVinted, "OP01-051")
    assert (salvata.pagine_lette, salvata.annunci_visti) == (1, 2)
    assert db.get(RicercaVinted, "OP01-001").annunci_visti == 0  # cercato, nessun risultato
    # il giro dopo riparte da dove si era fermato
    ricerche = RicercheFinte({})
    vinted.esegui_scansione(db, ricerche, ora=ORA)
    assert [t for t, _ in ricerche.cercati] == ["one piece OP01-064"]


LUFFY_JAP = ("1", "Luffy op01-001 jap, Brand: OnePiece, Condizioni: Ottime, 4.00 €")
LUFFY_EN = ("2", "Luffy op01-001 en, Brand: OnePiece, Condizioni: Ottime, 6.00 €")
LUFFY_ITA = ("3", "Luffy op01-001 ita, Brand: OnePiece, Condizioni: Ottime, 5.00 €")
DOMANI = ORA + timedelta(days=1)


def _primo_giro(db):
    prima = RicercheFinte({"one piece OP01-001": [pagina_html(LUFFY_JAP, LUFFY_EN, LUFFY_ITA)]})
    vinted.esegui_scansione(db, prima, ora=ORA)
    assert db.scalar(select(func.count()).select_from(Annuncio)) == 3


def _ids(db):
    return {a.id_esterno for a in db.scalars(select(Annuncio))}


def test_a_fine_giro_si_apre_la_pagina_degli_annunci_non_piu_visti(db):
    _primo_giro(db)
    dopo = RicercheFinte(
        {"one piece OP01-001": [pagina_html(LUFFY_JAP)]},
        annunci={"2": vinted.FINITO, "3": vinted.ATTIVO},
    )
    r = vinted.esegui_scansione(db, dopo, ora=DOMANI)
    assert sorted(dopo.aperti) == ["2", "3"]  # l'annuncio visto dalla ricerca non si apre
    assert (r.verificati, r.rimossi, r.ancora_attivi, r.da_verificare) == (2, 1, 1, 0)
    # Il 3 la ricerca non lo trova ma è in vendita: resta, e risulta visto
    assert _ids(db) == {"1", "3"}
    tre = db.scalar(select(Annuncio).where(Annuncio.id_esterno == "3"))
    assert tre.ultima_vista.replace(tzinfo=UTC) == DOMANI


def test_gli_annunci_non_piu_acquistabili_restano_come_vendite(db):
    _primo_giro(db)
    dopo = RicercheFinte(
        {"one piece OP01-001": [pagina_html(LUFFY_JAP)]},
        annunci={"2": vinted.VENDUTO, "3": vinted.FINITO},
    )
    r = vinted.esegui_scansione(db, dopo, ora=DOMANI)
    assert (r.venduti, r.rimossi) == (1, 1)
    assert _ids(db) == {"1", "2"}
    due = db.scalar(select(Annuncio).where(Annuncio.id_esterno == "2"))
    assert due.stato == "venduto"
    assert due.data_evento.replace(tzinfo=UTC) == DOMANI
    assert due.prezzo is not None and due.carta_id is not None  # la vendita ha prezzo e carta

    # Il giro dopo non lo riapre: è già una vendita
    ancora = RicercheFinte({"one piece OP01-001": [pagina_html(LUFFY_JAP)]})
    vinted.esegui_scansione(db, ancora, ora=DOMANI + timedelta(days=1))
    assert ancora.aperti == []


def test_un_venduto_che_torna_in_vendita_si_riapre(db):
    """Riservato a un compratore, poi la vendita salta: ricompare nella ricerca."""
    _primo_giro(db)
    dopo = RicercheFinte(
        {"one piece OP01-001": [pagina_html(LUFFY_JAP)]},
        annunci={"2": vinted.VENDUTO, "3": vinted.ATTIVO},
    )
    vinted.esegui_scansione(db, dopo, ora=DOMANI)
    di_nuovo = RicercheFinte({"one piece OP01-001": [pagina_html(LUFFY_JAP, LUFFY_EN)]})
    vinted.esegui_scansione(db, di_nuovo, ora=DOMANI + timedelta(days=1))
    due = db.scalar(select(Annuncio).where(Annuncio.id_esterno == "2"))
    assert (due.stato, due.data_evento) == ("in_vendita", None)


def test_se_la_pagina_non_e_chiara_l_annuncio_non_si_cancella(db):
    _primo_giro(db)
    dopo = RicercheFinte(
        {"one piece OP01-001": [pagina_html(LUFFY_JAP)]},
        annunci={"2": vinted.IGNOTO, "3": vinted.IGNOTO},
    )
    r = vinted.esegui_scansione(db, dopo, ora=DOMANI)
    assert r.rimossi == 0 and _ids(db) == {"1", "2", "3"}


def test_il_controllo_si_ferma_al_massimo_e_riparte_dal_piu_vecchio(db):
    _primo_giro(db)
    risultati = {"one piece OP01-001": [pagina_html(LUFFY_JAP)]}
    primo = RicercheFinte(risultati)
    r = vinted.esegui_scansione(db, primo, verifiche=1, ora=DOMANI)
    assert (r.verificati, r.da_verificare) == (1, 1)
    # Rilanciando con tutti i codici già cercati si riprende dal controllo: niente ricerche
    secondo = RicercheFinte(risultati)
    r = vinted.esegui_scansione(db, secondo, ora=DOMANI + timedelta(hours=1))
    assert secondo.cercati == [] and secondo.aperti == [
        ({"2", "3"} - set(primo.aperti)).pop(),
    ]


def test_a_giro_incompleto_gli_annunci_non_visti_non_si_toccano(db):
    _primo_giro(db)
    dopo = RicercheFinte({})
    r = vinted.esegui_scansione(db, dopo, quanti=1, ora=DOMANI)
    assert r.codici_in_coda == 2 and dopo.aperti == []
    bloccata = RicercheFinte({}, blocca_alla_ricerca="one piece OP01-051")
    r = vinted.esegui_scansione(db, bloccata, ora=DOMANI)
    assert r.fermata_per_blocco and bloccata.aperti == []
    assert _ids(db) == {"1", "2", "3"}


def test_blocco_durante_il_controllo_ferma_tutto(db):
    _primo_giro(db)
    cache = CacheRedis(fakeredis.FakeRedis())
    dopo = RicercheFinte(
        {"one piece OP01-001": [pagina_html(LUFFY_JAP)]},
        annunci={"2": VintedBloccato("bloccato"), "3": VintedBloccato("bloccato")},
    )
    r = vinted.esegui_scansione(db, dopo, ora=DOMANI, cache=cache)
    assert r.fermata_per_blocco and len(dopo.aperti) == 1
    assert cache.leggi(vinted.CHIAVE_BLOCCO) is not None
    assert _ids(db) == {"1", "2", "3"}


def test_gli_annunci_oltre_il_limite_di_pagine_si_controllano_anche_loro(db):
    titolo = "Luffy op01-001 jap, Brand: OnePiece, Condizioni: Ottime, 4.00 €"
    piena = pagina_html(*[(str(n), titolo) for n in range(96)])
    vinted.esegui_scansione(
        db, RicercheFinte({"one piece OP01-001": [piena]}), pagine=1, verifiche=0, ora=ORA
    )
    altra = pagina_html(*[(str(n), titolo) for n in range(1000, 1096)])
    ricerche = RicercheFinte({"one piece OP01-001": [altra]})
    r = vinted.esegui_scansione(db, ricerche, pagine=1, verifiche=3, ora=DOMANI)
    # Non si cancellano alla cieca: restano finché la loro pagina non dice che sono finiti
    assert (r.verificati, r.rimossi, r.da_verificare) == (3, 0, 93)
    assert db.scalar(select(func.count()).select_from(Annuncio)) == 192


def test_un_errore_di_rete_non_ferma_il_giro_e_il_codice_si_riprova(db):
    ricerche = RicercheFinte(
        {"one piece OP01-001": [pagina_html(LUFFY_JAP)]}, rete_giu=["one piece OP01-001"]
    )
    db.add(prezzo_nm(carta(db, "OP01-051"), "10.00"))
    db.commit()
    r = vinted.esegui_scansione(db, ricerche, ora=ORA)
    assert r.codici_cercati == 3 and r.codici_in_coda == 0 and not r.fermata_per_rete
    assert _ids(db) == {"1"}


def test_troppi_errori_di_rete_di_fila_fermano_il_giro(db, monkeypatch):
    monkeypatch.setattr(vinted, "ERRORI_DI_FILA_MASSIMI", 2)
    ricerche = RicercheFinte({}, rete_giu=["one piece OP01-001", "one piece OP01-051"])
    db.add(prezzo_nm(carta(db, "OP01-051"), "10.00"))
    db.commit()
    r = vinted.esegui_scansione(db, ricerche, ora=ORA)
    assert r.fermata_per_rete and r.codici_cercati == 0 and ricerche.aperti == []


def test_cosa_dice_la_pagina_di_un_annuncio():
    assert vinted.stato_da_pagina(404, "pagina non trovata") == vinted.FINITO
    assert vinted.stato_da_pagina(200, r"x\"can_buy\":false,\"can_buy\":false") == vinted.VENDUTO
    assert vinted.stato_da_pagina(200, r"x\"can_buy\":true,") == vinted.ATTIVO
    # Pagina cambiata, risposte strane o dati in contraddizione: non si decide
    assert vinted.stato_da_pagina(200, "<html>altro</html>") == vinted.IGNOTO
    assert vinted.stato_da_pagina(500, r"\"can_buy\":false") == vinted.IGNOTO
    assert vinted.stato_da_pagina(200, r"\"can_buy\":true \"can_buy\":false") == vinted.IGNOTO


def test_una_pagina_di_annuncio_con_un_blocco_ferma_il_pilota():
    def bloccata(_url, _parametri):
        return 403, ""

    scaricatore = ScaricatoreVinted("onesto", onesta=bloccata, pausa=(0, 0), attendi=lambda _: None)
    with pytest.raises(VintedBloccato):
        scaricatore.stato_annuncio("https://www.vinted.it/items/1-carta")


def test_fino_a_tre_pagine_ma_si_ferma_alla_pagina_corta(db):
    piene = [pagina_di(f"{n}00", 96) for n in range(1, 6)]
    ricerche = RicercheFinte(
        {
            "one piece OP01-001": piene,
            "one piece OP01-051": [pagina_di("700", 96), pagina_di("800", 5)],
        }
    )
    vinted.esegui_scansione(db, ricerche, quanti=2, pagine=3, ora=ORA)
    pagine = [(t[-8:], n) for t, n in ricerche.cercati]
    assert pagine.count(("OP01-001", 3)) == 1 and ("OP01-001", 4) not in pagine
    assert ("OP01-051", 2) in pagine and ("OP01-051", 3) not in pagine  # la 2 era corta


def test_i_codici_cercati_di_recente_non_si_rifanno(db):
    vinted.esegui_scansione(db, RicercheFinte({}), ora=ORA)
    assert vinted.coda_codici(db, ORA) == []
    # il giorno dopo si rifanno tutti: il giro è quotidiano
    assert len(vinted.coda_codici(db, ORA + timedelta(days=1))) == 3


def test_blocco_a_meta_scansione_salva_il_fatto_e_si_ferma(db):
    cache = CacheRedis(fakeredis.FakeRedis())
    ricerche = RicercheFinte({}, blocca_alla_ricerca="one piece OP01-051")
    r = vinted.esegui_scansione(db, ricerche, ora=ORA, cache=cache)
    assert r.fermata_per_blocco and r.codici_cercati == 1  # OP01-001 fatto
    assert db.get(RicercaVinted, "OP01-001") is not None
    assert db.get(RicercaVinted, "OP01-051") is None  # si rifà al prossimo giro
    assert cache.leggi(vinted.CHIAVE_BLOCCO) is not None
    dopo = RicercheFinte({})
    assert vinted.esegui_scansione(db, dopo, ora=ORA, cache=cache).saltata
    assert dopo.richieste == 0


def test_scansione_con_il_pilota_spento(db, monkeypatch):
    monkeypatch.setenv("VINTED_ABILITATO", "false")
    with pytest.raises(VintedSpento):
        vinted.esegui_scansione(db, RicercheFinte({}), ora=ORA)


def test_stato_della_scansione(db):
    vinted.esegui_scansione(db, RicercheFinte({}), quanti=1, ora=ORA)
    s = vinted.stato_scansione(db, ORA)
    assert (s["codici_nel_catalogo"], s["codici_cercati"], s["codici_mai_cercati"]) == (3, 1, 2)


# ---- Controlli dopo la scelta: nome e coerenza dei prezzi ----


def test_presunta_con_il_nome_di_un_altro_personaggio_non_si_abbina(db):
    db.add(
        Carta(set_carte=carta(db, "OP01-001").set_carte, codice="OP01-002", nome="Trafalgar Law")
    )
    db.commit()
    pagina = pagina_html(
        ("1", "Trafalgar Law op01-051, Brand: OnePiece, Condizioni: Buone, 2.00 €, 2.50 €"),
        ("2", "Kid op01-051, Brand: OnePiece, Condizioni: Buone, 2.00 €, 2.50 €"),
    )
    esegui_passata(db, PagineFinte([pagina]), "op01", ora=ORA)
    annunci = {a.id_esterno: a for a in db.scalars(select(Annuncio))}
    assert (annunci["1"].carta_id, annunci["1"].abbinamento) == (None, "nome_diverso")
    assert annunci["2"].abbinamento == "presunta"


def test_annuncio_con_prezzo_fuori_dal_gruppo_della_stampa(db):
    righe = [
        (str(i), f"Kid op01-051, Brand: OnePiece, Condizioni: Buone, {p:.2f} €, 9.00 €")
        for i, p in enumerate([2, 2.5, 3, 3, 4, 250], start=1)
    ]
    esegui_passata(db, PagineFinte([pagina_html(*righe)]), "op01", ora=ORA)
    annunci = {a.id_esterno: a for a in db.scalars(select(Annuncio))}
    assert (annunci["6"].carta_id, annunci["6"].abbinamento) == (None, "fuori_gruppo")
    assert {annunci[str(i)].abbinamento for i in range(1, 6)} == {"presunta"}


def test_pochi_annunci_non_bastano_per_dire_fuori_gruppo(db):
    righe = [
        (str(i), f"Kid op01-051, Brand: OnePiece, Condizioni: Buone, {p:.2f} €, 9.00 €")
        for i, p in enumerate([2, 3, 250], start=1)
    ]
    esegui_passata(db, PagineFinte([pagina_html(*righe)]), "op01", ora=ORA)
    assert db.scalar(select(Annuncio).where(Annuncio.id_esterno == "3")).abbinamento == "presunta"


def test_la_riclassifica_rifa_anche_il_controllo_dei_gruppi(db):
    righe = [
        (str(i), f"Kid op01-051, Brand: OnePiece, Condizioni: Buone, {p:.2f} €, 9.00 €")
        for i, p in enumerate([2, 2.5, 3, 3, 4, 250], start=1)
    ]
    esegui_passata(db, PagineFinte([pagina_html(*righe)]), "op01", ora=ORA)
    assert vinted.riclassifica_annunci(db) == 0  # niente oscilla tra un giro e l'altro
    assert db.scalar(select(Annuncio).where(Annuncio.id_esterno == "6")).abbinamento == (
        "fuori_gruppo"
    )
