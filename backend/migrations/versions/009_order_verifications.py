"""Comparación visual de visitas y decisiones de verificación."""

from alembic import op

revision = "009"
down_revision = "008"


def upgrade():
    op.execute("""
    ALTER TABLE interventions ADD CONSTRAINT interventions_order_id UNIQUE(org_id,order_id,id);
    CREATE TABLE order_verifications(
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), org_id uuid NOT NULL, order_id uuid NOT NULL,
      intervention_id uuid NOT NULL, after_visit_id uuid NOT NULL, after_approval_id uuid NOT NULL,
      author uuid NOT NULL REFERENCES users, revision int NOT NULL,
      visibility text NOT NULL, outcome text NOT NULL, action text NOT NULL CHECK(action IN ('record','close','reopen')),
      reason text NOT NULL, uncertainty text NOT NULL, evidence jsonb NOT NULL,
      created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(org_id,order_id,revision),
      FOREIGN KEY(org_id,order_id) REFERENCES work_orders(org_id,id),
      FOREIGN KEY(org_id,order_id,intervention_id) REFERENCES interventions(org_id,order_id,id),
      FOREIGN KEY(org_id,after_visit_id,after_approval_id) REFERENCES visit_approvals(org_id,visit_id,id));
    ALTER TABLE order_verifications ENABLE ROW LEVEL SECURITY;
    ALTER TABLE order_verifications FORCE ROW LEVEL SECURITY;
    CREATE POLICY scope ON order_verifications TO cota_app USING(org_id=current_org()) WITH CHECK(org_id=current_org());
    GRANT SELECT,INSERT ON order_verifications TO cota_app;
    """)


def downgrade():
    op.execute(
        "DROP TABLE order_verifications; ALTER TABLE interventions DROP CONSTRAINT interventions_order_id"
    )
