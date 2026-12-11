"""add email verification columns to users

Existing accounts are marked verified so nobody who already signed up gets
locked out; new accounts start unverified (server default false).

Revision ID: c4e8a2b61f07
Revises: b7d2e4f19a35
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c4e8a2b61f07"
down_revision: Union[str, None] = "b7d2e4f19a35"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Added as TRUE so all existing rows count as verified ...
    op.add_column("users", sa.Column("is_verified", sa.Boolean(), nullable=False, server_default=sa.true()))
    # ... then the default flips to FALSE for every account created from now on.
    op.alter_column("users", "is_verified", server_default=sa.false())
    op.add_column("users", sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("verification_sent_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "verification_sent_at")
    op.drop_column("users", "verified_at")
    op.drop_column("users", "is_verified")
