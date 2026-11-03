"""API di accesso: registrazione, accesso, uscita, recupero password, profilo, primo avvio
(onboarding) e privacy.

Le API private (portafoglio, ubicazioni...) si proteggono con `Depends(utente_corrente)`.
Il catalogo e i prezzi sono pubblici di proposito: sono gli stessi per tutti.
"""

import json
import re
import secrets
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
    status,
)
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.carte import get_db
from app.db.modelli import VOCI_PRIVACY, FotoProfilo, Gioco, ImpostazioniPrivacy, Utente
from app.foto_profilo import MAX_BYTE, TIPO_USCITA, FotoNonValida, prepara
from app.inviti import ci_sono_blocchi, collega_come_amici, utente_da_codice
from app.legale import VERSIONE_TERMINI, esporta_dati
from app.limite import Contatori, get_contatori, limite_utente, secondi_di_attesa
from app.nome_utente import NomeUtenteNonValido
from app.nome_utente import controlla as controlla_nome_utente
from app.posta import InviaReset, get_invia_reset
from app.sicurezza import (
    MAX_BYTE_PASSWORD,
    crea_token,
    crea_token_reset,
    hash_password,
    leggi_token,
    leggi_token_reset,
    verifica_password,
)

router = APIRouter(prefix="/api/accesso", tags=["accesso"])
# Le foto profilo si leggono senza token (un <img> non può mandarlo): l'indirizzo è casuale.
router_foto = APIRouter(prefix="/api/foto", tags=["accesso"])

MIN_CARATTERI_NOME = 2
MAX_CARATTERI_NOME = 30

# Limiti ai tentativi. Si contano i tentativi falliti di accesso per coppia email+IP (poco, così
# chi sbaglia da solo si blocca presto ma nessuno può chiudere fuori un altro da un altro IP),
# per IP in generale e per email da qualunque IP (più larghi, contro chi prova da molti posti).
FINESTRA_ACCESSO = 15 * 60
MAX_ACCESSI_COPPIA = 5
MAX_ACCESSI_IP = 30
MAX_ACCESSI_EMAIL = 20
FINESTRA_RECUPERO = 60 * 60
MAX_RECUPERI_IP = 10
MAX_RECUPERI_EMAIL = 3


def _ip(richiesta: Request) -> str:
    # Dietro un proxy qui ci sarebbe l'IP del proxy: in produzione va configurato uvicorn con
    # --proxy-headers e gli indirizzi fidati, altrimenti il limite per IP vale per tutti insieme.
    return richiesta.client.host if richiesta.client else "sconosciuto"


MIN_CARATTERI_PASSWORD = 8
LINGUE_AMMESSE = ("it", "en", "ja", "fr", "de", "es", "zh", "ko", "pt")

# Controllo volutamente semplice: la verifica vera di un'email è mandarci un messaggio.
_FORMA_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _controlla_password(password: str) -> str:
    if len(password) < MIN_CARATTERI_PASSWORD:
        raise ValueError(f"La password deve avere almeno {MIN_CARATTERI_PASSWORD} caratteri.")
    if len(password.encode("utf-8")) > MAX_BYTE_PASSWORD:
        raise ValueError("La password è troppo lunga (massimo 72 byte).")
    return password


def _normalizza_email(email: str) -> str:
    email = email.strip().lower()
    if not _FORMA_EMAIL.match(email):
        raise ValueError("Email non valida.")
    return email


class DatiRegistrazione(BaseModel):
    email: str = Field(max_length=254)
    password: str
    nome: str | None = Field(default=None, max_length=100)
    # Codice del link d'invito di un amico: chi si registra da lì ne diventa subito amico.
    invito: str | None = Field(default=None, max_length=64)
    # Accettazione di termini d'uso e informativa privacy: senza, niente account.
    consenso: bool = False

    @field_validator("email")
    @classmethod
    def _email(cls, email: str) -> str:
        return _normalizza_email(email)

    @field_validator("password")
    @classmethod
    def _password(cls, password: str) -> str:
        return _controlla_password(password)

    @field_validator("nome")
    @classmethod
    def _nome(cls, nome: str | None) -> str | None:
        return (nome or "").strip() or None


class DatiAccesso(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=1024)

    @field_validator("email")
    @classmethod
    def _email(cls, email: str) -> str:
        return email.strip().lower()


Livello = Literal["io", "amici", "tutti"]


class Privacy(BaseModel):
    """Per ogni dato, chi lo vede: solo io, i miei amici, tutti. Di partenza tutto "io"."""

    valore_totale: Livello = "io"
    portafoglio: Livello = "io"
    acquisti: Livello = "io"
    wishlist: Livello = "io"
    doppioni: Livello = "io"
    attivita: Livello = "io"


class DatiPrimoAvvio(BaseModel):
    giochi: list[str] = Field(min_length=1, max_length=20)
    lingue: list[str] = Field(default_factory=list, max_length=len(LINGUE_AMMESSE))
    privacy: Privacy = Field(default_factory=Privacy)

    @field_validator("lingue")
    @classmethod
    def _lingue(cls, lingue: list[str]) -> list[str]:
        sconosciute = [lingua for lingua in lingue if lingua not in LINGUE_AMMESSE]
        if sconosciute:
            raise ValueError(f"Lingue non riconosciute: {', '.join(sconosciute)}.")
        return list(dict.fromkeys(lingue))


class Profilo(BaseModel):
    id: int
    email: str
    nome: str | None
    # Il nome unico (senza @), None finché non l'ha scelto.
    username: str | None = None
    giochi: list[str]
    lingue: list[str]
    privacy: Privacy
    onboarding_completato: bool
    # Percorso dell'immagine sul backend (es. /api/foto/abc...), oppure None se non c'è.
    foto_url: str | None = None


class DatiNome(BaseModel):
    """Il nome che si vede nell'app (il "nickname")."""

    nome: str

    @field_validator("nome")
    @classmethod
    def _nome(cls, nome: str) -> str:
        nome = " ".join(nome.split())  # niente spazi doppi o a capo
        if len(nome) < MIN_CARATTERI_NOME:
            raise ValueError(f"Il nickname deve avere almeno {MIN_CARATTERI_NOME} caratteri.")
        if len(nome) > MAX_CARATTERI_NOME:
            raise ValueError(f"Il nickname può avere al massimo {MAX_CARATTERI_NOME} caratteri.")
        if any(not c.isprintable() for c in nome):
            raise ValueError("Il nickname contiene caratteri non validi.")
        return nome


class DatiNomeUtente(BaseModel):
    username: str


class DisponibilitaNomeUtente(BaseModel):
    username: str
    disponibile: bool
    # Perché non va bene (forma, riservato, già preso...), pronto da mostrare.
    motivo: str | None = None


class RispostaAccesso(BaseModel):
    token: str
    utente: Profilo


def _profilo(utente: Utente) -> Profilo:
    p = utente.privacy
    return Profilo(
        id=utente.id,
        email=utente.email,
        nome=utente.nome,
        username=utente.username,
        giochi=utente.giochi or [],
        lingue=utente.lingue_preferite or [],
        privacy=Privacy(**{voce: getattr(p, voce) for voce in VOCI_PRIVACY}) if p else Privacy(),
        onboarding_completato=utente.onboarding_completato_il is not None,
        foto_url=f"/api/foto/{utente.foto.chiave}" if utente.foto else None,
    )


def utente_corrente(
    authorization: Annotated[str | None, Header()] = None,
    db: Session = Depends(get_db),
    contatori: Contatori = Depends(get_contatori),
) -> Utente:
    """L'utente del token nell'intestazione Authorization, altrimenti 401.

    Chi è loggato ha anche un limite di richieste al minuto, suo e non condiviso con gli altri.
    """
    non_autorizzato = HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        "Accesso richiesto o scaduto.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    schema, _, token = (authorization or "").partition(" ")
    if schema.lower() != "bearer" or not token:
        raise non_autorizzato
    letto = leggi_token(token.strip())
    utente = db.get(Utente, letto[0]) if letto is not None else None
    # La versione deve coincidere: dopo l'uscita o un cambio password i token vecchi non valgono.
    if utente is None or not utente.attivo or letto[1] != utente.versione_token:
        raise non_autorizzato
    limite_utente(contatori, utente.id)
    return utente


@router.post("/registrati", response_model=RispostaAccesso, status_code=status.HTTP_201_CREATED)
def registrati(dati: DatiRegistrazione, db: Session = Depends(get_db)):
    if not dati.consenso:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Per creare l'account devi accettare i termini d'uso e l'informativa privacy.",
        )
    if db.scalar(select(Utente.id).where(func.lower(Utente.email) == dati.email)) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Esiste già un account con questa email.")
    utente = Utente(
        email=dati.email,
        nome=dati.nome,
        password_hash=hash_password(dati.password),
        privacy=ImpostazioniPrivacy(),  # tutto privato di partenza
        termini_accettati_il=datetime.now(UTC),
        versione_termini=VERSIONE_TERMINI,
    )
    db.add(utente)
    db.flush()
    if dati.invito:
        # Un invito sbagliato o vecchio non deve impedire di registrarsi: si ignora.
        invitante = utente_da_codice(db, dati.invito)
        if invitante is not None and not ci_sono_blocchi(db, utente.id, invitante.id):
            collega_come_amici(db, invitante.id, utente.id)
    db.commit()
    db.refresh(utente)
    return RispostaAccesso(
        token=crea_token(utente.id, versione=utente.versione_token), utente=_profilo(utente)
    )


def _troppi_tentativi(attesa: int) -> HTTPException:
    minuti = max(1, -(-attesa // 60))
    return HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS,
        f"Troppi tentativi. Riprova tra {minuti} minut{'o' if minuti == 1 else 'i'}.",
        headers={"Retry-After": str(attesa)},
    )


@router.post("/accedi", response_model=RispostaAccesso)
def accedi(
    dati: DatiAccesso,
    richiesta: Request,
    db: Session = Depends(get_db),
    contatori: Contatori = Depends(get_contatori),
):
    ip = _ip(richiesta)
    chiavi = [
        (f"accesso:coppia:{dati.email}:{ip}", MAX_ACCESSI_COPPIA),
        (f"accesso:ip:{ip}", MAX_ACCESSI_IP),
        (f"accesso:email:{dati.email}", MAX_ACCESSI_EMAIL),
    ]
    attesa = secondi_di_attesa(contatori, chiavi)
    if attesa:
        raise _troppi_tentativi(attesa)

    utente = db.scalar(select(Utente).where(func.lower(Utente.email) == dati.email))
    # Si verifica sempre la password (anche senza utente) e il messaggio è uno solo:
    # chi prova non scopre se l'email è registrata.
    password_giusta = verifica_password(dati.password, utente.password_hash if utente else None)
    if utente is None or not password_giusta or not utente.attivo:
        for chiave, _ in chiavi:
            contatori.aggiungi(chiave, FINESTRA_ACCESSO)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Email o password non corrette.")
    contatori.azzera(chiavi[0][0])
    return RispostaAccesso(
        token=crea_token(utente.id, versione=utente.versione_token), utente=_profilo(utente)
    )


@router.post("/esci", status_code=status.HTTP_204_NO_CONTENT)
def esci(utente: Utente = Depends(utente_corrente), db: Session = Depends(get_db)):
    """Esce davvero: il token usato (e ogni altro token già emesso) smette di valere."""
    utente.versione_token += 1
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


class DatiEmail(BaseModel):
    email: str = Field(max_length=254)

    @field_validator("email")
    @classmethod
    def _email(cls, email: str) -> str:
        return email.strip().lower()


class DatiReimpostazione(BaseModel):
    token: str = Field(max_length=2000)
    password: str

    @field_validator("password")
    @classmethod
    def _password(cls, password: str) -> str:
        return _controlla_password(password)


class Messaggio(BaseModel):
    messaggio: str


@router.post(
    "/password-dimenticata", response_model=Messaggio, status_code=status.HTTP_202_ACCEPTED
)
def password_dimenticata(
    dati: DatiEmail,
    richiesta: Request,
    sfondo: BackgroundTasks,
    db: Session = Depends(get_db),
    contatori: Contatori = Depends(get_contatori),
    invia: InviaReset = Depends(get_invia_reset),
):
    """Manda per email il link per reimpostare la password.

    La risposta è sempre la stessa, esista o no l'account, e l'invio avviene dopo la risposta:
    chi chiede non scopre quali email sono registrate.
    """
    ip = _ip(richiesta)
    chiave_ip, chiave_email = f"recupero:ip:{ip}", f"recupero:email:{dati.email}"
    attesa_ip = secondi_di_attesa(contatori, [(chiave_ip, MAX_RECUPERI_IP)])
    if attesa_ip:
        raise _troppi_tentativi(attesa_ip)
    email_al_limite = bool(secondi_di_attesa(contatori, [(chiave_email, MAX_RECUPERI_EMAIL)]))
    contatori.aggiungi(chiave_ip, FINESTRA_RECUPERO)
    contatori.aggiungi(chiave_email, FINESTRA_RECUPERO)

    utente = db.scalar(select(Utente).where(func.lower(Utente.email) == dati.email))
    if utente is not None and utente.attivo and not email_al_limite:
        sfondo.add_task(invia, utente.email, crea_token_reset(utente.id, utente.versione_token))
    return Messaggio(messaggio="Se c'è un account con questa email, ti abbiamo scritto.")


@router.post("/reimposta-password", status_code=status.HTTP_204_NO_CONTENT)
def reimposta_password(
    dati: DatiReimpostazione,
    richiesta: Request,
    db: Session = Depends(get_db),
    contatori: Contatori = Depends(get_contatori),
):
    """Imposta la nuova password con il token arrivato per email. Il token vale una volta sola."""
    chiave_ip = f"reimposta:ip:{_ip(richiesta)}"
    attesa = secondi_di_attesa(contatori, [(chiave_ip, MAX_RECUPERI_IP)])
    if attesa:
        raise _troppi_tentativi(attesa)
    contatori.aggiungi(chiave_ip, FINESTRA_RECUPERO)

    non_valido = HTTPException(status.HTTP_400_BAD_REQUEST, "Il link non è valido o è scaduto.")
    letto = leggi_token_reset(dati.token)
    utente = db.get(Utente, letto[0]) if letto is not None else None
    if utente is None or not utente.attivo or letto[1] != utente.versione_token:
        raise non_valido
    utente.password_hash = hash_password(dati.password)
    # Aumentare la versione chiude le sessioni aperte e rende inutilizzabile questo stesso link.
    utente.versione_token += 1
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/io", response_model=Profilo)
def io(utente: Utente = Depends(utente_corrente)):
    return _profilo(utente)


@router.put("/io/primo-avvio", response_model=Profilo)
def primo_avvio(
    dati: DatiPrimoAvvio,
    utente: Utente = Depends(utente_corrente),
    db: Session = Depends(get_db),
):
    esistenti = set(db.scalars(select(Gioco.codice).where(Gioco.codice.in_(dati.giochi))))
    sconosciuti = [g for g in dati.giochi if g not in esistenti]
    if sconosciuti:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Giochi non presenti nel catalogo: {', '.join(sconosciuti)}.",
        )
    utente.giochi = list(dict.fromkeys(dati.giochi))
    utente.lingue_preferite = dati.lingue
    if utente.privacy is None:
        utente.privacy = ImpostazioniPrivacy()
    for campo, valore in dati.privacy.model_dump().items():
        setattr(utente.privacy, campo, valore)
    if utente.onboarding_completato_il is None:
        utente.onboarding_completato_il = datetime.now(UTC)
    db.commit()
    db.refresh(utente)
    return _profilo(utente)


@router.put("/io/privacy", response_model=Profilo)
def aggiorna_privacy(
    dati: Privacy,
    utente: Utente = Depends(utente_corrente),
    db: Session = Depends(get_db),
):
    """Cosa del portafoglio possono vedere gli altri. Tutto privato finché l'utente non sceglie."""
    if utente.privacy is None:
        utente.privacy = ImpostazioniPrivacy()
    for campo, valore in dati.model_dump().items():
        setattr(utente.privacy, campo, valore)
    db.commit()
    db.refresh(utente)
    return _profilo(utente)


def _verifica_nome_utente(db: Session, nome: str, utente: Utente) -> str:
    """Il nome normalizzato se è valido e libero (o già mio), altrimenti NomeUtenteNonValido."""
    nome = controlla_nome_utente(nome)
    occupato = db.scalar(select(Utente.id).where(Utente.username == nome, Utente.id != utente.id))
    if occupato is not None:
        raise NomeUtenteNonValido("Questo nome utente è già preso.")
    return nome


@router.get("/nome-utente/disponibile", response_model=DisponibilitaNomeUtente)
def nome_utente_disponibile(
    nome: str = Query(max_length=60),
    utente: Utente = Depends(utente_corrente),
    db: Session = Depends(get_db),
):
    """Per il "è libero?" mentre si scrive. Serve l'accesso (e conta nel limite di richieste)
    perché non diventi un modo per elencare i nomi degli altri."""
    try:
        valido = _verifica_nome_utente(db, nome, utente)
    except NomeUtenteNonValido as errore:
        return DisponibilitaNomeUtente(username=nome, disponibile=False, motivo=str(errore))
    return DisponibilitaNomeUtente(username=valido, disponibile=True)


@router.put("/io/nome-utente", response_model=Profilo)
def imposta_nome_utente(
    dati: DatiNomeUtente,
    utente: Utente = Depends(utente_corrente),
    db: Session = Depends(get_db),
):
    try:
        utente.username = _verifica_nome_utente(db, dati.username, utente)
    except NomeUtenteNonValido as errore:
        preso = "già preso" in str(errore)
        codice = status.HTTP_409_CONFLICT if preso else status.HTTP_422_UNPROCESSABLE_CONTENT
        raise HTTPException(codice, str(errore)) from errore
    try:
        db.commit()
    except IntegrityError as errore:  # qualcuno l'ha preso un attimo prima
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Questo nome utente è già preso.") from errore
    db.refresh(utente)
    return _profilo(utente)


@router.put("/io/nome", response_model=Profilo)
def cambia_nome(
    dati: DatiNome,
    utente: Utente = Depends(utente_corrente),
    db: Session = Depends(get_db),
):
    utente.nome = dati.nome
    db.commit()
    db.refresh(utente)
    return _profilo(utente)


@router.put("/io/foto", response_model=Profilo)
async def carica_foto(
    richiesta: Request,
    utente: Utente = Depends(utente_corrente),
    db: Session = Depends(get_db),
):
    """La foto arriva come corpo della richiesta (i byte dell'immagine), come l'import CSV."""
    dichiarata = richiesta.headers.get("content-length")
    if dichiarata and dichiarata.isdigit() and int(dichiarata) > MAX_BYTE:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE, "La foto è troppo pesante (massimo 5 MB)."
        )
    try:
        pronta = prepara(await richiesta.body())
    except FotoNonValida as errore:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(errore)) from None

    # Chiave nuova a ogni foto: l'indirizzo vecchio smette di funzionare e i browser non
    # mostrano la foto precedente rimasta in cache.
    chiave = secrets.token_urlsafe(24)
    if utente.foto is None:
        utente.foto = FotoProfilo(chiave=chiave, tipo=TIPO_USCITA, contenuto=pronta)
    else:
        utente.foto.chiave = chiave
        utente.foto.tipo = TIPO_USCITA
        utente.foto.contenuto = pronta
    db.commit()
    db.refresh(utente)
    return _profilo(utente)


@router.delete("/io/foto", response_model=Profilo)
def togli_foto(utente: Utente = Depends(utente_corrente), db: Session = Depends(get_db)):
    if utente.foto is not None:
        db.delete(utente.foto)
        db.commit()
        db.refresh(utente)
    return _profilo(utente)


@router_foto.get("/{chiave}")
def foto(chiave: str, db: Session = Depends(get_db)):
    trovata = db.scalar(select(FotoProfilo).where(FotoProfilo.chiave == chiave))
    if trovata is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Foto non trovata.")
    return Response(
        content=trovata.contenuto,
        media_type=trovata.tipo,
        # La chiave cambia a ogni foto: questo indirizzo non cambierà mai contenuto.
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )


# ---------- i tuoi dati: esportazione ed eliminazione dell'account ----------


class DatiEliminazione(BaseModel):
    password: str = Field(max_length=MAX_BYTE_PASSWORD)


@router.get("/io/dati")
def scarica_i_miei_dati(
    utente: Utente = Depends(utente_corrente),
    db: Session = Depends(get_db),
    contatori: Contatori = Depends(get_contatori),
):
    """Tutti i dati dell'utente in un file JSON (diritto di accesso e portabilità, GDPR)."""
    limite_utente(contatori, utente.id)
    contenuto = json.dumps(jsonable_encoder(esporta_dati(db, utente)), ensure_ascii=False, indent=2)
    return Response(
        content=contenuto,
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="doki-doki-i-miei-dati.json"'},
    )


@router.delete("/io", status_code=status.HTTP_204_NO_CONTENT)
def elimina_account(
    dati: DatiEliminazione,
    utente: Utente = Depends(utente_corrente),
    db: Session = Depends(get_db),
    contatori: Contatori = Depends(get_contatori),
):
    """Cancella l'account e tutti i suoi dati, subito e per sempre (diritto all'oblio, GDPR).

    Chiede la password: un telefono lasciato aperto non deve bastare. Spariscono anche amicizie,
    scambi e notifiche; gli altri utenti non perdono niente di loro.
    """
    limite_utente(contatori, utente.id)
    chiave = f"elimina:{utente.id}"
    fatti, attesa = contatori.conta(chiave)
    if fatti >= MAX_ACCESSI_COPPIA:
        raise _troppi_tentativi(attesa)
    if utente.password_hash is None or not verifica_password(dati.password, utente.password_hash):
        contatori.aggiungi(chiave, FINESTRA_ACCESSO)
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Password non corretta.")
    db.delete(utente)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
