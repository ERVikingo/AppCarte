"""Modelli del database: giochi, set, carte, prezzi, annunci di mercato, utenti e portafoglio.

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
    LargeBinary,
    MetaData,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.ext.hybrid import hybrid_property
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
TIPI_UBICAZIONE = ("raccoglitore", "scatola", "cassaforte", "altro")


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


TIPO_CARTA = "carta"
# Prodotti sigillati: bustina (booster), box (booster box, bundle, set), case (cartone o display),
# tin (latta) e mazzo (starter deck).
TIPI_SIGILLATI = ("bustina", "box", "case", "tin", "mazzo")
TIPI_PRODOTTO = (TIPO_CARTA, *TIPI_SIGILLATI)


class Carta(Base):
    """Una carta in una stampa precisa, oppure un prodotto sigillato (`tipo`).

    È l'oggetto che ha scheda, prezzo e grafico. I sigillati (bustine, box...) stanno qui perché
    hanno tutto quello che serve (set, nome, immagine, prezzi per lingua, acquisti): la lingua
    conta, la condizione no (si trattano come "nuovi", NM), il codice carta è vuoto. Il catalogo
    delle carte mostra solo `tipo == "carta"`.
    """

    __tablename__ = "carte"
    __table_args__ = (
        CheckConstraint(
            "tipo IN ('carta', 'bustina', 'box', 'case', 'tin', 'mazzo')", name="tipo_valido"
        ),
    )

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
    tipo: Mapped[str] = mapped_column(
        String(20), default=TIPO_CARTA, server_default=TIPO_CARTA, index=True
    )
    # Esiste sia normale sia foil, con prezzi diversi (Lorcana): quelli foil stanno in PrezzoFoil.
    foil_a_parte: Mapped[bool] = mapped_column(default=False, server_default="false")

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
        Index("ix_prezzi_giornalieri_data", "data"),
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
    # Mediana delle 3 offerte più basse (app/prezzi/riepilogo.py): il "vale oggi". Vuoto nei
    # giorni importati prima del 28/10/2026: lì `valore` ripiega sulla mediana.
    prezzo_mercato: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))

    carta: Mapped[Carta] = relationship(back_populates="prezzi")

    @hybrid_property
    def valore(self) -> Decimal:
        """Quanto vale la carta quel giorno: il prezzo di mercato, o la mediana se manca."""
        return self.prezzo_mercato if self.prezzo_mercato is not None else self.prezzo_mediana

    @valore.inplace.expression
    @classmethod
    def _valore_sql(cls):
        return func.coalesce(cls.prezzo_mercato, cls.prezzo_mediana)


class PrezzoFoil(Base):
    """Prezzo della versione FOIL di una carta, per le carte che esistono anche normali
    (Carta.foil_a_parte). Sta a parte da PrezzoGiornaliero perché la foil può costare anche il
    triplo: chi legge i prezzi di una carta non deve mai trovarci quelli della foil. I campi sono
    come in PrezzoGiornaliero. Una carta che esiste solo foil (Enchanted...) qui non c'è: la foil è
    la carta, e i suoi prezzi stanno in PrezzoGiornaliero.
    """

    __tablename__ = "prezzi_foil"
    __table_args__ = (
        UniqueConstraint(
            "carta_id",
            "data",
            "lingua",
            "condizione_originale",
            "fonte",
            name="uq_prezzi_foil_chiave",
        ),
        CheckConstraint("n_offerte >= 0", name="n_offerte_non_negativo"),
        CheckConstraint("prezzo_min >= 0", name="prezzo_min_non_negativo"),
        Index("ix_prezzi_foil_carta_data", "carta_id", "data"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    carta_id: Mapped[int] = mapped_column(ForeignKey("carte.id"))
    data: Mapped[date] = mapped_column(Date)
    lingua: Mapped[str] = mapped_column(String(10))
    condizione: Mapped[str | None] = mapped_column(String(10))
    condizione_originale: Mapped[str] = mapped_column(String(40), default="")
    fonte: Mapped[str] = mapped_column(String(30))
    valuta: Mapped[str] = mapped_column(String(3), default="EUR")
    n_offerte: Mapped[int]
    prezzo_min: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    prezzo_mediana: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    prezzo_max: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    prezzo_mercato: Mapped[Decimal] = mapped_column(Numeric(12, 2))

    carta: Mapped[Carta] = relationship()

    @property
    def valore(self) -> Decimal:
        return self.prezzo_mercato


class PrezzoGradata(Base):
    """Prezzo di una carta GRADATA in un giorno, per lingua, società e voto (es. PSA 9).

    Sta a parte dai prezzi delle carte "raw" (PrezzoGiornaliero): una carta gradata vale molto di
    più e non va mai confusa con la stessa carta non gradata. Società e voto non sono un campo
    dell'offerta ma si leggono dalla descrizione scritta dal venditore (app/prezzi/gradate.py):
    le offerte di cui non si capisce non entrano. I campi dei prezzi sono come in PrezzoGiornaliero.
    """

    __tablename__ = "prezzi_gradate"
    __table_args__ = (
        UniqueConstraint(
            "carta_id",
            "data",
            "lingua",
            "societa",
            "voto",
            "fonte",
            name="uq_prezzi_gradate_chiave",
        ),
        CheckConstraint("n_offerte >= 0", name="n_offerte_non_negativo"),
        CheckConstraint("prezzo_min >= 0", name="prezzo_min_non_negativo"),
        CheckConstraint("voto >= 1 AND voto <= 10", name="voto_valido"),
        Index("ix_prezzi_gradate_carta_data", "carta_id", "data"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    carta_id: Mapped[int] = mapped_column(ForeignKey("carte.id"))
    data: Mapped[date] = mapped_column(Date)
    lingua: Mapped[str] = mapped_column(String(10))
    societa: Mapped[str] = mapped_column(String(20))  # PSA, BGS, CGC...
    voto: Mapped[Decimal] = mapped_column(Numeric(3, 1))  # 9, 9.5, 10
    fonte: Mapped[str] = mapped_column(String(30))
    valuta: Mapped[str] = mapped_column(String(3), default="EUR")
    n_offerte: Mapped[int]
    prezzo_min: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    prezzo_mediana: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    prezzo_max: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    prezzo_mercato: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))

    carta: Mapped[Carta] = relationship()

    @property
    def valore(self) -> Decimal:
        """Quanto vale quel giorno: il prezzo di mercato, o la mediana se manca."""
        return self.prezzo_mercato if self.prezzo_mercato is not None else self.prezzo_mediana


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


class Utente(Base):
    """Chi usa l'app. Accede con email e password (salvata solo come hash bcrypt)."""

    __tablename__ = "utenti"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    nome: Mapped[str | None] = mapped_column(String(100))
    password_hash: Mapped[str | None] = mapped_column(String(255))
    attivo: Mapped[bool] = mapped_column(default=True)
    creato_il: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Scelte del primo avvio: codici dei giochi (es. "onepiece") e delle lingue (es. "it", "ja").
    giochi: Mapped[list[str]] = mapped_column(JSON, default=list, server_default="[]")
    lingue_preferite: Mapped[list[str]] = mapped_column(JSON, default=list, server_default="[]")
    # Vuoto finché l'utente non ha finito il primo avvio: il frontend lo manda lì.
    onboarding_completato_il: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Ogni token porta questo numero: uscire o cambiare password lo aumenta e butta tutti i token
    # emessi prima (altrimenti un JWT resterebbe valido fino alla scadenza).
    versione_token: Mapped[int] = mapped_column(default=0, server_default="0")
    # Nome unico (sempre minuscolo, es. "redeipirati") per trovarsi e per i link /u/nome.
    # Vuoto finché l'utente non lo sceglie.
    username: Mapped[str | None] = mapped_column(String(20), unique=True)
    # Codice casuale del link d'invito personale; si rigenera per far smettere di funzionare
    # i link vecchi. Si crea la prima volta che serve.
    codice_invito: Mapped[str | None] = mapped_column(String(32), unique=True)
    # Quando e quale versione dei termini e dell'informativa ha accettato (prova del consenso).
    termini_accettati_il: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    versione_termini: Mapped[str | None] = mapped_column(String(20))

    privacy: Mapped["ImpostazioniPrivacy"] = relationship(
        back_populates="utente", cascade="all, delete-orphan", uselist=False
    )
    ubicazioni: Mapped[list["Ubicazione"]] = relationship(
        back_populates="utente", cascade="all, delete-orphan"
    )
    posizioni: Mapped[list["PosizionePortafoglio"]] = relationship(
        back_populates="utente", cascade="all, delete-orphan"
    )
    foto: Mapped["FotoProfilo | None"] = relationship(
        back_populates="utente", cascade="all, delete-orphan", uselist=False
    )
    # Cancellando l'account spariscono richieste, amicizie e blocchi, fatti e ricevuti.
    amicizie_chieste: Mapped[list["Amicizia"]] = relationship(
        back_populates="richiedente",
        foreign_keys="Amicizia.richiedente_id",
        cascade="all, delete-orphan",
    )
    amicizie_ricevute: Mapped[list["Amicizia"]] = relationship(
        back_populates="destinatario",
        foreign_keys="Amicizia.destinatario_id",
        cascade="all, delete-orphan",
    )
    blocchi_fatti: Mapped[list["Blocco"]] = relationship(
        back_populates="bloccante",
        foreign_keys="Blocco.bloccante_id",
        cascade="all, delete-orphan",
    )
    blocchi_ricevuti: Mapped[list["Blocco"]] = relationship(
        back_populates="bloccato",
        foreign_keys="Blocco.bloccato_id",
        cascade="all, delete-orphan",
    )


STATI_AMICIZIA = ("in_attesa", "accettata", "rifiutata")


class Amicizia(Base):
    """Una richiesta di amicizia e, se accettata, l'amicizia. Una sola riga per coppia.

    Annullare una richiesta o togliere un amico cancella la riga; una richiesta rifiutata resta
    (stato "rifiutata") per ricordare che chi l'ha fatta non può rifarla subito.
    """

    __tablename__ = "amicizie"
    __table_args__ = (
        CheckConstraint("richiedente_id <> destinatario_id", name="no_se_stessi"),
        CheckConstraint("stato IN ('in_attesa', 'accettata', 'rifiutata')", name="stato"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    richiedente_id: Mapped[int] = mapped_column(
        ForeignKey("utenti.id", ondelete="CASCADE"), index=True
    )
    destinatario_id: Mapped[int] = mapped_column(
        ForeignKey("utenti.id", ondelete="CASCADE"), index=True
    )
    stato: Mapped[str] = mapped_column(String(10), default="in_attesa", server_default="in_attesa")
    creata_il: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    aggiornata_il: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    richiedente: Mapped[Utente] = relationship(
        back_populates="amicizie_chieste", foreign_keys=[richiedente_id]
    )
    destinatario: Mapped[Utente] = relationship(
        back_populates="amicizie_ricevute", foreign_keys=[destinatario_id]
    )


class Blocco(Base):
    """`bloccante` ha bloccato `bloccato`: nessuna richiesta, nessun profilo, nessuna amicizia."""

    __tablename__ = "blocchi"
    __table_args__ = (CheckConstraint("bloccante_id <> bloccato_id", name="no_se_stessi"),)

    bloccante_id: Mapped[int] = mapped_column(
        ForeignKey("utenti.id", ondelete="CASCADE"), primary_key=True
    )
    bloccato_id: Mapped[int] = mapped_column(
        ForeignKey("utenti.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    creato_il: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    bloccante: Mapped[Utente] = relationship(
        back_populates="blocchi_fatti", foreign_keys=[bloccante_id]
    )
    bloccato: Mapped[Utente] = relationship(
        back_populates="blocchi_ricevuti", foreign_keys=[bloccato_id]
    )


class FotoProfilo(Base):
    """La foto profilo, già ritagliata e ricodificata (vedi app/foto_profilo.py).

    Sta nel database e non su disco: è piccola (qualche decina di KB) e così funziona uguale
    su qualsiasi hosting, senza un servizio per i file. `chiave` è casuale e cambia a ogni
    foto nuova: è l'indirizzo pubblico dell'immagine, impossibile da indovinare.
    """

    __tablename__ = "foto_profilo"

    utente_id: Mapped[int] = mapped_column(
        ForeignKey("utenti.id", ondelete="CASCADE"), primary_key=True
    )
    chiave: Mapped[str] = mapped_column(String(64), unique=True)
    tipo: Mapped[str] = mapped_column(String(40))
    contenuto: Mapped[bytes] = mapped_column(LargeBinary)
    aggiornata_il: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    utente: Mapped[Utente] = relationship(back_populates="foto")


# Chi può vedere un dato: solo il proprietario, i suoi amici, o chiunque (anche senza account).
LIVELLI_PRIVACY = ("io", "amici", "tutti")
VOCI_PRIVACY = ("valore_totale", "portafoglio", "acquisti", "wishlist", "doppioni", "attivita")


class ImpostazioniPrivacy(Base):
    """Chi vede cosa dell'utente. Tutto "io" (solo lui) finché non cambia idea, voce per voce.

    `acquisti` (quanto ha pagato) si vede solo insieme al portafoglio: senza le carte non c'è
    niente a cui attaccare i prezzi.
    """

    __tablename__ = "impostazioni_privacy"
    __table_args__ = tuple(
        CheckConstraint(f"{voce} IN ('io', 'amici', 'tutti')", name=f"{voce}_livello")
        for voce in VOCI_PRIVACY
    )

    utente_id: Mapped[int] = mapped_column(
        ForeignKey("utenti.id", ondelete="CASCADE"), primary_key=True
    )
    valore_totale: Mapped[str] = mapped_column(String(5), default="io", server_default="io")
    portafoglio: Mapped[str] = mapped_column(String(5), default="io", server_default="io")
    acquisti: Mapped[str] = mapped_column(String(5), default="io", server_default="io")
    wishlist: Mapped[str] = mapped_column(String(5), default="io", server_default="io")
    doppioni: Mapped[str] = mapped_column(String(5), default="io", server_default="io")
    attivita: Mapped[str] = mapped_column(String(5), default="io", server_default="io")

    utente: Mapped[Utente] = relationship(back_populates="privacy")


class Ubicazione(Base):
    """Dove sta fisicamente una carta: raccoglitore, scatola, cassaforte..."""

    __tablename__ = "ubicazioni"
    __table_args__ = (
        UniqueConstraint("utente_id", "nome", name="uq_ubicazioni_utente_nome"),
        CheckConstraint(
            "tipo IN ('raccoglitore', 'scatola', 'cassaforte', 'altro')", name="tipo_valido"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    utente_id: Mapped[int] = mapped_column(ForeignKey("utenti.id", ondelete="CASCADE"), index=True)
    nome: Mapped[str] = mapped_column(String(100))
    tipo: Mapped[str] = mapped_column(String(20), default="altro")
    note: Mapped[str | None] = mapped_column(Text)

    utente: Mapped[Utente] = relationship(back_populates="ubicazioni")
    posizioni: Mapped[list["PosizionePortafoglio"]] = relationship(back_populates="ubicazione")


class PosizionePortafoglio(Base):
    """Un acquisto: `quantita` copie della stessa carta, lingua e condizione, pagate insieme.

    Il costo è per copia (`costo_unitario`) più le `spese` accessorie totali dell'acquisto
    (spedizione, commissioni). Quante copie restano si ricava togliendo le vendite.
    `lingua` e `condizione` sono i codici di app/domain/dati (it, en... / NM, EX...); la
    condizione può essere vuota se non nota.
    """

    __tablename__ = "posizioni_portafoglio"
    __table_args__ = (
        CheckConstraint("quantita > 0", name="quantita_positiva"),
        CheckConstraint("costo_unitario >= 0", name="costo_non_negativo"),
        CheckConstraint("spese >= 0", name="spese_non_negative"),
        # Una carta gradata ha società E voto, una non gradata nessuno dei due.
        CheckConstraint("(societa_grading IS NULL) = (voto IS NULL)", name="grading_completo"),
        CheckConstraint("voto IS NULL OR (voto >= 1 AND voto <= 10)", name="voto_valido"),
        Index("ix_posizioni_portafoglio_utente_carta", "utente_id", "carta_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    utente_id: Mapped[int] = mapped_column(ForeignKey("utenti.id", ondelete="CASCADE"))
    carta_id: Mapped[int] = mapped_column(ForeignKey("carte.id"), index=True)
    ubicazione_id: Mapped[int | None] = mapped_column(
        ForeignKey("ubicazioni.id", ondelete="SET NULL"), index=True
    )
    quantita: Mapped[int]
    lingua: Mapped[str] = mapped_column(String(10))
    condizione: Mapped[str | None] = mapped_column(String(10))
    finitura: Mapped[str | None] = mapped_column(String(30))
    # Carta gradata: società (PSA, BGS...) e voto (9, 9.5, 10). Vuoti per carte e sigillati raw.
    societa_grading: Mapped[str | None] = mapped_column(String(20))
    voto: Mapped[Decimal | None] = mapped_column(Numeric(3, 1))
    costo_unitario: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    spese: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0"), server_default="0")
    valuta: Mapped[str] = mapped_column(String(3), default="EUR")
    # Trovata aprendo una bustina invece che comprata: costa zero e il valore è tutto guadagno.
    sbustata: Mapped[bool] = mapped_column(default=False, server_default="false")
    # La versione foil di una carta che esiste anche normale: si valuta con PrezzoFoil.
    foil: Mapped[bool] = mapped_column(default=False, server_default="false")
    data_acquisto: Mapped[date | None] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(Text)
    creato_il: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    utente: Mapped[Utente] = relationship(back_populates="posizioni")
    carta: Mapped[Carta] = relationship()
    ubicazione: Mapped[Ubicazione | None] = relationship(back_populates="posizioni")
    vendite: Mapped[list["Vendita"]] = relationship(
        back_populates="posizione", cascade="all, delete-orphan"
    )


class Vendita(Base):
    """Una vendita realizzata di `quantita` copie di una posizione.

    `spese` sono le commissioni e la spedizione a carico di chi vende, in totale. Il guadagno
    è quantita * prezzo_unitario - spese - il costo delle copie vendute.
    Che le copie vendute non superino quelle acquistate lo controlla l'applicazione.
    """

    __tablename__ = "vendite"
    __table_args__ = (
        CheckConstraint("quantita > 0", name="quantita_positiva"),
        CheckConstraint("prezzo_unitario >= 0", name="prezzo_non_negativo"),
        CheckConstraint("spese >= 0", name="spese_non_negative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    posizione_id: Mapped[int] = mapped_column(
        ForeignKey("posizioni_portafoglio.id", ondelete="CASCADE"), index=True
    )
    quantita: Mapped[int]
    prezzo_unitario: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    spese: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0"), server_default="0")
    valuta: Mapped[str] = mapped_column(String(3), default="EUR")
    data_vendita: Mapped[date] = mapped_column(Date)
    piattaforma: Mapped[str | None] = mapped_column(String(30))  # es. vinted_it, ebay_it
    note: Mapped[str | None] = mapped_column(Text)

    posizione: Mapped[PosizionePortafoglio] = relationship(back_populates="vendite")


class DesiderioWishlist(Base):
    """Una carta che l'utente vuole, con il prezzo a cui la comprerebbe.

    `lingua` vuota = qualsiasi lingua (vale la più economica); `condizione` vuota = Near Mint.
    `foil` = vuole la versione foil di una carta che esiste anche normale (Carta.foil_a_parte).
    """

    __tablename__ = "wishlist"
    __table_args__ = (
        CheckConstraint("prezzo_target IS NULL OR prezzo_target >= 0", name="target_positivo"),
        Index("ix_wishlist_utente", "utente_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    utente_id: Mapped[int] = mapped_column(ForeignKey("utenti.id", ondelete="CASCADE"))
    carta_id: Mapped[int] = mapped_column(ForeignKey("carte.id"))
    lingua: Mapped[str | None] = mapped_column(String(10))
    condizione: Mapped[str | None] = mapped_column(String(10))
    foil: Mapped[bool] = mapped_column(default=False, server_default="false")
    prezzo_target: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    note: Mapped[str | None] = mapped_column(Text)
    creato_il: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Ultimo avviso "sotto target" inviato, e a che prezzo: evita di ripetere lo stesso avviso
    # ogni giorno. Si azzera quando il prezzo torna sopra il target o il target cambia.
    avvisato_il: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    prezzo_avvisato: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))

    carta: Mapped[Carta] = relationship()


class PreferenzeNotifiche(Base):
    """Quali avvisi vuole l'utente e dove. Senza riga valgono i valori predefiniti."""

    __tablename__ = "preferenze_notifiche"

    utente_id: Mapped[int] = mapped_column(
        ForeignKey("utenti.id", ondelete="CASCADE"), primary_key=True
    )
    # Avvisi quando una carta della wishlist scende sotto il prezzo target
    avvisi_prezzo: Mapped[bool] = mapped_column(default=True, server_default="true")
    # Un nuovo avviso se, già sotto target, scende ancora di almeno il 10%
    nuovi_ribassi: Mapped[bool] = mapped_column(default=True, server_default="true")
    # Canali: notifica sul telefono/browser e email
    push: Mapped[bool] = mapped_column(default=True, server_default="true")
    email: Mapped[bool] = mapped_column(default=False, server_default="false")
    # Avvisi tra amici, un interruttore per tipo
    amicizie: Mapped[bool] = mapped_column(default=True, server_default="true")
    scambi: Mapped[bool] = mapped_column(default=True, server_default="true")
    doppioni_amici: Mapped[bool] = mapped_column(default=True, server_default="true")


class IscrizionePush(Base):
    """Un dispositivo (browser o app installata) che riceve le notifiche push dell'utente.

    `endpoint`, `p256dh` e `auth` sono quelli dati dal browser (PushSubscription): l'endpoint
    è l'indirizzo del servizio push del browser, le chiavi cifrano il contenuto.
    """

    __tablename__ = "iscrizioni_push"
    __table_args__ = (Index("ix_iscrizioni_push_utente", "utente_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    utente_id: Mapped[int] = mapped_column(ForeignKey("utenti.id", ondelete="CASCADE"))
    endpoint: Mapped[str] = mapped_column(String(1000), unique=True)
    p256dh: Mapped[str] = mapped_column(String(200))
    auth: Mapped[str] = mapped_column(String(100))
    dispositivo: Mapped[str | None] = mapped_column(String(200))  # es. "Chrome su Android"
    creata_il: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Notifica(Base):
    """Un avviso mostrato nell'app (la campanella), anche quando la push non arriva."""

    __tablename__ = "notifiche"
    __table_args__ = (Index("ix_notifiche_utente_creata", "utente_id", "creata_il"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    utente_id: Mapped[int] = mapped_column(ForeignKey("utenti.id", ondelete="CASCADE"))
    tipo: Mapped[str] = mapped_column(String(30))  # es. "prezzo", "prova"
    titolo: Mapped[str] = mapped_column(String(200))
    testo: Mapped[str] = mapped_column(String(500))
    url: Mapped[str | None] = mapped_column(String(300))  # pagina dell'app da aprire
    carta_id: Mapped[int | None] = mapped_column(ForeignKey("carte.id", ondelete="SET NULL"))
    letta_il: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    creata_il: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Gli avvisi di uno stesso amico e tipo, finché non letti, restano una notifica sola:
    # `gruppo` li lega (es. "doppioni:12") e `n` conta quanti eventi contiene.
    gruppo: Mapped[str | None] = mapped_column(String(80))
    n: Mapped[int] = mapped_column(default=1, server_default="1")

    carta: Mapped[Carta | None] = relationship()


class CondivisioneFiera(Base):
    """Il link pubblico alla lista fiera (doppioni e cercati) di un utente.

    Chi ha il link vede nickname, doppioni e cercati con il prezzo di oggi: mai costi d'acquisto
    né prezzi target. `token` è casuale e impossibile da indovinare; rigenerarlo o togliere la
    riga rende inutile il link vecchio.
    """

    __tablename__ = "condivisioni_fiera"

    utente_id: Mapped[int] = mapped_column(
        ForeignKey("utenti.id", ondelete="CASCADE"), primary_key=True
    )
    token: Mapped[str] = mapped_column(String(64), unique=True)
    creata_il: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    utente: Mapped[Utente] = relationship()


class RicercaVinted(Base):
    """Quando un codice carta è stato cercato su Vinted l'ultima volta (scansione per codice).

    Serve a riprendere la scansione da dove si era fermata e a rifare per primi i codici
    cercati da più tempo.
    """

    __tablename__ = "ricerche_vinted"

    codice: Mapped[str] = mapped_column(String(40), primary_key=True)  # es. OP01-051, P-041
    ultima_ricerca: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    pagine_lette: Mapped[int] = mapped_column(default=0)
    annunci_visti: Mapped[int] = mapped_column(default=0)


class RicercaEbay(Base):
    """Quando un codice carta è stato cercato su eBay.it l'ultima volta (API Browse).

    Serve a rispettare il limite di chiamate al giorno: ogni giro cerca per primi i codici mai
    cercati (dal più caro) e poi quelli cercati da più tempo.
    """

    __tablename__ = "ricerche_ebay"

    codice: Mapped[str] = mapped_column(String(40), primary_key=True)  # es. OP01-051
    ultima_ricerca: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    chiamate: Mapped[int] = mapped_column(default=0)
    annunci_visti: Mapped[int] = mapped_column(default=0)


STATI_SCAMBIO = ("inviata", "controproposta", "accettata", "rifiutata", "annullata")
STATI_SCAMBIO_APERTI = ("inviata", "controproposta")


class Scambio(Base):
    """Una proposta di scambio tra due amici: carte date, carte ricevute ed eventuale conguaglio.

    `turno_id` è chi deve rispondere (accettare, rifiutare o fare una controproposta); l'altro
    può solo annullare. Il conguaglio è sempre >= 0 e lo paga `conguaglio_da_id` all'altro.
    L'app registra solo l'accordo: pagamento e spedizione li gestiscono i due amici.
    """

    __tablename__ = "scambi"
    __table_args__ = (
        CheckConstraint("proponente_id <> destinatario_id", name="no_se_stessi"),
        CheckConstraint(
            "stato IN ('inviata', 'controproposta', 'accettata', 'rifiutata', 'annullata')",
            name="stato",
        ),
        CheckConstraint("conguaglio >= 0", name="conguaglio_positivo"),
        Index("ix_scambi_proponente", "proponente_id"),
        Index("ix_scambi_destinatario", "destinatario_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    proponente_id: Mapped[int] = mapped_column(ForeignKey("utenti.id", ondelete="CASCADE"))
    destinatario_id: Mapped[int] = mapped_column(ForeignKey("utenti.id", ondelete="CASCADE"))
    stato: Mapped[str] = mapped_column(String(15), default="inviata", server_default="inviata")
    turno_id: Mapped[int | None] = mapped_column(ForeignKey("utenti.id", ondelete="CASCADE"))
    conguaglio: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0"), server_default="0"
    )
    conguaglio_da_id: Mapped[int | None] = mapped_column(
        ForeignKey("utenti.id", ondelete="CASCADE")
    )
    nota: Mapped[str | None] = mapped_column(String(500))
    creato_il: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    aggiornato_il: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    concluso_il: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    proponente: Mapped[Utente] = relationship(foreign_keys=[proponente_id])
    destinatario: Mapped[Utente] = relationship(foreign_keys=[destinatario_id])
    carte: Mapped[list["CartaScambio"]] = relationship(
        back_populates="scambio", cascade="all, delete-orphan", order_by="CartaScambio.id"
    )
    eventi: Mapped[list["EventoScambio"]] = relationship(
        back_populates="scambio", cascade="all, delete-orphan", order_by="EventoScambio.id"
    )


class CartaScambio(Base):
    """Una carta dentro uno scambio: chi la dà, quale (carta, lingua, condizione) e quante.

    `valore_unitario` è il prezzo di mercato del giorno in cui lo scambio è stato accettato:
    da lì si calcolano il prezzo di vendita per chi la dà e il costo per chi la riceve.
    """

    __tablename__ = "carte_scambio"
    __table_args__ = (CheckConstraint("quantita > 0", name="quantita_positiva"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    scambio_id: Mapped[int] = mapped_column(ForeignKey("scambi.id", ondelete="CASCADE"), index=True)
    da_utente_id: Mapped[int] = mapped_column(ForeignKey("utenti.id", ondelete="CASCADE"))
    carta_id: Mapped[int] = mapped_column(ForeignKey("carte.id"))
    lingua: Mapped[str] = mapped_column(String(10))
    condizione: Mapped[str | None] = mapped_column(String(10))
    foil: Mapped[bool] = mapped_column(default=False, server_default="false")
    quantita: Mapped[int]
    valore_unitario: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))

    scambio: Mapped[Scambio] = relationship(back_populates="carte")
    carta: Mapped[Carta] = relationship()


class EventoScambio(Base):
    """Lo storico di uno scambio: chi ha proposto, controproposto, accettato, rifiutato..."""

    __tablename__ = "eventi_scambio"

    id: Mapped[int] = mapped_column(primary_key=True)
    scambio_id: Mapped[int] = mapped_column(ForeignKey("scambi.id", ondelete="CASCADE"), index=True)
    utente_id: Mapped[int] = mapped_column(ForeignKey("utenti.id", ondelete="CASCADE"))
    azione: Mapped[str] = mapped_column(String(15))  # come gli stati dello scambio
    creato_il: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    scambio: Mapped[Scambio] = relationship(back_populates="eventi")
