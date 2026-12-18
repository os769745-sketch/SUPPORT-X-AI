from collections.abc import Generator
from functools import lru_cache
import logging

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from backend.app.core.config import ConfigurationError, get_database_url

logger = logging.getLogger(__name__)


@lru_cache(maxsize=8)
def _engine_for_url(database_url: str) -> Engine:
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite:") else {}
    return create_engine(
        database_url,
        pool_pre_ping=True,
        connect_args=connect_args,
    )


def get_db() -> Generator[Session, None, None]:
    try:
        database_url = get_database_url()
    except ConfigurationError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error

    session = Session(_engine_for_url(database_url))
    try:
        yield session
    except OperationalError as error:
        session.rollback()
        logger.error("Database connection failed while serving a request.")
        raise HTTPException(status_code=503, detail="Database is unavailable.") from error
    finally:
        session.close()
