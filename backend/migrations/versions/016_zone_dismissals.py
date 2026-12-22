"""Descarte y restauración de zonas sugeridas, con autor y fecha."""

from alembic import op

revision = "016"
down_revision = "015"


def upgrade():
    op.execute("""
    CREATE TABLE zone_dismissals(
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), org_id uuid NOT NULL, visit_id uuid NOT NULL,
      media_id uuid NOT NULL, zone_key text NOT NULL,
      author uuid NOT NULL REFERENCES users, created_at timestamptz NOT NULL DEFAULT now(),
      restored_by uuid REFERENCES users, restored_at timestamptz,
      CHECK((restored_by IS NULL) = (restored_at IS NULL)),
      FOREIGN KEY(org_id,media_id) REFERENCES media(org_id,id),
      FOREIGN KEY(org_id,visit_id) REFERENCES visits(org_id,id));
    CREATE UNIQUE INDEX zone_dismissal_active ON zone_dismissals(org_id,visit_id,media_id,zone_key)
      WHERE restored_at IS NULL;
    ALTER TABLE zone_dismissals ENABLE ROW LEVEL SECURITY;
    ALTER TABLE zone_dismissals FORCE ROW LEVEL SECURITY;
    CREATE POLICY scope ON zone_dismissals TO cota_app USING(org_id=current_org()) WITH CHECK(org_id=current_org());
    GRANT SELECT,INSERT,UPDATE ON zone_dismissals TO cota_app;
    """)


def downgrade():
    op.execute("DROP TABLE zone_dismissals")
