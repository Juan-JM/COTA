"""Ubicación del inmueble y avance visible del análisis."""

from alembic import op

revision = "014"
down_revision = "013"


def upgrade():
    op.execute("""
    ALTER TABLE buildings ADD COLUMN location text NOT NULL DEFAULT '';
    ALTER TABLE jobs ADD COLUMN progress real NOT NULL DEFAULT 0;
    """)


def downgrade():
    op.execute("ALTER TABLE buildings DROP COLUMN location; ALTER TABLE jobs DROP COLUMN progress")
