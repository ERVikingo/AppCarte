"""Regole del nome utente (@redeipirati): forma, nomi riservati e parole vietate.

Si salva sempre in minuscolo, così "RedeiPirati" e "redeipirati" sono lo stesso nome.
"""

import re

MIN_CARATTERI = 3
MAX_CARATTERI = 20

_FORMA = re.compile(r"^[a-z0-9_]+$")

# Nomi che potrebbero far credere di parlare con l'app, o che sono percorsi del sito.
RISERVATI = frozenset(
    {
        "admin",
        "administrator",
        "amministratore",
        "moderatore",
        "mod",
        "staff",
        "root",
        "system",
        "sistema",
        "ufficiale",
        "official",
        "supporto",
        "support",
        "assistenza",
        "help",
        "aiuto",
        "info",
        "api",
        "app",
        "carte",
        "carta",
        "classifica",
        "scambi",
        "scambio",
        "tcg",
        "onepiece",
        "lorcana",
        "accedi",
        "registrati",
        "esci",
        "profilo",
        "portafoglio",
        "wishlist",
        "fiera",
        "amici",
        "impostazioni",
        "benvenuto",
        "null",
        "undefined",
        "anonimo",
        "me",
        "io",
    }
)

# Parole offensive: si cercano anche dentro il nome, dopo aver tolto i "_" e sostituito i numeri
# usati al posto delle lettere (n1gg3r -> nigger).
PAROLE_VIETATE = (
    "nigger",
    "nigga",
    "faggot",
    "fuck",
    "shit",
    "cunt",
    "rape",
    "nazi",
    "hitler",
    "cazzo",
    "merda",
    "puttana",
    "troia",
    "stronzo",
    "negro",
    "frocio",
    "minchia",
    "vaffanculo",
)

_SOSTITUZIONI = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t"})


class NomeUtenteNonValido(ValueError):
    """Il messaggio è già pronto da mostrare all'utente."""


def normalizza(nome: str) -> str:
    """Toglie spazi e la @ iniziale e mette in minuscolo; non controlla se è valido."""
    return nome.strip().removeprefix("@").lower()


def controlla(nome: str) -> str:
    """Il nome normalizzato, oppure NomeUtenteNonValido col motivo."""
    nome = normalizza(nome)
    if len(nome) < MIN_CARATTERI or len(nome) > MAX_CARATTERI:
        raise NomeUtenteNonValido(
            f"Il nome utente deve avere da {MIN_CARATTERI} a {MAX_CARATTERI} caratteri."
        )
    if not _FORMA.match(nome):
        raise NomeUtenteNonValido(
            "Il nome utente può contenere solo lettere (senza accenti), numeri e _."
        )
    if nome in RISERVATI:
        raise NomeUtenteNonValido("Questo nome è riservato, scegline un altro.")
    pulito = nome.replace("_", "").translate(_SOSTITUZIONI)
    if any(parola in pulito for parola in PAROLE_VIETATE):
        raise NomeUtenteNonValido("Questo nome non è consentito, scegline un altro.")
    return nome
