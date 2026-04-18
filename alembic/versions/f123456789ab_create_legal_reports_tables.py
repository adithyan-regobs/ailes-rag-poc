"""create_legal_reports_tables

Revision ID: f123456789ab
Revises: ed362aaa432b
Create Date: 2025-08-02 15:45:00.000000

This migration creates legal reports tables for storing AI-generated
judgment and explanatory reports with version history.

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'f123456789ab'
down_revision: Union[str, None] = 'ed362aaa432b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create legal_reports table only if it doesn't exist
    op.execute("""
        CREATE TABLE IF NOT EXISTS legal_reports (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            case_id UUID NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
            created_by_user_id UUID NOT NULL REFERENCES users(id),
            judgment_report TEXT NOT NULL,
            explanatory_report TEXT,
            chat_summary_used TEXT,
            form_e_data_used JSONB,
            legal_laws_used TEXT,
            version INTEGER NOT NULL DEFAULT 1,
            is_current BOOLEAN NOT NULL DEFAULT TRUE,
            status VARCHAR(50) NOT NULL DEFAULT 'active',
            created_at TIMESTAMP NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMP NOT NULL DEFAULT NOW()
        );
    """)
    
    # Create legal_report_history table only if it doesn't exist
    op.execute("""
        CREATE TABLE IF NOT EXISTS legal_report_history (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            report_id UUID NOT NULL REFERENCES legal_reports(id) ON DELETE CASCADE,
            version INTEGER NOT NULL,
            judgment_report TEXT NOT NULL,
            explanatory_report TEXT,
            changed_by_user_id UUID NOT NULL REFERENCES users(id),
            change_description TEXT,
            changed_fields TEXT[],
            created_at TIMESTAMP NOT NULL DEFAULT NOW()
        );
    """)
    
    # Create indexes only if they don't exist
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_legal_reports_case_id 
        ON legal_reports(case_id);
    """)
    
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_legal_reports_is_current 
        ON legal_reports(case_id, is_current);
    """)
    
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_legal_reports_status 
        ON legal_reports(status);
    """)
    
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_legal_reports_created_by 
        ON legal_reports(created_by_user_id);
    """)
    
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_legal_report_history_report_id 
        ON legal_report_history(report_id);
    """)
    
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_legal_report_history_version 
        ON legal_report_history(report_id, version);
    """)
    
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_legal_report_history_changed_by 
        ON legal_report_history(changed_by_user_id);
    """)
    
    # Add unique constraint to ensure only one current report per case
    op.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_legal_reports_case_current 
        ON legal_reports(case_id) 
        WHERE is_current = TRUE;
    """)


def downgrade() -> None:
    # Drop in reverse order due to foreign keys
    op.execute("DROP INDEX IF EXISTS idx_legal_reports_case_current;")
    op.execute("DROP INDEX IF EXISTS idx_legal_report_history_changed_by;")
    op.execute("DROP INDEX IF EXISTS idx_legal_report_history_version;")
    op.execute("DROP INDEX IF EXISTS idx_legal_report_history_report_id;")
    op.execute("DROP INDEX IF EXISTS idx_legal_reports_created_by;")
    op.execute("DROP INDEX IF EXISTS idx_legal_reports_status;")
    op.execute("DROP INDEX IF EXISTS idx_legal_reports_is_current;")
    op.execute("DROP INDEX IF EXISTS idx_legal_reports_case_id;")
    op.execute("DROP TABLE IF EXISTS legal_report_history;")
    op.execute("DROP TABLE IF EXISTS legal_reports;")