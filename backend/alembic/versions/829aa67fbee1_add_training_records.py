"""Store individual training reports and their confirmation receipts."""

from alembic import op
import sqlalchemy as sa


revision = "829aa67fbee1"
down_revision = "7d25cf2e30d1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "training_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column("performed_on", sa.Date(), nullable=False),
        sa.Column("actual_minutes", sa.Integer(), nullable=False),
        sa.Column("activity_results", sa.JSON(), nullable=False),
        sa.Column("perceived_difficulty", sa.Integer(), nullable=True),
        sa.Column("feedback", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["session_id"], ["training_sessions.id"], name="fk_training_record_session"),
        sa.CheckConstraint("actual_minutes BETWEEN 1 AND 1440", name="ck_training_record_minutes"),
        sa.CheckConstraint("perceived_difficulty BETWEEN 1 AND 5", name="ck_training_record_difficulty"),
        mysql_engine="InnoDB",
    )
    op.create_index("ix_training_records_session_id", "training_records", ["session_id"])
    op.add_column("coach_save_receipts", sa.Column("record_id", sa.Integer(), nullable=True))
    op.alter_column("coach_save_receipts", "plan_id", existing_type=sa.Integer(), nullable=True)
    op.create_foreign_key(
        "fk_coach_receipt_record", "coach_save_receipts", "training_records", ["record_id"], ["id"]
    )
    op.create_check_constraint(
        "ck_coach_receipt_one_result", "coach_save_receipts", "(plan_id IS NULL) <> (record_id IS NULL)"
    )


def downgrade() -> None:
    connection = op.get_bind()
    if connection.scalar(sa.text("SELECT COUNT(*) FROM coach_save_receipts WHERE record_id IS NOT NULL")):
        raise RuntimeError("Downgrade requires an empty Training Record receipt set.")
    op.drop_constraint("ck_coach_receipt_one_result", "coach_save_receipts", type_="check")
    op.drop_constraint("fk_coach_receipt_record", "coach_save_receipts", type_="foreignkey")
    op.drop_column("coach_save_receipts", "record_id")
    op.alter_column("coach_save_receipts", "plan_id", existing_type=sa.Integer(), nullable=False)
    op.drop_table("training_records")
