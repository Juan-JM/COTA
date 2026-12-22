"""Reconstrucciones por visita, archivo y plano."""

from alembic import op

revision = "005"
down_revision = "004"


def upgrade():
    op.execute("""
    CREATE TABLE scenes (id uuid PRIMARY KEY DEFAULT gen_random_uuid(),org_id uuid NOT NULL,visit_id uuid NOT NULL,job_id uuid NOT NULL,media_id uuid NOT NULL,
    shot int NOT NULL,manifest jsonb,attempt_id uuid,created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE(org_id,id),UNIQUE(org_id,job_id),UNIQUE(org_id,visit_id,media_id,shot),
    FOREIGN KEY(org_id,job_id) REFERENCES jobs(org_id,id),FOREIGN KEY(org_id,visit_id) REFERENCES visits(org_id,id),
    FOREIGN KEY(org_id,media_id) REFERENCES media(org_id,id));
    ALTER TABLE scenes ENABLE ROW LEVEL SECURITY;
    ALTER TABLE scenes FORCE ROW LEVEL SECURITY;
    CREATE POLICY scope ON scenes TO cota_app,cota_worker USING(org_id=current_org()) WITH CHECK(org_id=current_org());
    GRANT SELECT,INSERT ON scenes TO cota_app;
    GRANT SELECT,UPDATE(manifest,attempt_id) ON scenes TO cota_worker;
    """)


def downgrade():
    op.execute("DROP TABLE scenes")
