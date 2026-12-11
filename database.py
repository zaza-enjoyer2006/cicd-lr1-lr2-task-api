import os

from sqlalchemy import Boolean, String, URL, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.pool import StaticPool


class Base(DeclarativeBase):
    pass


class TaskRecord(Base):
    __tablename__ = "tasks"
    __table_args__ = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(120))
    done: Mapped[bool] = mapped_column(Boolean)


def database_engine(url=None):
    if url is None:
        url = os.getenv("DATABASE_URL") or URL.create(
            "postgresql+psycopg",
            username=os.getenv("PGUSER", "tasks"),
            password=os.getenv("PGPASSWORD"),
            host=os.getenv("PGHOST", "localhost"),
            port=int(os.getenv("PGPORT", "5432")),
            database=os.getenv("PGDATABASE", "tasks"),
        )
    if url == "sqlite://":
        return create_engine(url, poolclass=StaticPool, connect_args={"check_same_thread": False})
    options = {"connect_args": {"connect_timeout": 5}} if str(url).startswith("postgresql") else {}
    return create_engine(url, pool_pre_ping=True, **options)
