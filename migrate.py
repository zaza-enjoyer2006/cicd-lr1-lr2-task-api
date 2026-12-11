"""Run or verify the deployment's database migration."""

import argparse
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import text

from database import database_engine


def migration_config():
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).resolve().parent / "migrations"))
    return config


def upgrade(engine):
    config = migration_config()
    with engine.connect() as connection:
        postgres = connection.dialect.name == "postgresql"
        if postgres:
            connection.execute(text("SELECT pg_advisory_lock(42914205)"))
            connection.commit()
        try:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
        finally:
            if postgres:
                connection.rollback()
                connection.execute(text("SELECT pg_advisory_unlock(42914205)"))


def schema_is_current(connection):
    current = MigrationContext.configure(connection).get_current_heads()
    expected = ScriptDirectory.from_config(migration_config()).get_heads()
    return set(current) == set(expected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["upgrade", "check"])
    args = parser.parse_args()
    engine = database_engine()
    try:
        if args.action == "upgrade":
            upgrade(engine)
        with engine.connect() as connection:
            if not schema_is_current(connection):
                parser.exit(1, "Database schema has not reached the expected Alembic revision.\n")
        print("Database schema is at Alembic head.")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
