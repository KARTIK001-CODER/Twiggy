"""Phase 3 safety engine & two-phase order confirmation schema

Revision ID: 0004_phase3_safety
Revises: 0003_phase2_commerce
Create Date: 2026-12-26
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0004_phase3_safety"
down_revision: Union[str, Sequence[str], None] = "0003_phase2_commerce"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("user_profiles", sa.Column("default_budget_inr", sa.Integer(), nullable=True))
    op.drop_constraint("ck_user_profiles_diet_preference", "user_profiles", type_="check")
    op.create_check_constraint(
        "ck_user_profiles_diet_preference",
        "user_profiles",
        "diet_preference IS NULL OR diet_preference IN ('veg', 'egg', 'eggetarian', 'nonveg', 'jain')",
    )
    op.create_check_constraint(
        "ck_user_profiles_default_budget_non_negative",
        "user_profiles",
        "default_budget_inr IS NULL OR default_budget_inr >= 0",
    )

    op.alter_column("order_confirmations", "order_id", existing_type=postgresql.UUID(as_uuid=True), nullable=True)
    op.add_column(
        "order_confirmations",
        sa.Column("cart_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "order_confirmations",
        sa.Column("cart_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
    )
    op.add_column(
        "order_confirmations",
        sa.Column("requires_high_value_confirmation", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column(
        "order_confirmations",
        sa.Column("is_consumed", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.create_foreign_key(
        "fk_order_confirmations_cart_id",
        "order_confirmations",
        "carts",
        ["cart_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_unique_constraint("uq_order_confirmations_token_hash", "order_confirmations", ["token_hash"])


def downgrade() -> None:
    op.drop_constraint("uq_order_confirmations_token_hash", "order_confirmations", type_="unique")
    op.drop_constraint("fk_order_confirmations_cart_id", "order_confirmations", type_="foreignkey")
    op.drop_column("order_confirmations", "is_consumed")
    op.drop_column("order_confirmations", "requires_high_value_confirmation")
    op.drop_column("order_confirmations", "cart_snapshot")
    op.drop_column("order_confirmations", "cart_id")
    op.alter_column("order_confirmations", "order_id", existing_type=postgresql.UUID(as_uuid=True), nullable=False)

    op.drop_constraint("ck_user_profiles_default_budget_non_negative", "user_profiles", type_="check")
    op.drop_constraint("ck_user_profiles_diet_preference", "user_profiles", type_="check")
    op.create_check_constraint(
        "ck_user_profiles_diet_preference",
        "user_profiles",
        "diet_preference IS NULL OR diet_preference IN ('veg', 'egg', 'nonveg', 'jain')",
    )
    op.drop_column("user_profiles", "default_budget_inr")
