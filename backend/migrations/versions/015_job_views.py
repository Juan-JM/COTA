"""Cuántas vistas de un video pidió analizar el inspector (vacío: automático)."""

from alembic import op

revision = "015"
down_revision = "014"


def upgrade():
    op.execute("ALTER TABLE jobs ADD COLUMN views integer CHECK(views BETWEEN 1 AND 12)")


def downgrade():
    op.execute("ALTER TABLE jobs DROP COLUMN views")
