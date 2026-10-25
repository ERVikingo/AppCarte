"""Connessione al database."""

from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import url_database


@lru_cache(maxsize=1)
def motore() -> Engine:
    return create_engine(url_database(), pool_pre_ping=True)


def nuova_sessione() -> Session:
    return sessionmaker(motore(), expire_on_commit=False)()
