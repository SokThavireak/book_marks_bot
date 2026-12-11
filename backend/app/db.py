import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

load_dotenv(Path(__file__).resolve().parents[2] / ".env")
test_database_url = os.getenv("BOOKMARK_TEST_SQLITE_URL", "")
DATABASE_URL = test_database_url or os.getenv("DATABASE_URL", "").strip()
if DATABASE_URL.startswith(("postgresql://", "postgres://")):
    DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL.split("://", 1)[1]
if not test_database_url and not DATABASE_URL.startswith("postgresql+psycopg://"):
    raise RuntimeError("Set DATABASE_URL to a PostgreSQL connection URL.")


class Base(DeclarativeBase):
    pass


engine = create_engine(
    DATABASE_URL,
    hide_parameters=True,
    connect_args={"check_same_thread": False, "timeout": 15} if test_database_url else {},
)


def configure_sqlite(connection, _):
    cursor = connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.close()


if engine.dialect.name == "sqlite":
    event.listen(engine, "connect", configure_sqlite)


SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
