"""add tables for written answers (saved answers + daily usage)

Also adds a text-search index on hadith so finding hadith for a question
stays fast.

Revision ID: d5f9b3c72a18
Revises: c4e8a2b61f07
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d5f9b3c72a18"
down_revision: Union[str, None] = "c4e8a2b61f07"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ask_answers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("question_key", sa.String(300), nullable=False),
        sa.Column("question", sa.String(400), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("sources_json", sa.Text(), nullable=False),
        sa.Column("model", sa.String(80), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_ask_answers_question_key", "ask_answers", ["question_key"], unique=True)

    op.create_table(
        "ask_usage",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("used_on", sa.Date(), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("user_id", "used_on", name="uq_ask_usage_user_day"),
    )
    op.create_index("ix_ask_usage_user_id", "ask_usage", ["user_id"])

    # Speed-up for the hadith search. Table and column names are read from the
    # app's own model so they cannot be mistyped here.
    try:
        from app.models.hadith import Hadith

        table = Hadith.__table__.name
        column = Hadith.text_english.property.columns[0].name
    except Exception:
        table = column = None
    if table and column:
        op.execute(
            f"CREATE INDEX IF NOT EXISTS ix_{table}_{column}_fts "
            f"ON {table} USING gin (to_tsvector('english', {column}))"
        )


def downgrade() -> None:
    try:
        from app.models.hadith import Hadith

        table = Hadith.__table__.name
        column = Hadith.text_english.property.columns[0].name
        op.execute(f"DROP INDEX IF EXISTS ix_{table}_{column}_fts")
    except Exception:
        pass
    op.drop_index("ix_ask_usage_user_id", table_name="ask_usage")
    op.drop_table("ask_usage")
    op.drop_index("ix_ask_answers_question_key", table_name="ask_answers")
    op.drop_table("ask_answers")
