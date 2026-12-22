"""Análisis redactado por IA local y observaciones del inspector para el informe."""

from alembic import op

revision = "019"
down_revision = "018"


def upgrade():
    op.execute("""
    CREATE TABLE report_notes(
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), org_id uuid NOT NULL, visit_id uuid NOT NULL,
      approval_id uuid NOT NULL, author uuid NOT NULL REFERENCES users,
      summary text NOT NULL DEFAULT '', actions jsonb NOT NULL DEFAULT '[]',
      observations text NOT NULL DEFAULT '', model text NOT NULL DEFAULT '',
      version int NOT NULL DEFAULT 1, created_at timestamptz NOT NULL DEFAULT now(),
      UNIQUE(org_id,approval_id),
      FOREIGN KEY(org_id,visit_id,approval_id) REFERENCES visit_approvals(org_id,visit_id,id));
    ALTER TABLE report_notes ENABLE ROW LEVEL SECURITY;
    ALTER TABLE report_notes FORCE ROW LEVEL SECURITY;
    CREATE POLICY scope ON report_notes TO cota_app USING(org_id=current_org()) WITH CHECK(org_id=current_org());
    GRANT SELECT,INSERT,UPDATE ON report_notes TO cota_app;
    """)


def downgrade():
    op.execute("DROP TABLE report_notes")
