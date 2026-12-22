"""Informes versionados derivados de aprobaciones de inspección."""

from alembic import op

revision = "010"
down_revision = "009"


def upgrade():
    op.execute("""
    CREATE TABLE reports(
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), org_id uuid NOT NULL, visit_id uuid NOT NULL,
      approval_id uuid NOT NULL, revision int NOT NULL CHECK(revision>0),
      state text NOT NULL DEFAULT 'draft' CHECK(state IN ('draft','published')),
      version int NOT NULL DEFAULT 1, snapshot jsonb NOT NULL, snapshot_digest text NOT NULL,
      created_by uuid NOT NULL REFERENCES users, approved_by uuid REFERENCES users,
      created_at timestamptz NOT NULL DEFAULT now(), published_at timestamptz,
      pdf_sha256 text NOT NULL, csv_sha256 text NOT NULL, pdf_size bigint NOT NULL CHECK(pdf_size>0),
      csv_size bigint NOT NULL CHECK(csv_size>0), UNIQUE(org_id,id), UNIQUE(org_id,visit_id,revision),
      FOREIGN KEY(org_id,visit_id,approval_id) REFERENCES visit_approvals(org_id,visit_id,id));
    CREATE INDEX reports_for_visit ON reports(org_id,visit_id,revision DESC);
    ALTER TABLE reports ENABLE ROW LEVEL SECURITY;
    ALTER TABLE reports FORCE ROW LEVEL SECURITY;
    CREATE POLICY scope ON reports TO cota_app USING(org_id=current_org()) WITH CHECK(org_id=current_org());
    GRANT SELECT,INSERT ON reports TO cota_app;
    GRANT UPDATE(state,version,approved_by,published_at) ON reports TO cota_app;
    """)


def downgrade():
    op.execute("DROP TABLE reports")
