"""Órdenes de mantenimiento y evidencia original de intervención."""

from alembic import op

revision = "008"
down_revision = "007"


def upgrade():
    op.execute("""
    ALTER TABLE visit_approvals ADD CONSTRAINT visit_approvals_scope_id UNIQUE(org_id,visit_id,id);
    CREATE TABLE work_orders(
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), org_id uuid NOT NULL,
      visit_id uuid NOT NULL, approval_id uuid NOT NULL, group_id uuid NOT NULL,
      assignee_id uuid NOT NULL REFERENCES users, assigned_by uuid NOT NULL REFERENCES users,
      due_on date NOT NULL, instructions text NOT NULL,
      state text NOT NULL DEFAULT 'assigned' CHECK(state IN ('assigned','submitted','closed','reopened')),
      version int NOT NULL DEFAULT 1, created_at timestamptz NOT NULL DEFAULT now(),
      UNIQUE(org_id,id), UNIQUE(org_id,visit_id,group_id),
      FOREIGN KEY(org_id,visit_id,approval_id) REFERENCES visit_approvals(org_id,visit_id,id),
      FOREIGN KEY(org_id,assignee_id) REFERENCES memberships(org_id,user_id));
    CREATE INDEX orders_assignee ON work_orders(org_id,assignee_id,state,due_on);
    CREATE TABLE order_uploads(
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), org_id uuid NOT NULL, order_id uuid NOT NULL,
      author uuid NOT NULL REFERENCES users, name text NOT NULL, source text NOT NULL,
      attribution text NOT NULL, license text NOT NULL, size bigint NOT NULL CHECK(size>0),
      sha256 text NOT NULL, received bigint NOT NULL DEFAULT 0 CHECK(received BETWEEN 0 AND size),
      expires timestamptz NOT NULL, state text NOT NULL DEFAULT 'open' CHECK(state IN ('open','complete')),
      mime text, created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(org_id,order_id,id),
      UNIQUE(org_id,order_id,author,sha256), FOREIGN KEY(org_id,order_id) REFERENCES work_orders(org_id,id));
    CREATE TABLE interventions(
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), org_id uuid NOT NULL, order_id uuid NOT NULL,
      upload_id uuid NOT NULL, author uuid NOT NULL REFERENCES users, note text NOT NULL,
      occurred_at timestamptz NOT NULL, created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(org_id,id),
      UNIQUE(org_id,order_id,upload_id), FOREIGN KEY(org_id,order_id) REFERENCES work_orders(org_id,id),
      FOREIGN KEY(org_id,order_id,upload_id) REFERENCES order_uploads(org_id,order_id,id));
    """)
    for table in ("work_orders", "order_uploads", "interventions"):
        op.execute(f"""ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
        ALTER TABLE {table} FORCE ROW LEVEL SECURITY;
        CREATE POLICY scope ON {table} TO cota_app USING(org_id=current_org()) WITH CHECK(org_id=current_org());
        GRANT SELECT,INSERT ON {table} TO cota_app;""")
    op.execute("GRANT UPDATE ON work_orders,order_uploads TO cota_app")


def downgrade():
    op.execute(
        "DROP TABLE interventions,order_uploads,work_orders; ALTER TABLE visit_approvals DROP CONSTRAINT visit_approvals_scope_id"
    )
