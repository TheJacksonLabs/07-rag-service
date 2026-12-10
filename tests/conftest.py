"""Shared test setup.

Assignment tests live in tests/assignments/ and are skipped by default, so
the normal test run is always green. Run one assignment's tests with:

    pytest --assignment a01

Several at once: --assignment a01 --assignment a02. Every one: --assignment all.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

ASSIGNMENT_FILE = re.compile(r"test_(a\d\d|boss)\b")


def pytest_addoption(parser):
    parser.addoption(
        "--assignment",
        action="append",
        default=[],
        help="run an assignment's tests, e.g. a03, or 'all'",
    )


def pytest_ignore_collect(collection_path: Path, config):
    """Don't even import assignment test files unless asked to. A missing
    module or function in an unfinished assignment then can't break the
    normal test run."""
    m = ASSIGNMENT_FILE.match(collection_path.name)
    if not m:
        return None
    chosen = config.getoption("--assignment")
    return not ("all" in chosen or m.group(1) in chosen)


def pytest_collection_modifyitems(config, items):
    """With --assignment, run only the chosen assignment tests."""
    if not config.getoption("--assignment"):
        return
    keep = [i for i in items if "assignments" in i.path.parts]
    config.hook.pytest_deselected(items=[i for i in items if i not in keep])
    items[:] = keep


# --- the database (from lesson 04) --------------------------------------------

import os  # noqa: E402
import uuid  # noqa: E402

import psycopg  # noqa: E402
import pytest  # noqa: E402
from psycopg.conninfo import conninfo_to_dict, make_conninfo  # noqa: E402

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://postgres:postgres@localhost:55433/ragservice_test"
)


def recreate_database(url: str) -> None:
    """Drop and create the database named in url (via the 'postgres' database)."""
    name = conninfo_to_dict(url)["dbname"]
    admin = make_conninfo(url, dbname="postgres")
    try:
        with psycopg.connect(admin, autocommit=True, connect_timeout=3) as conn:
            conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
            conn.execute(f'CREATE DATABASE "{name}"')
    except psycopg.OperationalError as e:
        pytest.exit(f"Can't reach Postgres ({e}). Is it running? Try: docker compose up -d", returncode=1)


@pytest.fixture(scope="session")
def database_url() -> str:
    """A fresh test database with the schema, created once per test run."""
    from ragservice.migrate import migrate

    recreate_database(TEST_DATABASE_URL)
    # HNSW is approximate, and whether the planner uses it depends on table
    # statistics that change while the tests insert and delete rows. With
    # ef_search far above the number of chunks, the index (when used)
    # returns exactly what a full scan would, so results never depend on
    # which plan was chosen.
    name = conninfo_to_dict(TEST_DATABASE_URL)["dbname"]
    with psycopg.connect(make_conninfo(TEST_DATABASE_URL, dbname="postgres"), autocommit=True) as c:
        c.execute(f'ALTER DATABASE "{name}" SET hnsw.ef_search = 1000')
    migrate(TEST_DATABASE_URL)
    return TEST_DATABASE_URL


@pytest.fixture(scope="session")
def corpus_db(database_url: str) -> str:
    """The whole corpus ingested once into the "default" collection, chunked
    with the default settings. Embedding 326 chunks takes about a second;
    doing it once per run instead of once per test keeps the suite fast.
    Tests must treat "default" as read-only; tests that write use their own
    collection (the `collection` fixture)."""
    from ragservice.corpus import load_corpus
    from ragservice.db import connect
    from ragservice.embeddings import HashingEmbedder
    from ragservice.ingest import ingest_documents

    with connect(database_url) as conn:
        conn.autocommit = True
        ingest_documents(conn, load_corpus(), HashingEmbedder(), "default", "markdown", 300)
    return database_url


@pytest.fixture
def conn(database_url: str):
    from ragservice.db import connect

    with connect(database_url) as c:
        c.autocommit = True
        yield c


@pytest.fixture
def collection(database_url: str):
    """A collection name of this test's own, deleted afterwards."""
    name = f"t-{uuid.uuid4().hex[:12]}"
    yield name
    with psycopg.connect(database_url, autocommit=True) as c:
        c.execute("DELETE FROM collections WHERE name = %s", (name,))


@pytest.fixture
def settings(corpus_db: str):
    from ragservice.config import Settings

    # Always the fake LLM in tests, even if ANTHROPIC_API_KEY is set.
    return Settings(database_url=corpus_db, llm_provider="fake")


def clear_caches_and_ledger(database_url: str) -> None:
    """Answers cached by one test must not be served to the next, and the
    budget must not count other tests' spending (lesson 09)."""
    with psycopg.connect(database_url, autocommit=True) as c:
        exists = c.execute("SELECT to_regclass('answer_cache') IS NOT NULL").fetchone()[0]
        if exists:
            c.execute("TRUNCATE answer_cache, answer_log, llm_calls, embedding_cache")


@pytest.fixture
def make_client(settings):
    """Build a client with some settings changed: make_client(daily_budget_usd=0)."""
    from dataclasses import replace

    from fastapi.testclient import TestClient

    from ragservice.main import create_app

    clients = []

    def make(**changes):
        clear_caches_and_ledger(settings.database_url)
        c = TestClient(create_app(replace(settings, **changes)))
        clients.append(c.__enter__())
        return c

    yield make
    for c in clients:
        c.__exit__(None, None, None)


@pytest.fixture
def client(make_client):
    """The app, in-process, on the test database with the corpus loaded."""
    return make_client()
