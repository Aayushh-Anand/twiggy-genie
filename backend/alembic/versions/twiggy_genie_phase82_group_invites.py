"""Phase 8.2: expiring shared-cart invites."""
from alembic import op
import sqlalchemy as sa

revision = "twiggy_genie_phase82"
down_revision = 'twiggy_genie_phase7'
branch_labels = None
depends_on = None

def upgrade():
    op.create_table(
        "group_invites",
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("cart_id", sa.Uuid(), sa.ForeignKey("carts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("profile_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked", sa.Boolean(), nullable=False, server_default=sa.false()),
    )

def downgrade():
    op.drop_table("group_invites")
