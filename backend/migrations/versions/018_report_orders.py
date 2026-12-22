"""Una orden por informe: evidencia y aprobación de cada hallazgo."""

from alembic import op

revision = "018"
down_revision = "017"


def upgrade():
    op.execute("""
    ALTER TABLE work_orders ALTER COLUMN group_id DROP NOT NULL;
    CREATE UNIQUE INDEX work_orders_report ON work_orders(org_id,approval_id) WHERE group_id IS NULL;
    ALTER TABLE interventions ADD COLUMN group_id uuid;
    ALTER TABLE interventions DROP CONSTRAINT interventions_org_id_order_id_upload_id_key;
    ALTER TABLE interventions ADD CONSTRAINT interventions_case_upload
      UNIQUE(org_id,order_id,group_id,upload_id);
    CREATE TABLE item_checks(
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), org_id uuid NOT NULL, order_id uuid NOT NULL,
      intervention_id uuid NOT NULL, author uuid NOT NULL REFERENCES users, approved boolean NOT NULL,
      reason text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
      UNIQUE(org_id,intervention_id),
      FOREIGN KEY(org_id,order_id,intervention_id) REFERENCES interventions(org_id,order_id,id));
    ALTER TABLE item_checks ENABLE ROW LEVEL SECURITY;
    ALTER TABLE item_checks FORCE ROW LEVEL SECURITY;
    CREATE POLICY scope ON item_checks TO cota_app USING(org_id=current_org()) WITH CHECK(org_id=current_org());
    GRANT SELECT,INSERT ON item_checks TO cota_app;
    """)


def downgrade():
    op.execute("""
    DROP TABLE item_checks;
    ALTER TABLE interventions DROP CONSTRAINT interventions_case_upload;
    ALTER TABLE interventions ADD CONSTRAINT interventions_org_id_order_id_upload_id_key
      UNIQUE(org_id,order_id,upload_id);
    ALTER TABLE interventions DROP COLUMN group_id;
    DROP INDEX work_orders_report;
    ALTER TABLE work_orders ALTER COLUMN group_id SET NOT NULL;
    """)
