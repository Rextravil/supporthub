"""Acesso ao PostgreSQL com SQLAlchemy 2.0.

A URL de conexão vem da variável de ambiente ``DATABASE_URL`` (no Kubernetes
ela é injetada a partir de um *Secret*). Cada microsserviço tem o seu próprio
banco de dados lógico (padrão *database per service*).
"""
from __future__ import annotations

import logging
import os
import time
from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

logger = logging.getLogger(__name__)

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql+psycopg2://helpdesk:helpdesk@postgres:5432/tickets_db"
)

# pool_pre_ping detecta conexões mortas (ex.: banco reiniciado) antes de usá-las
engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_size=5, max_overflow=10)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    """Classe base de todos os modelos ORM do serviço."""


def get_db() -> Iterator[Session]:
    """Dependência do FastAPI: abre uma sessão por requisição e fecha ao final."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def wait_for_db(retries: int = 30, delay: float = 2.0) -> None:
    """Aguarda o banco aceitar conexões.

    Em containers a ordem de inicialização não é garantida: o serviço pode
    subir antes do PostgreSQL. Em vez de falhar, tentamos novamente.
    """
    for attempt in range(1, retries + 1):
        try:
            with engine.connect() as conn:
                conn.exec_driver_sql("SELECT 1")
            logger.info("Banco de dados disponível")
            return
        except OperationalError:
            logger.warning("Banco indisponível (tentativa %s/%s), aguardando...", attempt, retries)
            time.sleep(delay)
    raise RuntimeError("Não foi possível conectar ao banco de dados")


def db_is_healthy() -> bool:
    """Usado pela readiness probe: True se o banco responde."""
    try:
        with engine.connect() as conn:
            conn.exec_driver_sql("SELECT 1")
        return True
    except Exception:  # noqa: BLE001 - qualquer falha significa "não pronto"
        return False
