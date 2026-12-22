import os
from pathlib import Path
from alembic import context
from sqlalchemy import create_engine
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")
with create_engine(os.environ["MIGRATION_URL"]).connect() as connection:
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()
