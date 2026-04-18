"""rename auth0_id to clerk_id in users table

Revision ID: 421c032f0ade
Revises: 006c01f4648a
Create Date: 2025-06-03 11:07:37.598176

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '421c032f0ade'
down_revision: Union[str, None] = '006c01f4648a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Rename the column from auth0_id to clerk_id
    op.alter_column('users', 'auth0_id', new_column_name='clerk_id')
    
    # Rename the index
    op.drop_index('ix_users_auth0_id', table_name='users')
    op.create_index(op.f('ix_users_clerk_id'), 'users', ['clerk_id'], unique=True)


def downgrade() -> None:
    # Rename the column back from clerk_id to auth0_id
    op.alter_column('users', 'clerk_id', new_column_name='auth0_id')
    
    # Rename the index back
    op.drop_index(op.f('ix_users_clerk_id'), table_name='users')
    op.create_index('ix_users_auth0_id', 'users', ['auth0_id'], unique=True)