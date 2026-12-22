"""Inventario, alcance y almacenamiento local por organización."""

from alembic import op

revision = "003"
down_revision = "002"


def upgrade():
    op.execute("""
    CREATE TABLE buildings(id uuid PRIMARY KEY DEFAULT gen_random_uuid(), org_id uuid NOT NULL REFERENCES organizations,
      name text NOT NULL,code text NOT NULL,kind text NOT NULL,address text NOT NULL,archived boolean DEFAULT false NOT NULL,
      version int DEFAULT 1 NOT NULL,created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(org_id,id), UNIQUE(org_id,code));
    CREATE TABLE sectors(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),org_id uuid NOT NULL,building_id uuid NOT NULL,
      parent_id uuid,name text NOT NULL,kind text NOT NULL,code text NOT NULL,archived boolean NOT NULL DEFAULT false,
      version integer DEFAULT 1 NOT NULL, UNIQUE(org_id,id), UNIQUE(org_id,building_id,id), UNIQUE(org_id,building_id,code),
      FOREIGN KEY(org_id,building_id) REFERENCES buildings(org_id,id),FOREIGN KEY(org_id,building_id,parent_id) REFERENCES sectors(org_id,building_id,id));
    CREATE TABLE elements(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),org_id uuid NOT NULL,sector_id uuid NOT NULL,
      name text NOT NULL,material text NOT NULL,UNIQUE(org_id,id),FOREIGN KEY(org_id,sector_id) REFERENCES sectors(org_id,id));
    CREATE TABLE visits(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),org_id uuid NOT NULL,building_id uuid NOT NULL,
      captured_at timestamptz NOT NULL, scope text NOT NULL,state text NOT NULL DEFAULT 'draft', version int DEFAULT 1 NOT NULL,
      created_at timestamptz DEFAULT now() NOT NULL, UNIQUE(org_id,id), UNIQUE(org_id,building_id,id),
      FOREIGN KEY(org_id,building_id) REFERENCES buildings(org_id,id));
    CREATE INDEX visit_dates ON visits(org_id,building_id,captured_at DESC);
    CREATE TABLE visit_sectors(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),org_id uuid NOT NULL,visit_id uuid NOT NULL,building_id uuid NOT NULL,sector_id uuid NOT NULL,
      UNIQUE(org_id,id),UNIQUE(org_id,visit_id,sector_id),FOREIGN KEY(org_id,building_id,sector_id) REFERENCES sectors(org_id,building_id,id),
      FOREIGN KEY(org_id,building_id,visit_id) REFERENCES visits(org_id,building_id,id));
    CREATE TABLE uploads(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),org_id uuid NOT NULL,visit_id uuid NOT NULL, name text NOT NULL,attribution text NOT NULL,source text NOT NULL,license text NOT NULL,
      size bigint NOT NULL CHECK(size>0),sha256 text NOT NULL, received bigint NOT NULL DEFAULT 0 CHECK(received BETWEEN 0 AND size),
      expires timestamptz NOT NULL, state text NOT NULL DEFAULT 'open',UNIQUE(org_id,id),UNIQUE(org_id,visit_id,sha256),FOREIGN KEY(org_id,visit_id) REFERENCES visits(org_id,id));
    CREATE TABLE media(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),org_id uuid NOT NULL,visit_id uuid NOT NULL,upload_id uuid NOT NULL,name text NOT NULL,
      mime text NOT NULL,sha256 text NOT NULL,size bigint NOT NULL, created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(org_id,id),UNIQUE(org_id,visit_id,sha256),
      FOREIGN KEY(org_id,visit_id) REFERENCES visits(org_id,id),FOREIGN KEY(org_id,upload_id) REFERENCES uploads(org_id,id));
    ALTER TABLE jobs ADD FOREIGN KEY(org_id,visit_id) REFERENCES visits(org_id,id);
    """)
    for table in ("buildings", "sectors", "elements", "visits", "visit_sectors", "uploads", "media"):
        op.execute(f"""ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
        ALTER TABLE {table} FORCE ROW LEVEL SECURITY;
        CREATE POLICY scope ON {table} TO cota_app,cota_worker USING(org_id=current_org()) WITH CHECK(org_id=current_org());
        GRANT SELECT,INSERT ON {table} TO cota_app;
        GRANT SELECT ON {table} TO cota_worker;""")
    op.execute(
        "GRANT UPDATE ON buildings,sectors,uploads,visits TO cota_app; GRANT UPDATE(state,version) ON visits TO cota_worker"
    )


def downgrade():
    op.execute(
        "ALTER TABLE jobs DROP CONSTRAINT jobs_org_id_visit_id_fkey; DROP TABLE media,uploads,visit_sectors,visits,elements,sectors,buildings"
    )
