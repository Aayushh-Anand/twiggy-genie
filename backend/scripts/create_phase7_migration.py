"""Write one non-destructive migration on top of the project's actual Alembic head.
Run from backend after registering AgentConversation in app/models/__init__.py.
"""
from pathlib import Path
from alembic.config import Config
from alembic.script import ScriptDirectory

REVISION = "twiggy_genie_phase7"
TEMPLATE = '''"""Phase 7: durable Genie conversations and approval leases."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "twiggy_genie_phase7"
down_revision = __HEAD__
branch_labels = None
depends_on = None

def upgrade():
    op.create_table(
        "agent_conversations",
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("state", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("lease_token", sa.Uuid(), nullable=True),
        sa.Column("lease_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("id"),
        sa.CheckConstraint("(lease_token IS NULL) = (lease_until IS NULL)", name="ck_agent_conversation_lease"),
    )

def downgrade():
    op.drop_table("agent_conversations")
'''

def main():
    config_path = Path("alembic.ini")
    if not config_path.is_file():
        raise SystemExit("Run from backend (alembic.ini not found).")
    script = ScriptDirectory.from_config(Config(str(config_path)))
    heads = script.get_heads()
    if len(heads) != 1:
        raise SystemExit(f"Expected one existing Alembic head, found {heads}. Resolve migration history first.")
    if REVISION in heads:
        print("Phase 7 migration already exists.")
        return
    if any(revision.revision == REVISION for revision in script.walk_revisions()):
        print("Phase 7 migration already exists in migration history.")
        return
    path = Path(script.versions) / "twiggy_genie_phase7_agent_conversations.py"
    with path.open("x", encoding="utf-8") as f:
        f.write(TEMPLATE.replace("__HEAD__", repr(heads[0])))
    print(f"Created {path}; down_revision={heads[0]}. Inspect it, then run alembic upgrade head.")

if __name__ == "__main__":
    main()
