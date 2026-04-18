"""add_case_number_sequence

Revision ID: fa7d76aed158
Revises: d89c5bfb11cf
Create Date: 2025-07-03 18:45:27.538773

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'fa7d76aed158'
down_revision: Union[str, None] = 'd89c5bfb11cf'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create a sequence for case numbers starting at 1001
    op.execute("CREATE SEQUENCE IF NOT EXISTS case_number_seq START WITH 1001")
    
    # If there are existing cases, set the sequence to continue from the highest number
    op.execute("""
        DO $$
        DECLARE
            max_num INTEGER;
        BEGIN
            SELECT COALESCE(MAX(CAST(REPLACE(case_number, 'Case #', '') AS INTEGER)), 1000)
            INTO max_num
            FROM cases
            WHERE case_number LIKE 'Case #%';
            
            PERFORM setval('case_number_seq', max_num + 1, false);
        END $$;
    """)


def downgrade() -> None:
    # Drop the sequence
    op.execute("DROP SEQUENCE IF EXISTS case_number_seq")