"""Dati di esempio per sviluppo e test: poche carte, prezzi, annunci e un portafoglio.

Sono inventati (i prezzi non sono reali) e servono a vedere l'app piena senza aspettare
l'importazione da CardTrader. Si caricano solo in un database senza carte: se c'è già un catalogo
(vero o di esempio) non si tocca niente.
"""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.modelli import (
    Annuncio,
    Carta,
    Gioco,
    ImpostazioniPrivacy,
    PosizionePortafoglio,
    PrezzoGiornaliero,
    SetCarte,
    Ubicazione,
    Utente,
    Vendita,
)

EMAIL_UTENTE_ESEMPIO = "demo@example.com"

# (codice, nome, rarità, versione, prezzi mediani in NM per lingua)
_CARTE = [
    ("OP01-001", "Roronoa Zoro", "Leader", None, {"en": "0.45", "it": "0.60"}),
    ("OP01-051", 'Eustass"Captain"Kid', "Super Rare", None, {"en": "1.10", "it": "1.40"}),
    (
        "OP01-051",
        'Eustass"Captain"Kid',
        "Super Rare",
        "Alternate Art",
        {"en": "42.00", "it": "55.00"},
    ),
    ("OP01-120", "Shanks", "Secret Rare", None, {"en": "180.00", "it": "210.00"}),
]


def carica_dati_esempio(db: Session) -> bool:
    """Riempie il database di esempio. Ritorna False (senza fare nulla) se ci sono già carte."""
    if db.scalar(select(func.count()).select_from(Carta)):
        return False

    gioco = Gioco(codice="onepiece", nome="One Piece")
    set_carte = SetCarte(gioco=gioco, codice="op01", nome="OP-01: Romance Dawn")
    db.add(set_carte)
    carte = [
        Carta(set_carte=set_carte, codice=codice, nome=nome, rarita=rarita, versione=versione)
        for codice, nome, rarita, versione, _ in _CARTE
    ]
    db.add_all(carte)
    db.flush()

    oggi = date.today()
    for carta, (*_, mediane) in zip(carte, _CARTE, strict=True):
        for lingua, mediana in mediane.items():
            base = Decimal(mediana)
            for giorni_fa in range(7):
                # Un piccolo andamento, così il grafico non è una riga piatta.
                variazione = Decimal(giorni_fa % 3 - 1) * base * Decimal("0.02")
                db.add(
                    PrezzoGiornaliero(
                        carta=carta,
                        data=oggi - timedelta(days=giorni_fa),
                        lingua=lingua,
                        condizione="NM",
                        condizione_originale="Near Mint",
                        fonte="esempio",
                        n_offerte=12,
                        prezzo_min=(base * Decimal("0.8")).quantize(Decimal("0.01")),
                        prezzo_mediana=(base + variazione).quantize(Decimal("0.01")),
                        prezzo_max=(base * Decimal("1.5")).quantize(Decimal("0.01")),
                    )
                )

    ora = datetime.now(UTC)
    kid_base, kid_alt = carte[1], carte[2]
    db.add_all(
        [
            Annuncio(
                carta=kid_base,
                piattaforma="vinted_it",
                id_esterno="esempio-1",
                stato="in_vendita",
                titolo="One Piece OP01-051 Eustass Kid NM italiano",
                url="https://www.vinted.it/items/esempio-1",
                prezzo=Decimal("1.50"),
                lingua="it",
                condizione="NM",
                condizione_originale="Ottime condizioni",
                codice_estratto="OP01-051",
                abbinamento="presunta",
                ultima_vista=ora,
            ),
            Annuncio(
                carta=kid_alt,
                piattaforma="vinted_it",
                id_esterno="esempio-2",
                stato="in_vendita",
                titolo="One Piece OP01-051 Kid alt art",
                url="https://www.vinted.it/items/esempio-2",
                prezzo=Decimal("48.00"),
                lingua="en",
                condizione_originale="Nuovo con cartellino",
                codice_estratto="OP01-051",
                abbinamento="indizi",
                ultima_vista=ora,
            ),
            Annuncio(
                piattaforma="vinted_it",
                id_esterno="esempio-3",
                stato="in_vendita",
                titolo="One Piece OP01-051 Kid",
                url="https://www.vinted.it/items/esempio-3",
                prezzo=Decimal("9.00"),
                codice_estratto="OP01-051",
                abbinamento="ambiguo",
                ultima_vista=ora,
            ),
            Annuncio(
                piattaforma="vinted_it",
                id_esterno="esempio-4",
                stato="in_vendita",
                titolo="One Piece OP01-120 Shanks PSA 10",
                url="https://www.vinted.it/items/esempio-4",
                prezzo=Decimal("650.00"),
                codice_estratto="OP01-120",
                scartato_motivo="gradata",
                ultima_vista=ora,
            ),
        ]
    )

    utente = Utente(email=EMAIL_UTENTE_ESEMPIO, nome="Utente di esempio")
    utente.privacy = ImpostazioniPrivacy()
    raccoglitore = Ubicazione(utente=utente, nome="Raccoglitore OP-01", tipo="raccoglitore")
    cassaforte = Ubicazione(utente=utente, nome="Cassaforte", tipo="cassaforte")
    shanks = PosizionePortafoglio(
        utente=utente,
        carta=carte[3],
        ubicazione=cassaforte,
        quantita=1,
        lingua="it",
        condizione="NM",
        costo_unitario=Decimal("150.00"),
        spese=Decimal("5.00"),
        data_acquisto=oggi - timedelta(days=90),
    )
    kid = PosizionePortafoglio(
        utente=utente,
        carta=kid_base,
        ubicazione=raccoglitore,
        quantita=4,
        lingua="it",
        condizione="NM",
        costo_unitario=Decimal("0.90"),
        spese=Decimal("2.50"),
        data_acquisto=oggi - timedelta(days=30),
    )
    kid.vendite.append(
        Vendita(
            quantita=1,
            prezzo_unitario=Decimal("1.60"),
            spese=Decimal("0.30"),
            data_vendita=oggi - timedelta(days=5),
            piattaforma="vinted_it",
        )
    )
    db.add_all([utente, raccoglitore, cassaforte, shanks, kid])
    db.commit()
    return True
