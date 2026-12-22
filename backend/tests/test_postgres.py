import os

from sqlalchemy import create_engine

from cota.shared.postgres import Postgres


def test_table_reflection_uses_the_connection_already_checked_out():
    engine = create_engine(os.environ["DATABASE_URL"], pool_size=1, max_overflow=0, pool_timeout=1)
    try:
        with engine.begin() as connection:
            repo = Postgres(connection)
            table = repo.table("visits")
            assert table.c.version is not None
            assert repo.table("visits") is table
    finally:
        engine.dispose()
