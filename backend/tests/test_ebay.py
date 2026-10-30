import json
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import httpx
import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.config import chiavi_ebay
from app.db.modelli import Annuncio, Base, Carta, Gioco, PrezzoGiornaliero, RicercaEbay, SetCarte
from app.limite import ContatoriInMemoria
from app.mercato import ebay
from app.mercato.ebay import (
    SCARTO_ASTA,
    SCARTO_ESTERO,
    SCARTO_VALUTA,
    ClienteEbay,
    EbaySpento,
    ErroreEbay,
    LimiteChiamate,
    RisultatoEbay,
    cerca_codice,
    coda_codici,
    esegui_scansione,
    leggi_annuncio,
)
from app.mercato.vinted import MemoriaStampe

ID_APP = "id-di-prova"
SEGRETO = "segreto-di-prova-che-non-deve-uscire"
OGGI = date(2026, 10, 28)
ORA = datetime(2026, 10, 28, 10, 0, tzinfo=UTC)


def voce(
    item="v1|100|0",
    titolo="One Piece OP01-051 Eustass Kid Super Rare NM",
    prezzo="1.50",
    spedizione="1.20",
    paese="IT",
    **extra,
):
    riga = {
        "itemId": item,
        "title": titolo,
        "price": {"value": prezzo, "currency": "EUR"},
        "buyingOptions": ["FIXED_PRICE"],
        "condition": "Nuovo",
        "itemWebUrl": f"https://www.ebay.it/itm/{item.split('|')[1]}?hash=item1:g:abc&_skw=x",
        "itemCreationDate": "2026-10-20T08:30:00.000Z",
        "itemLocation": {"country": paese},
        "shippingOptions": [{"shippingCost": {"value": spedizione, "currency": "EUR"}}],
        # Dati che NON si devono salvare
        "seller": {"username": "venditore_privato", "feedbackPercentage": "99.5"},
        "image": {"imageUrl": "https://i.ebayimg.com/x.jpg"},
    }
    riga.update(extra)
    return riga


class Finto:
    """Un eBay finto: risponde al token e alle ricerche, e ricorda cosa gli è stato chiesto."""

    def __init__(self, risposte=None):
        self.chiamate_token = 0
        self.ricerche: list[httpx.Request] = []
        self.risposte = list(risposte or [])
        self.token_inviati: list[str] = []

    def __call__(self, richiesta: httpx.Request) -> httpx.Response:
        if str(richiesta.url).startswith(ebay.URL_TOKEN):
            self.chiamate_token += 1
            return httpx.Response(
                200, json={"access_token": f"token-{self.chiamate_token}", "expires_in": 7200}
            )
        self.ricerche.append(richiesta)
        self.token_inviati.append(richiesta.headers["Authorization"])
        if self.risposte:
            esito = self.risposte.pop(0)
            return esito if isinstance(esito, httpx.Response) else httpx.Response(200, json=esito)
        return httpx.Response(200, json={"itemSummaries": [], "total": 0})


def cliente_con(finto, **opzioni):
    attese: list[float] = []
    cliente = ClienteEbay(
        ID_APP,
        SEGRETO,
        http=httpx.Client(transport=httpx.MockTransport(finto)),
        attendi=attese.append,
        contatori=opzioni.pop("contatori", ContatoriInMemoria()),
        oggi=lambda: OGGI,
        **opzioni,
    )
    cliente.attese = attese  # type: ignore[attr-defined]
    return cliente


@pytest.fixture
def db():
    motore = create_engine("sqlite://")
    Base.metadata.create_all(motore)
    with Session(motore) as sessione:
        gioco = Gioco(codice="onepiece", nome="One Piece")
        op01 = SetCarte(gioco=gioco, codice="op01", nome="OP-01: Romance Dawn")
        kid = Carta(set_carte=op01, codice="OP01-051", nome='Eustass"Captain"Kid', rarita="SR")
        zoro = Carta(set_carte=op01, codice="OP01-001", nome="Roronoa Zoro", rarita="L")
        sessione.add_all([gioco, op01, kid, zoro])
        sessione.flush()
        sessione.add_all(
            [
                PrezzoGiornaliero(
                    carta=c,
                    data=OGGI,
                    lingua="en",
                    condizione="NM",
                    condizione_originale="Near Mint",
                    fonte="cardtrader",
                    n_offerte=5,
                    prezzo_min=Decimal("1"),
                    prezzo_mediana=Decimal(m),
                    prezzo_max=Decimal("9"),
                )
                for c, m in ((kid, "1.40"), (zoro, "0.50"))
            ]
        )
        sessione.commit()
        yield sessione


# --- Autenticazione ---------------------------------------------------------------------------


def test_il_token_si_chiede_con_le_chiavi_e_si_riusa():
    finto = Finto()
    cliente = cliente_con(finto)
    cliente.cerca("one piece OP01-051")
    cliente.cerca("one piece OP01-001")
    assert finto.chiamate_token == 1  # un solo token per due ricerche
    assert finto.token_inviati == ["Bearer token-1", "Bearer token-1"]


def test_il_token_scaduto_si_rinnova():
    finto = Finto()
    ore = [0.0]
    cliente = cliente_con(finto, pausa_minima=0)
    cliente._orologio = lambda: ore[0]
    cliente.cerca("a")
    ore[0] += 7200  # passano due ore
    cliente.cerca("b")
    assert finto.chiamate_token == 2


def test_un_401_chiede_un_token_nuovo_e_riprova_una_volta():
    finto = Finto([httpx.Response(401, json={"errors": []}), {"itemSummaries": []}])
    cliente = cliente_con(finto)
    cliente.cerca("a")
    assert finto.chiamate_token == 2
    assert finto.token_inviati == ["Bearer token-1", "Bearer token-2"]


def test_chiavi_rifiutate_dicono_cosa_controllare_senza_mostrarle():
    def rifiuta(richiesta):
        return httpx.Response(401, json={"error": "invalid_client"})

    cliente = ClienteEbay(
        ID_APP, SEGRETO, http=httpx.Client(transport=httpx.MockTransport(rifiuta)), attendi=print
    )
    with pytest.raises(ErroreEbay) as errore:
        cliente.cerca("a")
    assert "EBAY_CLIENT_ID" in str(errore.value)
    assert SEGRETO not in str(errore.value) and ID_APP not in str(errore.value)


def test_le_chiavi_non_compaiono_nel_repr():
    cliente = cliente_con(Finto())
    assert SEGRETO not in repr(cliente) and ID_APP not in repr(cliente)
    assert SEGRETO not in vars(cliente).get("_credenziali", "")  # è codificata, non in chiaro


def test_senza_chiavi_il_client_non_parte(monkeypatch):
    monkeypatch.delenv("EBAY_CLIENT_ID", raising=False)
    monkeypatch.delenv("EBAY_CLIENT_SECRET", raising=False)
    assert chiavi_ebay() is None
    with pytest.raises(EbaySpento):
        ClienteEbay.da_ambiente()


def test_le_chiavi_d_esempio_non_valgono(monkeypatch):
    monkeypatch.setenv("EBAY_CLIENT_ID", "change_me")
    monkeypatch.setenv("EBAY_CLIENT_SECRET", "x")
    assert chiavi_ebay() is None
    monkeypatch.setenv("EBAY_CLIENT_ID", ID_APP)
    monkeypatch.setenv("EBAY_CLIENT_SECRET", SEGRETO)
    assert chiavi_ebay() == (ID_APP, SEGRETO)


# --- La richiesta -----------------------------------------------------------------------------


def test_la_ricerca_va_sul_marketplace_italiano_con_i_filtri_italia():
    finto = Finto()
    cliente_con(finto).cerca("one piece OP01-051", offset=200)
    richiesta = finto.ricerche[0]
    assert richiesta.headers["X-EBAY-C-MARKETPLACE-ID"] == "EBAY_IT"
    assert richiesta.url.params["q"] == "one piece OP01-051"
    assert richiesta.url.params["limit"] == "200" and richiesta.url.params["offset"] == "200"
    filtro = richiesta.url.params["filter"]
    for pezzo in ("deliveryCountry:IT", "itemLocationCountry:IT", "priceCurrency:EUR"):
        assert pezzo in filtro
    assert "FIXED_PRICE" in filtro


def test_pausa_tra_le_richieste():
    finto = Finto()
    cliente = cliente_con(finto, pausa_minima=0.25)
    cliente._orologio = lambda: 100.0  # l'orologio non avanza: la seconda richiesta deve aspettare
    cliente.cerca("a")
    cliente.cerca("b")
    assert cliente.attese and cliente.attese[-1] == pytest.approx(0.25)


def test_429_e_5xx_si_riprovano_con_calma():
    finto = Finto(
        [
            httpx.Response(429, headers={"Retry-After": "7"}),
            httpx.Response(503),
            {"itemSummaries": [voce()]},
        ]
    )
    cliente = cliente_con(finto)
    risposta = cliente.cerca("a")
    assert len(risposta["itemSummaries"]) == 1
    assert 7.0 in cliente.attese and 4 in cliente.attese  # Retry-After, poi attesa crescente


def test_dopo_troppi_tentativi_si_arrende():
    finto = Finto([httpx.Response(500)] * 10)
    with pytest.raises(ErroreEbay):
        cliente_con(finto, max_tentativi=3).cerca("a")
    assert len(finto.ricerche) == 3


def test_un_errore_di_rete_non_porta_con_se_le_chiavi():
    def cade(richiesta):
        if str(richiesta.url).startswith(ebay.URL_TOKEN):
            return httpx.Response(200, json={"access_token": "t", "expires_in": 7200})
        raise httpx.ConnectError("rete assente")

    cliente = ClienteEbay(
        ID_APP,
        SEGRETO,
        http=httpx.Client(transport=httpx.MockTransport(cade)),
        attendi=lambda s: None,
        max_tentativi=2,
        contatori=ContatoriInMemoria(),
    )
    with pytest.raises(ErroreEbay) as errore:
        cliente.cerca("a")
    assert SEGRETO not in str(errore.value)


# --- Limite di chiamate -----------------------------------------------------------------------


def test_ci_si_ferma_alle_chiamate_del_giorno_e_si_riprende_domani():
    contatori = ContatoriInMemoria()
    finto = Finto()
    cliente = cliente_con(finto, contatori=contatori, chiamate_al_giorno=3)
    for _ in range(3):
        cliente.cerca("a")
    assert cliente.chiamate_rimaste() == 0
    with pytest.raises(LimiteChiamate):
        cliente.cerca("a")
    assert len(finto.ricerche) == 3  # la quarta non è partita

    # Il giorno dopo il conteggio ricomincia (la chiave contiene la data)
    domani = ClienteEbay(
        ID_APP,
        SEGRETO,
        http=httpx.Client(transport=httpx.MockTransport(finto)),
        attendi=lambda s: None,
        contatori=contatori,
        chiamate_al_giorno=3,
        oggi=lambda: OGGI + timedelta(days=1),
    )
    domani.cerca("a")


def test_il_limite_e_condiviso_tra_clienti_diversi():
    contatori = ContatoriInMemoria()
    finto = Finto()
    uno = cliente_con(finto, contatori=contatori, chiamate_al_giorno=2)
    due = cliente_con(finto, contatori=contatori, chiamate_al_giorno=2)
    uno.cerca("a")
    due.cerca("b")
    with pytest.raises(LimiteChiamate):
        uno.cerca("c")


# --- Lettura degli annunci --------------------------------------------------------------------


def test_legge_un_annuncio_e_non_tiene_i_dati_del_venditore():
    annuncio, scarto = leggi_annuncio(voce())
    assert scarto is None
    assert annuncio.prezzo == Decimal("1.50") and annuncio.spedizione == Decimal("1.20")
    assert annuncio.url == "https://www.ebay.it/itm/100"  # senza i parametri di tracciamento
    assert annuncio.condizione == "Nuovo"
    assert annuncio.creato_il == datetime(2026, 10, 20, 8, 30, tzinfo=UTC)
    contenuto = repr(annuncio)
    assert "venditore_privato" not in contenuto and "ebayimg" not in contenuto


def test_spedizione_gratis_e_spedizione_sconosciuta_sono_cose_diverse():
    gratis, _ = leggi_annuncio(voce(spedizione="0.00"))
    assert gratis.spedizione == Decimal("0.00")
    sconosciuta, _ = leggi_annuncio(voce(shippingOptions=[]))
    assert sconosciuta.spedizione is None


def test_con_piu_spedizioni_conta_la_meno_cara():
    riga = voce(
        shippingOptions=[
            {"shippingCost": {"value": "8.90", "currency": "EUR"}},
            {"shippingCost": {"value": "2.50", "currency": "EUR"}},
        ]
    )
    assert leggi_annuncio(riga)[0].spedizione == Decimal("2.50")


@pytest.mark.parametrize(
    ("modifica", "motivo"),
    [
        ({"price": {"value": "5.00", "currency": "USD"}}, SCARTO_VALUTA),
        ({"price": {"value": "5.00", "currency": "GBP"}}, SCARTO_VALUTA),
        ({"buyingOptions": ["AUCTION"]}, SCARTO_ASTA),
        ({"itemLocation": {"country": "DE"}}, SCARTO_ESTERO),
        ({"itemLocation": {"country": "CN"}}, SCARTO_ESTERO),
        ({"price": {"value": "0", "currency": "EUR"}}, ebay.SCARTO_SENZA_PREZZO),
        ({"price": {"value": "abc", "currency": "EUR"}}, ebay.SCARTO_SENZA_PREZZO),
        ({"price": {}}, SCARTO_VALUTA),
    ],
)
def test_gli_annunci_non_italiani_o_senza_prezzo_si_scartano(modifica, motivo):
    annuncio, scarto = leggi_annuncio(voce(**modifica))
    assert annuncio is None and scarto == motivo


def test_un_annuncio_senza_paese_non_si_scarta():
    # I filtri dell'API già garantiscono l'Italia: senza il campo non si inventa un motivo
    riga = voce()
    del riga["itemLocation"]
    assert leggi_annuncio(riga)[0] is not None


def test_un_asta_con_prezzo_fisso_accettabile_resta():
    assert leggi_annuncio(voce(buyingOptions=["FIXED_PRICE", "BEST_OFFER"]))[0] is not None


# --- Salvataggio e abbinamento ----------------------------------------------------------------


def salva(db, risposte, codice="OP01-051", **opzioni):
    finto = Finto(risposte)
    cliente = cliente_con(finto, **opzioni)
    risultato = RisultatoEbay()
    cerca_codice(db, cliente, codice, risultato, MemoriaStampe(), ORA)
    db.commit()
    return risultato, finto


def test_gli_annunci_si_salvano_abbinati_alla_carta(db):
    risultato, _ = salva(db, [{"itemSummaries": [voce(), voce(item="v1|101|0", prezzo="2.00")]}])
    righe = db.scalars(select(Annuncio).order_by(Annuncio.prezzo)).all()
    assert [(a.piattaforma, a.stato, a.prezzo) for a in righe] == [
        ("ebay_it", "in_vendita", Decimal("1.50")),
        ("ebay_it", "in_vendita", Decimal("2.00")),
    ]
    kid = db.query(Carta).filter_by(codice="OP01-051").one()
    assert all(a.carta_id == kid.id for a in righe)
    assert righe[0].spedizione == Decimal("1.20") and righe[0].condizione_originale == "Nuovo"
    assert righe[0].url == "https://www.ebay.it/itm/100"
    assert righe[0].data_evento is not None and righe[0].codice_estratto == "OP01-051"
    assert (risultato.nuovi, risultato.visti, risultato.con_codice) == (2, 2, 2)


def test_non_si_salva_niente_del_venditore(db):
    salva(db, [{"itemSummaries": [voce()]}])
    colonne = {c.name for c in Annuncio.__table__.columns}
    assert not {"venditore", "utente", "username", "foto", "immagine"} & colonne
    righe = db.execute(select(Annuncio)).scalars().all()
    tutto = json.dumps([[str(v) for v in vars(a).values()] for a in righe], default=str)
    assert "venditore_privato" not in tutto and "ebayimg" not in tutto


def test_rilanciare_la_ricerca_aggiorna_senza_duplicare(db):
    salva(db, [{"itemSummaries": [voce()]}])
    risultato, _ = salva(db, [{"itemSummaries": [voce(prezzo="1.20")]}])
    righe = db.scalars(select(Annuncio)).all()
    assert len(righe) == 1 and righe[0].prezzo == Decimal("1.20")
    assert (risultato.nuovi, risultato.aggiornati) == (0, 1)


def test_gli_annunci_estero_e_aste_non_si_salvano_ma_si_contano(db):
    risultato, _ = salva(
        db,
        [
            {
                "itemSummaries": [
                    voce(),
                    voce(item="v1|2|0", paese="DE"),
                    voce(item="v1|3|0", buyingOptions=["AUCTION"]),
                    voce(item="v1|4|0", price={"value": "3", "currency": "USD"}),
                ]
            }
        ],
    )
    assert db.query(Annuncio).count() == 1
    assert risultato.scartati == {SCARTO_ESTERO: 1, SCARTO_ASTA: 1, SCARTO_VALUTA: 1}


def test_si_tiene_solo_cio_che_nomina_il_codice_cercato(db):
    risultato, _ = salva(
        db,
        [
            {
                "itemSummaries": [
                    voce(),
                    voce(item="v1|5|0", titolo="One Piece OP01-001 Roronoa Zoro Leader"),
                    voce(item="v1|6|0", titolo="Bustina One Piece Romance Dawn sigillata"),
                ]
            }
        ],
    )
    assert [a.id_esterno for a in db.scalars(select(Annuncio))] == ["v1|100|0"]
    assert risultato.scartati[ebay.SCARTO_ALTRO_CODICE] == 2


def test_lotti_e_gradate_non_si_salvano(db):
    salva(
        db,
        [
            {
                "itemSummaries": [
                    voce(item="v1|7|0", titolo="One Piece OP01-051 Kid PSA 10 gradata"),
                    voce(item="v1|8|0", titolo="Lotto 10 carte One Piece OP01-051 OP01-052"),
                ]
            }
        ],
    )
    assert db.scalars(select(Annuncio)).all() == []


def test_gli_annunci_spariti_dopo_una_ricerca_completa_si_cancellano(db):
    salva(db, [{"itemSummaries": [voce(), voce(item="v1|101|0", prezzo="2.00")]}])
    assert db.scalar(select(func.count()).select_from(Annuncio)) == 2

    cliente = cliente_con(Finto([{"itemSummaries": [voce()]}]))
    risultato = RisultatoEbay()
    cerca_codice(db, cliente, "OP01-051", risultato, MemoriaStampe(), ORA + timedelta(days=3))
    db.commit()
    assert risultato.rimossi == 1 and risultato.aggiornati == 1
    righe = db.scalars(select(Annuncio)).all()
    assert [a.id_esterno for a in righe] == ["v1|100|0"]
    assert righe[0].ultima_vista.replace(tzinfo=UTC) == ORA + timedelta(days=3)


def test_la_ricerca_ricorda_quando_e_stata_fatta(db):
    salva(db, [{"itemSummaries": [voce()]}])
    ricerca = db.get(RicercaEbay, "OP01-051")
    assert ricerca.annunci_visti == 1 and ricerca.chiamate == 1
    assert ricerca.ultima_ricerca.replace(tzinfo=UTC) == ORA


def test_una_seconda_pagina_solo_se_ce_ne_e_una(db):
    pagina_piena = {"itemSummaries": [voce(item=f"v1|{i}|0") for i in range(200)], "next": "x"}
    risultato, finto = salva(db, [pagina_piena, {"itemSummaries": [voce(item="v1|900|0")]}])
    assert len(finto.ricerche) == 2
    assert finto.ricerche[1].url.params["offset"] == "200"
    _, finto = salva(db, [{"itemSummaries": [voce()]}], codice="OP01-051")
    assert len(finto.ricerche) == 1


# --- La scansione -----------------------------------------------------------------------------


def test_la_coda_parte_dalle_carte_piu_care_e_poi_dalle_piu_vecchie(db):
    assert coda_codici(db, ORA) == ["OP01-051", "OP01-001"]  # Kid 1,40 € prima di Zoro 0,50 €
    db.add(RicercaEbay(codice="OP01-051", ultima_ricerca=ORA - timedelta(days=5)))
    db.add(RicercaEbay(codice="OP01-001", ultima_ricerca=ORA - timedelta(hours=1)))
    db.commit()
    # Zoro è stato cercato un'ora fa: non serve. Kid è vecchio: si rifà.
    assert coda_codici(db, ORA) == ["OP01-051"]


def test_la_scansione_cerca_i_codici_in_ordine_e_si_ferma_al_limite(db):
    finto = Finto()
    cliente = cliente_con(finto, chiamate_al_giorno=1)
    risultato = esegui_scansione(db, cliente, ora=ORA)
    assert risultato.codici_cercati == 1 and risultato.fermata_per_limite
    assert risultato.codici_in_coda == 1
    assert finto.ricerche[0].url.params["q"] == "one piece OP01-051"  # la più cara per prima
    # Domani riparte dal secondo
    finto2 = Finto()
    domani = ClienteEbay(
        ID_APP,
        SEGRETO,
        http=httpx.Client(transport=httpx.MockTransport(finto2)),
        attendi=lambda s: None,
        contatori=ContatoriInMemoria(),
        chiamate_al_giorno=5,
    )
    esegui_scansione(db, domani, ora=ORA + timedelta(minutes=5))
    assert finto2.ricerche[0].url.params["q"] == "one piece OP01-001"


def test_la_scansione_puo_cercare_solo_i_codici_indicati(db):
    finto = Finto()
    risultato = esegui_scansione(db, cliente_con(finto), ora=ORA, codici=["op01-001"])
    assert risultato.codici_cercati == 1
    assert [r.url.params["q"] for r in finto.ricerche] == ["one piece OP01-001"]


def test_un_errore_di_ebay_non_cancella_cio_che_si_era_salvato(db):
    finto = Finto([{"itemSummaries": [voce()]}, httpx.Response(400)])
    with pytest.raises(ErroreEbay):
        esegui_scansione(db, cliente_con(finto), ora=ORA)
    # Il primo codice (Kid) era già stato salvato e confermato
    assert db.query(Annuncio).count() == 1
    assert db.get(RicercaEbay, "OP01-051") is not None
    assert db.get(RicercaEbay, "OP01-001") is None


def test_gli_annunci_di_ebay_e_di_vinted_non_si_confrontano_tra_loro(db):
    from app.mercato.vinted import controlla_gruppi

    kid = db.query(Carta).filter_by(codice="OP01-051").one()
    db.add_all(
        [
            Annuncio(
                carta_id=kid.id,
                piattaforma="ebay_it",
                id_esterno=f"e{i}",
                stato="in_vendita",
                titolo="t",
                url="u",
                prezzo=Decimal("2"),
                abbinamento="unica",
            )
            for i in range(5)
        ]
        + [
            Annuncio(
                carta_id=kid.id,
                piattaforma="vinted_it",
                id_esterno="v1",
                stato="in_vendita",
                titolo="t",
                url="u",
                prezzo=Decimal("250"),
                abbinamento="unica",
            )
        ]
    )
    db.commit()
    assert controlla_gruppi(db, piattaforma="ebay_it") == 0  # il 250 € di Vinted non c'entra
    assert db.query(Annuncio).filter_by(piattaforma="vinted_it").one().carta_id == kid.id


# ---- Ambiente: produzione o Sandbox ----


def test_ambiente_predefinito_e_produzione(monkeypatch):
    monkeypatch.setenv("EBAY_CLIENT_ID", "Nome-App-PRD-123-456")
    monkeypatch.setenv("EBAY_CLIENT_SECRET", "PRD-segreto")
    monkeypatch.delenv("EBAY_AMBIENTE", raising=False)

    cliente = ClienteEbay.da_ambiente()

    assert cliente._url_token == ebay.URL_TOKEN
    assert "produzione" in repr(cliente)


def test_con_ambiente_sandbox_usa_i_server_di_prova(monkeypatch):
    monkeypatch.setenv("EBAY_CLIENT_ID", "Nome-App-SBX-123-456")
    monkeypatch.setenv("EBAY_CLIENT_SECRET", "SBX-segreto")
    monkeypatch.setenv("EBAY_AMBIENTE", "Sandbox")

    cliente = ClienteEbay.da_ambiente()

    assert cliente._url_token == ebay.URL_TOKEN_SANDBOX
    assert cliente._url_ricerca == ebay.URL_RICERCA_SANDBOX
    assert "sandbox" in repr(cliente)


@pytest.mark.parametrize(
    ("id_app", "ambiente"),
    [("Nome-App-SBX-123-456", None), ("Nome-App-PRD-123-456", "sandbox")],
)
def test_chiavi_e_ambiente_devono_coincidere(monkeypatch, id_app, ambiente):
    monkeypatch.setenv("EBAY_CLIENT_ID", id_app)
    monkeypatch.setenv("EBAY_CLIENT_SECRET", "segreto")
    if ambiente:
        monkeypatch.setenv("EBAY_AMBIENTE", ambiente)
    else:
        monkeypatch.delenv("EBAY_AMBIENTE", raising=False)

    with pytest.raises(EbaySpento, match="allinea"):
        ClienteEbay.da_ambiente()
