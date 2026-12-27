"""Allow spice_level 0 for non-spicy dishes in supplied dataset

Revision ID: 0002_allow_spice_level_zero
Revises: 0001_initial_schema
Create Date: 2026-12-26
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0002_allow_spice_level_zero"
down_revision: Union[str, Sequence[str], None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("ck_dishes_spice_level", "dishes", type_="check")
    op.create_check_constraint(
        "ck_dishes_spice_level", "dishes", "spice_level BETWEEN 0 AND 5"
    )


def downgrade() -> None:
    op.drop_constraint("ck_dishes_spice_level", "dishes", type_="check")
    op.create_check_constraint(
        "ck_dishes_spice_level", "dishes", "spice_level BETWEEN 1 AND 5"
    )
