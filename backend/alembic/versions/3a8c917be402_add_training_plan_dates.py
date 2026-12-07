"""Add compatible date ranges for Coach training plans."""

from alembic import op
import sqlalchemy as sa


revision = "3a8c917be402"
down_revision = "10f04d5c9b21"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("training_plans", sa.Column("start_date", sa.Date(), nullable=True))
    op.add_column("training_plans", sa.Column("rationale", sa.Text(), nullable=True))
    op.add_column("training_plans", sa.Column(
        "status", sa.String(12), server_default="active", nullable=False
    ))
    op.create_check_constraint(
        "ck_training_plans_status", "training_plans",
        "status IN ('active', 'completed', 'cancelled')",
    )
    op.create_index("ix_training_plans_user_start_date", "training_plans", ["user_id", "start_date"])


def downgrade() -> None:
    op.drop_index("ix_training_plans_user_start_date", table_name="training_plans")
    op.drop_constraint("ck_training_plans_status", "training_plans", type_="check")
    op.drop_column("training_plans", "status")
    op.drop_column("training_plans", "rationale")
    op.drop_column("training_plans", "start_date")
