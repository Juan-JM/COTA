"""Cola técnica con concesión exclusiva. Sin datos de negocio en el despachador."""

from alembic import op

revision = "001"
down_revision = None


def upgrade():
    op.execute("""
    CREATE TABLE jobs(
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), org_id uuid NOT NULL, kind text NOT NULL,
      request_key text NOT NULL, fingerprint text NOT NULL, visit_id uuid,
      state text NOT NULL DEFAULT 'queued' CHECK(state IN ('queued','running','completed','cancelled','failed')),
      attempt_id uuid, lease_until timestamptz, attempts integer NOT NULL DEFAULT 0,
      cancel_requested boolean NOT NULL DEFAULT false, sequence integer NOT NULL DEFAULT 0,
      created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(org_id,id), UNIQUE(org_id,kind,request_key));
    CREATE INDEX claim_order ON jobs(created_at,id) WHERE state IN ('queued','running');
    CREATE TABLE job_events(
      org_id uuid NOT NULL, job_id uuid NOT NULL, sequence int NOT NULL, state text NOT NULL, attempt_id uuid,
      created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(org_id,job_id,sequence),
      FOREIGN KEY(org_id,job_id) REFERENCES jobs(org_id,id));
    CREATE FUNCTION record_job() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF TG_OP='INSERT' OR NEW.state<>OLD.state OR NEW.attempt_id IS DISTINCT FROM OLD.attempt_id THEN
        INSERT INTO job_events VALUES(NEW.org_id,NEW.id,NEW.sequence,NEW.state,NEW.attempt_id);
      END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER job_history AFTER INSERT OR UPDATE ON jobs FOR EACH ROW EXECUTE FUNCTION record_job();
    CREATE FUNCTION current_org() RETURNS uuid LANGUAGE sql STABLE AS $$
       SELECT nullif(current_setting('cota.org',true),'')::uuid
    $$;
    """)
    for table in ["jobs", "job_events"]:
        op.execute(f"""
        ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
        ALTER TABLE {table} FORCE ROW LEVEL SECURITY;
        CREATE POLICY scoped ON {table} FOR ALL TO cota_app USING(org_id=current_org()) WITH CHECK(org_id=current_org());
        CREATE POLICY dispatch ON {table} FOR ALL TO cota_worker USING(true);
        GRANT SELECT,INSERT ON {table} TO cota_app,cota_worker;
        """)
    op.execute(
        "GRANT UPDATE(cancel_requested,state,sequence,attempts) ON jobs TO cota_app; GRANT UPDATE ON jobs TO cota_worker"
    )


def downgrade():
    op.execute("DROP TABLE job_events,jobs; DROP FUNCTION record_job(),current_org()")
