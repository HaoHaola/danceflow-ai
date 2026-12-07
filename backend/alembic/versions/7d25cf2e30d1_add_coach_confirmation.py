"""Add Coach thread ownership, save receipts and structured session details."""

from alembic import op
import sqlalchemy as sa


revision = "7d25cf2e30d1"
down_revision = "3a8c917be402"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("training_sessions", sa.Column("scheduled_date", sa.Date(), nullable=True))
    op.add_column("training_sessions", sa.Column("activities", sa.JSON(), nullable=True))
    op.create_table(
        "coach_threads",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_coach_threads_user"),
        mysql_engine="InnoDB",
    )
    op.create_index("ix_coach_threads_user_id", "coach_threads", ["user_id"])
    op.create_table(
        "coach_save_receipts",
        sa.Column("thread_id", sa.String(32), primary_key=True),
        sa.Column("key", sa.String(64, collation="utf8mb4_bin"), primary_key=True),
        sa.Column("draft_version", sa.Integer(), nullable=False),
        sa.Column("plan_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["thread_id"], ["coach_threads.id"], name="fk_coach_receipt_thread"),
        sa.ForeignKeyConstraint(["plan_id"], ["training_plans.id"], name="fk_coach_receipt_plan"),
        sa.UniqueConstraint("thread_id", "draft_version", name="uq_coach_save_thread_version"),
        mysql_engine="InnoDB",
    )


def downgrade() -> None:
    op.drop_table("coach_save_receipts")
    op.drop_table("coach_threads")
    op.drop_column("training_sessions", "activities")
    op.drop_column("training_sessions", "scheduled_date")
