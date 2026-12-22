"""Agrupación reversible de observaciones de una inspección."""

from alembic import op

revision = "006"
down_revision = "005"


def upgrade():
    op.execute("""
    CREATE TABLE consolidation_events(
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), org_id uuid NOT NULL, visit_id uuid NOT NULL,
      author uuid NOT NULL REFERENCES users, action text NOT NULL CHECK(action IN ('merge','split','undo')),
      reason text NOT NULL, revision int NOT NULL CHECK(revision > 1), before_groups jsonb NOT NULL, after_groups jsonb NOT NULL,
      previous_id uuid, undoes_id uuid, created_at timestamptz NOT NULL DEFAULT now(),
      UNIQUE(org_id,visit_id,id), UNIQUE(org_id,visit_id,revision), FOREIGN KEY(org_id,visit_id) REFERENCES visits(org_id,id),
      FOREIGN KEY(org_id,visit_id,previous_id) REFERENCES consolidation_events(org_id,visit_id,id),
      FOREIGN KEY(org_id,visit_id,undoes_id) REFERENCES consolidation_events(org_id,visit_id,id));
    CREATE TABLE consolidations(
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), org_id uuid NOT NULL, visit_id uuid NOT NULL,
      version int NOT NULL DEFAULT 1, groups jsonb NOT NULL DEFAULT '{}', head_id uuid,
      UNIQUE(org_id,visit_id), FOREIGN KEY(org_id,visit_id) REFERENCES visits(org_id,id),
      FOREIGN KEY(org_id,visit_id,head_id) REFERENCES consolidation_events(org_id,visit_id,id));
    CREATE INDEX consolidation_history ON consolidation_events(org_id,visit_id,created_at DESC);
    """)
    for table in ("consolidations", "consolidation_events"):
        op.execute(f"""ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
        ALTER TABLE {table} FORCE ROW LEVEL SECURITY;
        CREATE POLICY scope ON {table} TO cota_app USING(org_id=current_org()) WITH CHECK(org_id=current_org());
        GRANT SELECT,INSERT ON {table} TO cota_app;""")
    op.execute("GRANT UPDATE ON consolidations TO cota_app")


def downgrade():
    op.execute("DROP TABLE consolidations, consolidation_events")
