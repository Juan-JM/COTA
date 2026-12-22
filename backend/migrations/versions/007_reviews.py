"""Revisión humana y cierre versionado de inspecciones."""

from alembic import op

revision = "007"
down_revision = "006"


def upgrade():
    op.execute("""
    CREATE TABLE case_reviews(
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), org_id uuid NOT NULL, visit_id uuid NOT NULL,
      group_id uuid NOT NULL, revision int NOT NULL, author uuid NOT NULL REFERENCES users,
      evidence_ids jsonb NOT NULL, decision text NOT NULL CHECK(decision IN ('confirmed','discarded','needs_evidence')),
      classification text, priority text, reason text NOT NULL, contours jsonb NOT NULL,
      created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(org_id,visit_id,revision),
      FOREIGN KEY(org_id,visit_id) REFERENCES visits(org_id,id));
    CREATE INDEX case_review_history ON case_reviews(org_id,visit_id,group_id,revision DESC);
    CREATE TABLE visit_approvals(
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), org_id uuid NOT NULL, visit_id uuid NOT NULL,
      revision int NOT NULL, author uuid NOT NULL REFERENCES users,
      action text NOT NULL CHECK(action IN ('approved','partial','reopened')), reason text NOT NULL,
      snapshot jsonb NOT NULL, snapshot_digest text NOT NULL,
      created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(org_id,visit_id,revision),
      FOREIGN KEY(org_id,visit_id) REFERENCES visits(org_id,id));
    """)
    for table in ("case_reviews", "visit_approvals"):
        op.execute(f"""ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
        ALTER TABLE {table} FORCE ROW LEVEL SECURITY;
        CREATE POLICY scope ON {table} TO cota_app USING(org_id=current_org()) WITH CHECK(org_id=current_org());
        GRANT SELECT,INSERT ON {table} TO cota_app;""")


def downgrade():
    op.execute("DROP TABLE visit_approvals, case_reviews")
