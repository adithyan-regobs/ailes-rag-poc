"""license_number_to_sra_number_and_update_defaults

Revision ID: 1d18118d0816
Revises: fa7d76aed158
Create Date: 2025-07-04 16:07:27.819000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID
from decimal import Decimal

# revision identifiers
revision = '1d18118d0816'
down_revision = 'fa7d76aed158'
branch_labels = None
depends_on = None

def upgrade():
    # Step 1: Add the new column as nullable first
    op.add_column('advisors', sa.Column('sra_number', sa.String(length=100), nullable=True))

    # Step 2: Copy data from license_number to sra_number
    op.execute("UPDATE advisors SET sra_number = license_number WHERE license_number IS NOT NULL")

    # Step 3: Update default values for existing records
    op.execute("UPDATE advisors SET avg_rating = 5.0 WHERE avg_rating IS NULL")
    op.execute("UPDATE advisors SET total_reviews = 100 WHERE total_reviews = 0")

    # Step 4: Make sra_number NOT NULL (now that all records have values)
    op.alter_column('advisors', 'sra_number', nullable=False)

    # Step 5: Add unique constraint to sra_number
    op.create_unique_constraint('uq_advisors_sra_number', 'advisors', ['sra_number'])

    # Step 6: Drop the old license_number column
    op.drop_constraint('advisors_license_number_key', 'advisors', type_='unique')
    op.drop_column('advisors', 'license_number')

def downgrade():
    # Add back license_number column
    op.add_column('advisors', sa.Column('license_number', sa.String(length=100), nullable=True))

    # Copy data back from sra_number to license_number
    op.execute("UPDATE advisors SET license_number = sra_number WHERE sra_number IS NOT NULL")

    # Make license_number NOT NULL
    op.alter_column('advisors', 'license_number', nullable=False)

    # Add unique constraint back to license_number
    op.create_unique_constraint('advisors_license_number_key', 'advisors', ['license_number'])

    # Drop sra_number column and constraint
    op.drop_constraint('uq_advisors_sra_number', 'advisors', type_='unique')
    op.drop_column('advisors', 'sra_number')

    # Revert default values
    op.execute("UPDATE advisors SET avg_rating = NULL WHERE avg_rating = 5.0")
    op.execute("UPDATE advisors SET total_reviews = 0 WHERE total_reviews = 100")