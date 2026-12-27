"""phase2 foundations: llm_usage and sync_cursors

Revision ID: 0002
Revises: 0001
"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "llm_usage",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("task", sa.String(length=80), nullable=False),
        sa.Column("provider", sa.String(length=40), nullable=False),
        sa.Column("model", sa.String(length=80), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("cost_usd", sa.Numeric(precision=12, scale=6), nullable=False),
        sa.Column("cached", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("response_json", sa.JSON(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_llm_usage_task"), "llm_usage", ["task"], unique=False)
    op.create_index(op.f("ix_llm_usage_request_hash"), "llm_usage", ["request_hash"], unique=False)
    op.create_index(op.f("ix_llm_usage_status"), "llm_usage", ["status"], unique=False)
    op.create_index("ix_llm_usage_created_status", "llm_usage", ["created_at", "status"], unique=False)

    op.create_table(
        "sync_cursors",
        sa.Column("source", sa.String(length=120), nullable=False),
        sa.Column("cursor", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("source"),
    )


def downgrade() -> None:
    op.drop_table("sync_cursors")
    op.drop_index("ix_llm_usage_created_status", table_name="llm_usage")
    op.drop_index(op.f("ix_llm_usage_status"), table_name="llm_usage")
    op.drop_index(op.f("ix_llm_usage_request_hash"), table_name="llm_usage")
    op.drop_index(op.f("ix_llm_usage_task"), table_name="llm_usage")
    op.drop_table("llm_usage")
