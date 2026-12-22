"""Dispositivos móviles para avisos push y lectura de las invitaciones propias."""

from alembic import op

revision = "020"
down_revision = "019"


def upgrade():
    op.execute("""
    CREATE TABLE device_tokens(
      token text PRIMARY KEY, user_id uuid NOT NULL REFERENCES users,
      updated_at timestamptz NOT NULL DEFAULT now());
    CREATE INDEX device_owner ON device_tokens(user_id);
    GRANT SELECT,INSERT,UPDATE,DELETE ON device_tokens TO cota_app;
    GRANT SELECT,DELETE ON device_tokens TO cota_worker;
    CREATE POLICY my_invites ON invites FOR SELECT TO cota_app
      USING (email=(SELECT email FROM users WHERE id=actor_id()));
    CREATE POLICY invited ON organizations FOR SELECT TO cota_app USING (EXISTS (
      SELECT 1 FROM invites i WHERE i.org_id=organizations.id AND NOT i.used AND i.expires>now()
      AND i.email=(SELECT email FROM users WHERE id=actor_id())));
    GRANT SELECT ON audit TO cota_worker;
    CREATE POLICY requester ON audit FOR SELECT TO cota_worker USING(org_id=current_org());
    """)


def downgrade():
    op.execute("""
    DROP POLICY requester ON audit; REVOKE SELECT ON audit FROM cota_worker;
    DROP POLICY invited ON organizations; DROP POLICY my_invites ON invites;
    DROP TABLE device_tokens""")
