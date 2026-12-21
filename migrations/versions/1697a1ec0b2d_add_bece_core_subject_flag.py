
"""Add BECE core subject flag

Revision ID: 1697a1ec0b2d
Revises: 772ffdc36a8f
Create Date: 2026-11-10 19:04:18.230722
"""

from alembic import op
import sqlalchemy as sa


revision = '1697a1ec0b2d'
down_revision = '772ffdc36a8f'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('subjects', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                'is_bece_core',
                sa.Boolean(),
                nullable=False,
                server_default=sa.false()
            )
        )


def downgrade():
    with op.batch_alter_table('subjects', schema=None) as batch_op:
        batch_op.drop_column('is_bece_core')
