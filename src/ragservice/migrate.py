"""A small, honest migration runner.

    python -m ragservice.migrate          apply every pending migration
    python -m ragservice.migrate status   show what's applied and what isn't

Migrations are SQL files in src/ragservice/migrations/, named NNNN_what.sql.
They run in name order, each in its own transaction, and each exactly once.
A table, schema_migrations, records which ones have run.

It's the runner from repo 02, unchanged apart from the package name:
nothing about migrations is different when the columns hold vectors.
"""

import hashlib
import re
import sys
from dataclasses import dataclass
from importlib import resources

import psycopg

from ragservice.config import Settings

NAME = re.compile(r"^(\d{4})_[a-z0-9_]+\.sql$")

# An arbitrary number. Every migrator takes this lock first, so two app
# instances starting at the same time can't run the same migration twice.
LOCK_ID = 7_070_146


class MigrationError(Exception):
    pass


@dataclass(frozen=True)
class Migration:
    version: str
    name: str
    sql: str

    @property
    def checksum(self) -> str:
        return hashlib.sha256(self.sql.encode()).hexdigest()


def load_migrations() -> list[Migration]:
    found = []
    for entry in resources.files("ragservice.migrations").iterdir():
        m = NAME.match(entry.name)
        if m:
            found.append(Migration(m.group(1), entry.name, entry.read_text()))
        elif entry.name.endswith(".sql"):
            raise MigrationError(f"badly named migration: {entry.name} (want NNNN_what.sql)")
    if not found:
        # Never "successfully" apply nothing. An empty list almost always
        # means the .sql files weren't packaged, and carrying on would start
        # the app against an empty database.
        raise MigrationError("no migration files found; were the .sql files packaged?")
    found.sort(key=lambda m: m.version)
    versions = [m.version for m in found]
    if len(versions) != len(set(versions)):
        raise MigrationError(f"two migrations share a version number: {versions}")
    return found


def migrate(database_url: str, verbose: bool = False) -> list[str]:
    """Apply pending migrations. Returns the names of those applied."""
    applied_now = []
    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute("SELECT pg_advisory_lock(%s)", (LOCK_ID,))
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version    text PRIMARY KEY,
                    name       text NOT NULL,
                    checksum   text NOT NULL,
                    applied_at timestamptz NOT NULL DEFAULT now()
                )
                """
            )
            done = {
                row[0]: (row[1], row[2])
                for row in conn.execute("SELECT version, name, checksum FROM schema_migrations")
            }
            for mig in load_migrations():
                if mig.version in done:
                    name, checksum = done[mig.version]
                    if checksum != mig.checksum:
                        # Someone edited a migration after it ran. The
                        # database doesn't match the file any more, and
                        # silently carrying on would hide that.
                        raise MigrationError(
                            f"{mig.name} was changed after it was applied. "
                            "Never edit an applied migration: write a new one."
                        )
                    continue
                with conn.transaction():
                    conn.execute(mig.sql)
                    conn.execute(
                        "INSERT INTO schema_migrations (version, name, checksum) VALUES (%s, %s, %s)",
                        (mig.version, mig.name, mig.checksum),
                    )
                applied_now.append(mig.name)
                if verbose:
                    print(f"applied {mig.name}")
        finally:
            conn.execute("SELECT pg_advisory_unlock(%s)", (LOCK_ID,))
    return applied_now


def status(database_url: str) -> None:
    with psycopg.connect(database_url) as conn:
        exists = conn.execute("SELECT to_regclass('schema_migrations') IS NOT NULL").fetchone()[0]
        done = set()
        if exists:
            done = {r[0] for r in conn.execute("SELECT version FROM schema_migrations")}
    for mig in load_migrations():
        print(f"{'applied' if mig.version in done else 'PENDING':8} {mig.name}")


if __name__ == "__main__":
    url = Settings.from_env().database_url
    if sys.argv[1:] == ["status"]:
        status(url)
    elif not sys.argv[1:]:
        applied = migrate(url, verbose=True)
        print(f"{len(applied)} migration(s) applied")
    else:
        sys.exit("usage: python -m ragservice.migrate [status]")
