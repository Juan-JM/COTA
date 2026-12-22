"""Datos de fachada que el inspector declara para el pronóstico de riesgo."""

from alembic import op

revision = "017"
down_revision = "016"


def upgrade():
    op.execute("""
    CREATE TABLE facade_profiles(
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), org_id uuid NOT NULL, building_id uuid NOT NULL,
      year_built integer CHECK(year_built BETWEEN 1600 AND 2100),
      floors integer CHECK(floors BETWEEN 1 AND 200),
      materials jsonb NOT NULL DEFAULT '[]',
      previous_result text CHECK(previous_result IN ('safe','swarmp','unsafe')),
      version integer NOT NULL DEFAULT 1,
      updated_by uuid NOT NULL REFERENCES users, updated_at timestamptz NOT NULL DEFAULT now(),
      UNIQUE(org_id,building_id),
      FOREIGN KEY(org_id,building_id) REFERENCES buildings(org_id,id));
    ALTER TABLE facade_profiles ENABLE ROW LEVEL SECURITY;
    ALTER TABLE facade_profiles FORCE ROW LEVEL SECURITY;
    CREATE POLICY scope ON facade_profiles TO cota_app USING(org_id=current_org()) WITH CHECK(org_id=current_org());
    GRANT SELECT,INSERT,UPDATE ON facade_profiles TO cota_app;
    """)


def downgrade():
    op.execute("DROP TABLE facade_profiles")
