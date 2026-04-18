"""add is_verified field to advisors table

Revision ID: 00d68ff25983
Revises: 421c032f0ade
Create Date: 2025-06-25 14:49:19.985473

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '00d68ff25983'
down_revision: Union[str, None] = '421c032f0ade'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('advisors', sa.Column('is_verified', sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    op.drop_column('advisors', 'is_verified')