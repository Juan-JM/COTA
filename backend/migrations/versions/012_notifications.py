"""Estado de lectura personal de avisos derivados de eventos."""

from alembic import op

revision = "012"
down_revision = "011"


def upgrade():
    op.execute("""
    CREATE TABLE notification_reads(
      id uuid PRIMARY KEY, org_id uuid NOT NULL, user_id uuid NOT NULL REFERENCES users,
      read_at timestamptz, UNIQUE(org_id,user_id,id),
      FOREIGN KEY(org_id,user_id) REFERENCES memberships(org_id,user_id));
    ALTER TABLE notification_reads ENABLE ROW LEVEL SECURITY;
    ALTER TABLE notification_reads FORCE ROW LEVEL SECURITY;
    CREATE POLICY scope ON notification_reads TO cota_app USING(org_id=current_org() AND user_id=actor_id())
      WITH CHECK(org_id=current_org() AND user_id=actor_id());
    GRANT SELECT,INSERT,UPDATE ON notification_reads TO cota_app;
    """)


def downgrade():
    op.execute("DROP TABLE notification_reads")
