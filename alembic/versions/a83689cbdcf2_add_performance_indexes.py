"""add_performance_indexes

Revision ID: a83689cbdcf2
Revises: d2fc8a32e86f
Create Date: 2025-07-01 21:46:40.678216

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a83689cbdcf2'
down_revision: Union[str, None] = 'd2fc8a32e86f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Users table indexes for admin queries
    op.create_index('idx_users_role_active', 'users', ['role', 'is_active'])
    op.create_index('idx_users_created_at', 'users', ['created_at'])
    
    # Cases table indexes for client queries  
    op.create_index('idx_cases_client_status', 'cases', ['client_id', 'status'])
    op.create_index('idx_cases_client_advisor', 'cases', ['client_id', 'advisor_id'])
    op.create_index('idx_cases_advisor_status', 'cases', ['advisor_id', 'status'])
    op.create_index('idx_cases_status_created', 'cases', ['status', 'created_at'])
    
    # Advisors table indexes
    op.create_index('idx_advisors_verified_status', 'advisors', ['is_verified', 'status'])


def downgrade() -> None:
    # Drop indexes in reverse order
    op.drop_index('idx_advisors_verified_status', 'advisors')
    op.drop_index('idx_cases_status_created', 'cases')
    op.drop_index('idx_cases_advisor_status', 'cases')
    op.drop_index('idx_cases_client_advisor', 'cases')
    op.drop_index('idx_cases_client_status', 'cases')
    op.drop_index('idx_users_created_at', 'users')
    op.drop_index('idx_users_role_active', 'users')