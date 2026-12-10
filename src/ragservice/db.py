"""Database access: the connection pool and the per-request connection.

Same shape as repo 02, plus one thing: every connection registers the
pgvector type adapter, so numpy arrays go in and come out as `vector`
values without string formatting.
"""

from collections.abc import Iterator
from typing import Annotated

import psycopg
from fastapi import Depends, Request
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool


def configure(conn: psycopg.Connection) -> None:
    register_vector(conn)


def connect(database_url: str) -> psycopg.Connection:
    """A single connection, for scripts and tests."""
    conn = psycopg.connect(database_url, row_factory=dict_row)
    configure(conn)
    return conn


def create_pool(database_url: str) -> ConnectionPool:
    return ConnectionPool(
        database_url,
        min_size=1,
        max_size=10,
        kwargs={"row_factory": dict_row},
        configure=configure,
        timeout=5,
        open=True,
    )


def get_conn(request: Request) -> Iterator[psycopg.Connection]:
    """Lend a connection to one request; the `with` block is a transaction."""
    pool: ConnectionPool = request.app.state.pool
    with pool.connection() as conn:
        yield conn


Conn = Annotated[psycopg.Connection, Depends(get_conn)]
