
"""Add class section organisation setting

Revision ID: 5be489625c43
Revises: 58b47bac5a18
Create Date: 2026-11-06 18:20:18.383987
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '5be489625c43'
down_revision = '58b47bac5a18'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('classes', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                'has_sections',
                sa.Boolean(),
                server_default=sa.text('true'),
                nullable=False
            )
        )


def downgrade():
    with op.batch_alter_table('classes', schema=None) as batch_op:
        batch_op.drop_column('has_sections')
