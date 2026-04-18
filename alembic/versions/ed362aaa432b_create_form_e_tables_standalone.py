"""create_form_e_tables_standalone

Revision ID: ed362aaa432b
Revises: a1c352f4d89a
Create Date: 2025-08-02 14:30:07.625119

This migration creates FormE tables independently of the broken revision chain.
It can be deployed to Cloud SQL without conflicts.

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'ed362aaa432b'
down_revision: Union[str, None] = 'a1c352f4d89a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create form_e_submissions table only if it doesn't exist
    # This prevents conflicts if table already exists
    op.execute("""
        CREATE TABLE IF NOT EXISTS form_e_submissions (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            case_id UUID NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
            user_id UUID NOT NULL REFERENCES users(id),
            general_information JSONB NOT NULL DEFAULT '{}',
            financial_details JSONB NOT NULL DEFAULT '{}',
            other_information JSONB NOT NULL DEFAULT '{}',
            sought_outcome JSONB NOT NULL DEFAULT '{}',
            submitted_at TIMESTAMP NOT NULL DEFAULT NOW(),
            created_at TIMESTAMP NOT NULL DEFAULT NOW()
        );
    """)
    
    # Create form_e_history table only if it doesn't exist
    op.execute("""
        CREATE TABLE IF NOT EXISTS form_e_history (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            form_e_id UUID NOT NULL REFERENCES form_e_submissions(id) ON DELETE CASCADE,
            version INTEGER NOT NULL,
            user_id UUID NOT NULL REFERENCES users(id),
            general_information JSONB,
            financial_details JSONB,
            other_information JSONB,
            sought_outcome JSONB,
            submitted_at TIMESTAMP
        );
    """)
    
    # Create indexes only if they don't exist
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_form_e_submissions_case_id 
        ON form_e_submissions(case_id);
    """)
    
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_form_e_submissions_user_id 
        ON form_e_submissions(user_id);
    """)
    
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_form_e_history_form_e_id 
        ON form_e_history(form_e_id);
    """)
    
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_form_e_history_version 
        ON form_e_history(form_e_id, version);
    """)


def downgrade() -> None:
    # Drop in reverse order due to foreign keys
    op.execute("DROP INDEX IF EXISTS idx_form_e_history_version;")
    op.execute("DROP INDEX IF EXISTS idx_form_e_history_form_e_id;")
    op.execute("DROP INDEX IF EXISTS idx_form_e_submissions_user_id;")
    op.execute("DROP INDEX IF EXISTS idx_form_e_submissions_case_id;")
    op.execute("DROP TABLE IF EXISTS form_e_history;")
    op.execute("DROP TABLE IF EXISTS form_e_submissions;")