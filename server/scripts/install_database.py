"""Initialise the Harman Cloud license database.

The script reads the default schema from ``server/sql/license_schema.sql`` and
applies it to the configured database connection.  SQLite is supported out of
the box; PostgreSQL or other SQLAlchemy-compatible engines can be targeted by
providing a custom ``--database-url`` value.
"""
from __future__ import annotations

import argparse
import os
import sqlite3
from pathlib import Path
from typing import Iterable

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.exc import SQLAlchemyError

SCHEMA_FILE = Path(__file__).resolve().parents[1] / "sql" / "license_schema.sql"
DEFAULT_DB_PATH = Path(__file__).resolve().parents[1] / "database" / "license.db"
DEFAULT_DB_URL = f"sqlite:///{DEFAULT_DB_PATH.as_posix()}"


def _read_sql_statements(sql_path: Path) -> str:
    if not sql_path.exists():
        raise FileNotFoundError(f"SQL şeması bulunamadı: {sql_path}")
    return sql_path.read_text(encoding="utf-8")


def _execute_sqlite(database_url: str, sql_text: str) -> None:
    url = make_url(database_url)
    if not url.database:
        raise SystemExit("SQLite veritabanı yolu belirlenemedi.")
    raw_path = Path(url.database)
    if not raw_path.is_absolute() and ":" in url.database:
        # Windows mutlak yolları (C:/...) POSIX altında da doğru işlenir.
        raw_path = Path(url.database.replace("\\", "/"))
    db_path = raw_path.expanduser()
    if not db_path.is_absolute():
        base_dir = Path(__file__).resolve().parents[1]
        db_path = (base_dir / db_path).resolve()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(db_path)) as connection:
        connection.executescript(sql_text)


def _split_statements(sql_text: str) -> Iterable[str]:
    for statement in sql_text.split(";"):
        cleaned = statement.strip()
        if cleaned:
            yield cleaned


def _execute_sqlalchemy(database_url: str, sql_text: str) -> None:
    engine: Engine = create_engine(database_url, future=True)
    with engine.begin() as conn:
        for statement in _split_statements(sql_text):
            conn.execute(text(statement))


def run(database_url: str, schema_path: Path) -> None:
    sql_text = _read_sql_statements(schema_path)
    if database_url.startswith("sqlite:///"):
        _execute_sqlite(database_url, sql_text)
        print(f"SQLite veritabanı hazır: {database_url}")
        return
    try:
        _execute_sqlalchemy(database_url, sql_text)
    except SQLAlchemyError as exc:  # pragma: no cover - runtime guard
        raise SystemExit(f"SQL komutları uygulanamadı: {exc}") from exc
    print(f"Veritabanı şeması uygulandı: {database_url}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Harman lisans veritabanını hazırla")
    parser.add_argument(
        "--database-url",
        dest="database_url",
        default=None,
        help="Bağlanılacak veritabanı adresi (örn. sqlite:///./database/license.db)",
    )
    parser.add_argument(
        "--schema",
        dest="schema_path",
        default=str(SCHEMA_FILE),
        help="Kullanılacak SQL şeması dosyası",
    )
    args = parser.parse_args()

    load_dotenv()
    database_url = args.database_url or os.getenv("DATABASE_URL") or DEFAULT_DB_URL
    schema_path = Path(args.schema_path)

    run(database_url, schema_path)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
