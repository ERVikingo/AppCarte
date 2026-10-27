"""Modelli del database: giochi, set, carte, prezzi giornalieri e annunci di mercato.

Una `Carta` corrisponde a una "stampa" precisa (per esempio OP01-051 in versione Alternate Art):
le versioni diverse sono carte diverse, come su CardTrader. La lingua e la condizione non sono
nella carta ma nei prezzi e negli annunci, perché la stessa carta esiste in più lingue.
"""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    MetaData,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

# Nomi stabili per vincoli e indici, così le migrazioni sono prevedibili.
CONVENZIONE_NOMI = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

STATI_ANNUNCIO = ("venduto", "in_vendita")


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=CONVENZIONE_NOMI)


class Gioco(Base):
    """Un gioco di carte (Pokémon, One Piece...). Il codice è quello di giochi.yaml."""

    __tablename__ = "giochi"

    id: Mapped[int] = mapped_column(primary_key=True)
    codice: Mapped[str] = mapped_column(String(40), unique=True)
    nome: Mapped[str] = mapped_column(String(100))
    attivo: Mapped[bool] = mapped_column(default=True)
    cardtrader_id: Mapped[int | None] = mapped_column(unique=True)

    set_carte: Mapped[list["SetCarte"]] = relationship(back_populates="gioco")


class SetCarte(Base):
    """Un'espansione (per esempio OP-01: Romance Dawn)."""

    __tablename__ = "set_carte"
    __table_args__ = (UniqueConstraint("gioco_id", "codice", name="uq_set_carte_gioco_codice"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    gioco_id: Mapped[int] = mapped_column(ForeignKey("giochi.id"), index=True)
    codice: Mapped[str] = mapped_column(String(40))
    nome: Mapped[str] = mapped_column(String(200))
    cardtrader_id: Mapped[int | None] = mapped_column(unique=True)

    gioco: Mapped[Gioco] = relationship(back_populates="set_carte")
    carte: Mapped[list["Carta"]] = relationship(back_populates="set_carte")


class Carta(Base):
    """Una carta in una stampa precisa: è l'oggetto che ha scheda, prezzo e grafico."""

    __tablename__ = "carte"

    id: Mapped[int] = mapped_column(primary_key=True)
    set_id: Mapped[int] = mapped_column(ForeignKey("set_carte.id"), index=True)
    codice: Mapped[str] = mapped_column(String(40), index=True)  # es. OP01-051
    nome: Mapped[str] = mapped_column(String(200), index=True)
    rarita: Mapped[str | None] = mapped_column(String(40))
    versione: Mapped[str | None] = mapped_column(String(100))  # es. Alternate Art, Foil Rare
    immagine_url: Mapped[str | None] = mapped_column(Text)
    cardtrader_id: Mapped[int | None] = mapped_column(unique=True)  # id "blueprint"
    cardmarket_ids: Mapped[list[int]] = mapped_column(JSON, default=list)
    tcgplayer_id: Mapped[str | None] = mapped_column(String(40))

    set_carte: Mapped[SetCarte] = relationship(back_populates="carte")
    prezzi: Mapped[list["PrezzoGiornaliero"]] = relationship(back_populates="carta")
    annunci: Mapped[list["Annuncio"]] = relationship(back_populates="carta")


class PrezzoGiornaliero(Base):
    """Prezzo di una carta in un giorno, per lingua e condizione: serve per il grafico.

    Non salviamo le singole offerte (sarebbero milioni di righe al giorno) ma il riepilogo
    calcolato dalle offerte del giorno.

    `condizione` è il codice nostro (NM, EX...) e può essere vuoto finché la corrispondenza con la
    condizione originale della fonte non è decisa. `condizione_originale` è il testo della fonte
    (per esempio "Near Mint"); se la fonte non la indica resta stringa vuota.
    """

    __tablename__ = "prezzi_giornalieri"
    __table_args__ = (
        UniqueConstraint(
            "carta_id",
            "data",
            "lingua",
            "condizione_originale",
            "fonte",
            name="uq_prezzi_giornalieri_chiave",
        ),
        CheckConstraint("n_offerte >= 0", name="n_offerte_non_negativo"),
        CheckConstraint("prezzo_min >= 0", name="prezzo_min_non_negativo"),
        Index("ix_prezzi_giornalieri_carta_data", "carta_id", "data"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    carta_id: Mapped[int] = mapped_column(ForeignKey("carte.id"))
    data: Mapped[date] = mapped_column(Date)
    lingua: Mapped[str] = mapped_column(String(10))
    condizione: Mapped[str | None] = mapped_column(String(10))
    condizione_originale: Mapped[str] = mapped_column(String(40), default="")
    fonte: Mapped[str] = mapped_column(String(30))  # es. cardtrader
    valuta: Mapped[str] = mapped_column(String(3), default="EUR")
    n_offerte: Mapped[int]
    prezzo_min: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    prezzo_mediana: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    prezzo_max: Mapped[Decimal] = mapped_column(Numeric(12, 2))

    carta: Mapped[Carta] = relationship(back_populates="prezzi")


class Annuncio(Base):
    """Un annuncio o una vendita di un marketplace (eBay.it, Vinted.it).

    Le vendite concluse hanno stato "venduto", gli annunci attivi "in_vendita": non vanno
    mai mescolati. `carta_id` è vuoto finché l'annuncio non è stato abbinato a una carta.
    """

    __tablename__ = "annunci"
    __table_args__ = (
        UniqueConstraint("piattaforma", "id_esterno", name="uq_annunci_piattaforma_id_esterno"),
        CheckConstraint("stato IN ('venduto', 'in_vendita')", name="stato_valido"),
        CheckConstraint("prezzo >= 0", name="prezzo_non_negativo"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    carta_id: Mapped[int | None] = mapped_column(ForeignKey("carte.id"), index=True)
    piattaforma: Mapped[str] = mapped_column(String(30))  # ebay_it, vinted_it
    id_esterno: Mapped[str] = mapped_column(String(100))
    stato: Mapped[str] = mapped_column(String(20))
    titolo: Mapped[str] = mapped_column(Text)
    url: Mapped[str] = mapped_column(Text)
    prezzo: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    spedizione: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    valuta: Mapped[str] = mapped_column(String(3), default="EUR")
    lingua: Mapped[str | None] = mapped_column(String(10))
    condizione: Mapped[str | None] = mapped_column(String(10))
    condizione_originale: Mapped[str | None] = mapped_column(String(100))
    # Codice carta letto nel titolo (es. OP01-051), anche quando la carta esatta resta ambigua
    codice_estratto: Mapped[str | None] = mapped_column(String(40), index=True)
    # Perché l'annuncio non conta nei prezzi (lotto, gradata...). L'annuncio resta salvato.
    scartato_motivo: Mapped[str | None] = mapped_column(String(40))
    # Come si è scelta la stampa (indizi, presunta, ambiguo...: vedi app/mercato/stampe.py)
    abbinamento: Mapped[str | None] = mapped_column(String(20))
    data_evento: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # L'ultima volta che l'annuncio era ancora in vendita: serve a stimare quando sparisce
    ultima_vista: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    raccolto_il: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    carta: Mapped[Carta | None] = relationship(back_populates="annunci")
