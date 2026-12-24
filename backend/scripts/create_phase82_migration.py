"""Create an additive migration at the actual current Alembic head."""
from pathlib import Path
from alembic.config import Config
from alembic.script import ScriptDirectory

REVISION = "twiggy_genie_phase82"
TEMPLATE = '''"""Phase 8.2: expiring shared-cart invites."""
from alembic import op
import sqlalchemy as sa

revision = "twiggy_genie_phase82"
down_revision = __HEAD__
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
'''

def main():
    if not Path("alembic.ini").is_file():
        raise SystemExit("Run from backend (alembic.ini not found).")
    script = ScriptDirectory.from_config(Config("alembic.ini"))
    heads = script.get_heads()
    if any(r.revision == REVISION for r in script.walk_revisions()):
        print("Phase 8.2 migration already exists.")
        return
    if len(heads) != 1:
        raise SystemExit(f"Expected a single migration head, got {heads}. Resolve first.")
    path = Path(script.versions) / "twiggy_genie_phase82_group_invites.py"
    with path.open("x", encoding="utf-8") as f:
        f.write(TEMPLATE.replace("__HEAD__", repr(heads[0])))
    print(f"Created {path}; inspect and run alembic upgrade head.")

if __name__ == "__main__":
    main()
