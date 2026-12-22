"""Preferencias optativas de proveedores y borradores sustentados."""

from alembic import op

revision = "011"
down_revision = "010"


def upgrade():
    op.execute("""
    ALTER TABLE organizations ADD COLUMN local_text_enabled boolean NOT NULL DEFAULT false;
    ALTER TABLE organizations ADD COLUMN api_text_enabled boolean NOT NULL DEFAULT false;
    CREATE TABLE text_drafts(
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), org_id uuid NOT NULL, report_id uuid NOT NULL,
      author uuid NOT NULL REFERENCES users, provider_requested text NOT NULL CHECK(provider_requested IN ('template','local','api')),
      provider_used text NOT NULL CHECK(provider_used IN ('template','local','api')), fallback_reason text,
      input_digest text NOT NULL, content jsonb NOT NULL, source_ids jsonb NOT NULL,
      created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(org_id,id),
      FOREIGN KEY(org_id,report_id) REFERENCES reports(org_id,id));
    CREATE INDEX drafts_report ON text_drafts(org_id,report_id,created_at DESC);
    ALTER TABLE text_drafts ENABLE ROW LEVEL SECURITY;
    ALTER TABLE text_drafts FORCE ROW LEVEL SECURITY;
    CREATE POLICY scope ON text_drafts TO cota_app USING(org_id=current_org()) WITH CHECK(org_id=current_org());
    GRANT SELECT,INSERT ON text_drafts TO cota_app;
    """)


def downgrade():
    op.execute("DROP TABLE text_drafts; ALTER TABLE organizations DROP COLUMN local_text_enabled, DROP COLUMN api_text_enabled")
