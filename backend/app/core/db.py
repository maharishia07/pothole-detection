"""Database access. Handlers open a transaction themselves, so a commit that fails is reported
to the caller instead of happening after the answer was sent."""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from typing import Any

from sqlalchemy import Connection, Engine, create_engine, event, text

from app.core.config import get_settings


@lru_cache
def get_engine() -> Engine:
    settings = get_settings()
    engine = create_engine(
        settings.database_url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_pool_size,
        pool_pre_ping=True,
        pool_recycle=300,
        pool_timeout=10,
        # prepare_threshold=None: Supabase's transaction pooler does not support prepared statements.
        connect_args={"prepare_threshold": None, "connect_timeout": 10},
    )

    # Set in each transaction: that pooler may hand every transaction a different connection.
    @event.listens_for(engine, "begin")
    def set_up(conn: Connection) -> None:
        conn.exec_driver_sql("set local statement_timeout = 15000; set local timezone = 'utc'; set local search_path = public, extensions")

    return engine


@contextmanager
def transaction() -> Iterator[Connection]:
    with get_engine().begin() as conn:
        yield conn


def rows(conn: Connection, sql: str, **params: Any) -> list[dict]:
    return [dict(r) for r in conn.execute(text(sql), params).mappings()]


def row(conn: Connection, sql: str, **params: Any) -> dict | None:
    found = conn.execute(text(sql), params).mappings().first()
    return dict(found) if found else None


def scalar(conn: Connection, sql: str, **params: Any) -> Any:
    return conn.execute(text(sql), params).scalar()


def run(conn: Connection, sql: str, **params: Any) -> int:
    return conn.execute(text(sql), params).rowcount


def to_json(value: Any) -> str:
    return json.dumps(value, default=str)
