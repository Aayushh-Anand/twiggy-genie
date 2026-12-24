"""Phase 7: durable Genie conversations and approval leases."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "twiggy_genie_phase7"
down_revision = 'ea4b54d665a6'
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
