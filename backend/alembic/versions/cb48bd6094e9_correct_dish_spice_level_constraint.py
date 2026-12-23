"""Correct dish spice level constraint

Revision ID: cb48bd6094e9
Revises: a53078ca4a04
Create Date: 2026-12-23 01:28:11.899859

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'cb48bd6094e9'
down_revision: Union[str, Sequence[str], None] = 'a53078ca4a04'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
