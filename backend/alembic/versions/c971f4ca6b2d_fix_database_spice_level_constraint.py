"""Fix database spice level constraint

Revision ID: c971f4ca6b2d
Revises: cb48bd6094e9
Create Date: 2026-12-23 09:30:22.722293

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c971f4ca6b2d'
down_revision: Union[str, Sequence[str], None] = 'cb48bd6094e9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE public.dishes
        DROP CONSTRAINT IF EXISTS ck_dish_spice_level
    """)

    op.execute("""
        ALTER TABLE public.dishes
        ADD CONSTRAINT ck_dish_spice_level
        CHECK (spice_level BETWEEN 0 AND 5)
    """)


def downgrade() -> None:
    op.execute("""
        ALTER TABLE public.dishes
        DROP CONSTRAINT IF EXISTS ck_dish_spice_level
    """)

    op.execute("""
        ALTER TABLE public.dishes
        ADD CONSTRAINT ck_dish_spice_level
        CHECK (spice_level BETWEEN 1 AND 5)
    """)