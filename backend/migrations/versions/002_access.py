"""Identidad, empresa, membresía, plan simulado y actividad."""

from alembic import op

revision = "002"
down_revision = "001"


def upgrade():
    op.execute("""
    CREATE TABLE users(id uuid PRIMARY KEY DEFAULT gen_random_uuid(), email text UNIQUE NOT NULL,password_hash text NOT NULL, verified boolean DEFAULT false NOT NULL);
    CREATE TABLE sessions(id uuid PRIMARY KEY DEFAULT gen_random_uuid(), user_id uuid NOT NULL REFERENCES users, digest text UNIQUE NOT NULL, expires timestamptz NOT NULL,active_org uuid, revoked boolean NOT NULL DEFAULT false);
    CREATE TABLE tokens(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),user_id uuid NOT NULL REFERENCES users,digest text UNIQUE NOT NULL,purpose text NOT NULL,expires timestamptz NOT NULL,used boolean DEFAULT false NOT NULL);
    CREATE TABLE organizations(id uuid PRIMARY KEY,name text NOT NULL,timezone text NOT NULL,plan text NOT NULL,review_on date NOT NULL,version integer DEFAULT 1 NOT NULL);
    ALTER TABLE sessions ADD FOREIGN KEY(active_org) REFERENCES organizations;
    CREATE TABLE memberships(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),org_id uuid NOT NULL REFERENCES organizations,user_id uuid NOT NULL REFERENCES users,email text NOT NULL,roles text[] NOT NULL, active boolean NOT NULL DEFAULT true,version int NOT NULL DEFAULT 1, UNIQUE(org_id,user_id), UNIQUE(org_id,id));
    CREATE TABLE invites(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),org_id uuid NOT NULL REFERENCES organizations,email text NOT NULL,roles text[] NOT NULL,digest text UNIQUE NOT NULL,expires timestamptz NOT NULL,used boolean NOT NULL DEFAULT false, UNIQUE(org_id,id));
    CREATE TABLE audit(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),org_id uuid NOT NULL REFERENCES organizations,actor uuid REFERENCES users,action text NOT NULL,resource text NOT NULL,created_at timestamptz DEFAULT now() NOT NULL,UNIQUE(org_id,id));
    CREATE INDEX member_access ON memberships(user_id,active);
    CREATE INDEX audit_date ON audit(org_id,created_at DESC,id);
    GRANT SELECT,INSERT,UPDATE ON users,sessions,tokens,organizations,memberships,invites TO cota_app;
    GRANT SELECT,INSERT ON audit TO cota_app;
    CREATE FUNCTION actor_id() RETURNS uuid LANGUAGE sql STABLE AS $$
        SELECT nullif(current_setting('cota.actor',true),'')::uuid
    $$;
    """)
    for table in ["organizations", "memberships", "invites", "audit"]:
        org = "id" if table == "organizations" else "org_id"
        op.execute(f"""ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
        ALTER TABLE {table} FORCE ROW LEVEL SECURITY;
        CREATE POLICY scope ON {table} TO cota_app USING({org}=current_org()) WITH CHECK({org}=current_org())""")
    op.execute("""
    CREATE POLICY my_membership ON memberships FOR SELECT TO cota_app USING (user_id=actor_id());
    CREATE POLICY list_own ON organizations FOR SELECT TO cota_app USING (EXISTS (SELECT 1 FROM memberships m WHERE m.org_id=organizations.id AND m.active AND m.user_id=actor_id()));
    CREATE POLICY redeem ON invites FOR SELECT TO cota_app USING (digest=current_setting('cota.invite',true) AND email=(SELECT email FROM users WHERE id=actor_id()));
    """)


def downgrade():
    op.execute(
        "DROP TABLE audit,invites,memberships,sessions,tokens,organizations,users; DROP FUNCTION actor_id()"
    )
