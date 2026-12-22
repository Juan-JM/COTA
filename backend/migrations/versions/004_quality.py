"""Análisis de calidad inmutable y marcas manuales."""

from alembic import op

revision = "004"
down_revision = "003"


def upgrade():
    op.execute("""
    CREATE TABLE quality(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),org_id uuid NOT NULL,job_id uuid NOT NULL,media_id uuid NOT NULL,visit_id uuid NOT NULL,
      result jsonb NOT NULL,created_at timestamptz NOT NULL DEFAULT now(),UNIQUE(org_id,id),UNIQUE(org_id,job_id,media_id),
      FOREIGN KEY(org_id,job_id) REFERENCES jobs(org_id,id),FOREIGN KEY(org_id,media_id) REFERENCES media(org_id,id),
      FOREIGN KEY(org_id,visit_id) REFERENCES visits(org_id,id));
    CREATE TABLE annotations(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),org_id uuid NOT NULL,visit_id uuid NOT NULL,media_id uuid NOT NULL,author uuid NOT NULL REFERENCES users,
      pts bigint NOT NULL, box integer[] NOT NULL, label text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),UNIQUE(org_id,id),
      FOREIGN KEY(org_id,media_id) REFERENCES media(org_id,id),FOREIGN KEY(org_id,visit_id) REFERENCES visits(org_id,id));
    CREATE INDEX quality_for_visit ON quality(org_id,visit_id,created_at DESC);
    ALTER TABLE media ADD COLUMN sector_id uuid;
    ALTER TABLE media ADD FOREIGN KEY(org_id,visit_id,sector_id) REFERENCES visit_sectors(org_id,visit_id,sector_id);
    ALTER TABLE uploads ADD COLUMN sector_id uuid;
    ALTER TABLE uploads ADD FOREIGN KEY(org_id,visit_id,sector_id) REFERENCES visit_sectors(org_id,visit_id,sector_id);
    GRANT UPDATE ON job_events TO cota_worker;
    """)
    for table, writer in (("quality", "cota_worker"), ("annotations", "cota_app")):
        op.execute(f"""ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
        ALTER TABLE {table} FORCE ROW LEVEL SECURITY;
        CREATE POLICY scope ON {table} TO cota_app,cota_worker USING(org_id=current_org()) WITH CHECK(org_id=current_org());
        GRANT SELECT ON {table} TO cota_app,cota_worker;
        GRANT INSERT ON {table} TO {writer}""")


def downgrade():
    op.execute(
        "REVOKE UPDATE ON job_events FROM cota_worker; DROP TABLE quality,annotations; ALTER TABLE uploads DROP COLUMN sector_id; ALTER TABLE media DROP COLUMN sector_id"
    )
