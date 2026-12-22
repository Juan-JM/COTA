"""Ejecuciones automáticas y máscaras privadas vinculadas al original."""

from alembic import op

revision = "013"
down_revision = "012"


def upgrade():
    op.execute("""
    ALTER TABLE media ADD CONSTRAINT media_visit_identity UNIQUE(org_id,visit_id,id);
    ALTER TABLE jobs ADD CONSTRAINT jobs_visit_identity UNIQUE(org_id,visit_id,id);
    CREATE TABLE analysis_runs(
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), org_id uuid NOT NULL, visit_id uuid NOT NULL,
      media_id uuid NOT NULL, job_id uuid NOT NULL, actor uuid NOT NULL REFERENCES users,
      task text NOT NULL, model_version text NOT NULL, model_sha256 text NOT NULL, source_sha256 text NOT NULL,
      pts bigint NOT NULL, parent_id uuid, track_class text, component integer, frame_count integer NOT NULL DEFAULT 1,
      result jsonb, created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(org_id,id), UNIQUE(org_id,job_id),
      UNIQUE(org_id,visit_id,id), FOREIGN KEY(org_id,visit_id,media_id) REFERENCES media(org_id,visit_id,id),
      FOREIGN KEY(org_id,visit_id,job_id) REFERENCES jobs(org_id,visit_id,id),
      FOREIGN KEY(org_id,visit_id,parent_id) REFERENCES analysis_runs(org_id,visit_id,id),
      CHECK((parent_id IS NULL AND track_class IS NULL AND component IS NULL AND frame_count=1) OR
            (parent_id IS NOT NULL AND track_class IS NOT NULL AND component>0 AND frame_count BETWEEN 2 AND 12))
    );
    CREATE TABLE analysis_masks(
      id uuid PRIMARY KEY, org_id uuid NOT NULL, run_id uuid NOT NULL, sha256 text NOT NULL, png bytea NOT NULL,
      UNIQUE(org_id,id), FOREIGN KEY(org_id,run_id) REFERENCES analysis_runs(org_id,id)
    );
    CREATE INDEX analysis_for_visit ON analysis_runs(org_id,visit_id,created_at DESC);
    ALTER TABLE annotations ADD COLUMN analysis_run_id uuid, ADD COLUMN analysis_class text,
      ADD COLUMN analysis_component integer, ADD COLUMN analysis_origin jsonb;
    ALTER TABLE annotations ADD FOREIGN KEY(org_id,visit_id,analysis_run_id) REFERENCES analysis_runs(org_id,visit_id,id),
      ADD UNIQUE(org_id,analysis_run_id,analysis_class,analysis_component),
      ADD CHECK((analysis_run_id IS NULL AND analysis_class IS NULL AND analysis_component IS NULL AND analysis_origin IS NULL) OR
                (analysis_run_id IS NOT NULL AND analysis_class IS NOT NULL AND analysis_component>0 AND analysis_origin IS NOT NULL));
    """)
    for table in ("analysis_runs", "analysis_masks"):
        op.execute(f"""ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
        ALTER TABLE {table} FORCE ROW LEVEL SECURITY;
        CREATE POLICY scope ON {table} TO cota_app,cota_worker USING(org_id=current_org()) WITH CHECK(org_id=current_org());
        GRANT SELECT ON {table} TO cota_app,cota_worker;""")
    op.execute(
        "GRANT INSERT ON analysis_runs TO cota_app; GRANT UPDATE(result) ON analysis_runs TO cota_worker; GRANT INSERT ON analysis_masks TO cota_worker;"
    )


def downgrade():
    op.execute(
        "ALTER TABLE annotations DROP COLUMN analysis_origin,DROP COLUMN analysis_component,DROP COLUMN analysis_class,DROP COLUMN analysis_run_id; DROP TABLE analysis_masks,analysis_runs; ALTER TABLE jobs DROP CONSTRAINT jobs_visit_identity; ALTER TABLE media DROP CONSTRAINT media_visit_identity;"
    )
