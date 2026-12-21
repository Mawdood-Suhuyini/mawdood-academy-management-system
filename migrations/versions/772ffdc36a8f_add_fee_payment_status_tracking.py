
"""Add fee payment status tracking

Revision ID: 772ffdc36a8f
Revises: 5be489625c43
Create Date: 2026-11-10 16:16:06.549514

"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '772ffdc36a8f'
down_revision = '5be489625c43'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('student_fees', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                'payment_status',
                sa.String(length=10),
                nullable=False,
                server_default='not_paid'
            )
        )

        batch_op.add_column(
            sa.Column(
                'status_updated_by',
                sa.Integer(),
                nullable=True
            )
        )

        batch_op.add_column(
            sa.Column(
                'status_updated_at',
                sa.DateTime(),
                nullable=True
            )
        )

        batch_op.create_foreign_key(
            'fk_student_fees_status_updated_by_users',
            'users',
            ['status_updated_by'],
            ['id']
        )

        batch_op.create_check_constraint(
            'valid_student_fee_payment_status',
            "payment_status IN ('paid', 'not_paid')"
        )

        batch_op.alter_column(
            'payment_status',
            existing_type=sa.String(length=10),
            existing_nullable=False,
            server_default=None
        )


def downgrade():
    with op.batch_alter_table('student_fees', schema=None) as batch_op:
        batch_op.drop_constraint(
            'valid_student_fee_payment_status',
            type_='check'
        )

        batch_op.drop_constraint(
            'fk_student_fees_status_updated_by_users',
            type_='foreignkey'
        )

        batch_op.drop_column('status_updated_at')
        batch_op.drop_column('status_updated_by')
        batch_op.drop_column('payment_status')
