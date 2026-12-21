
"""Remove unnecessary teacher attendance table

Revision ID: b838d7175600
Revises: fb1be6c895ab
Create Date: 2026-11-04 16:15:33.131803
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql


# Revision identifiers, used by Alembic.
revision = "b838d7175600"
down_revision = "fb1be6c895ab"
branch_labels = None
depends_on = None


def upgrade():
    # Check whether the table exists before attempting to remove it.
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if inspector.has_table("teacher_attendance"):
        # Dropping the table also removes its indexes.
        op.drop_table("teacher_attendance")


def downgrade():
    # Restore the table only if it does not already exist.
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not inspector.has_table("teacher_attendance"):
        op.create_table(
            "teacher_attendance",
            sa.Column(
                "id",
                mysql.INTEGER(display_width=11),
                autoincrement=True,
                nullable=False
            ),
            sa.Column(
                "teacher_id",
                mysql.INTEGER(display_width=11),
                autoincrement=False,
                nullable=False
            ),
            sa.Column(
                "academic_year_id",
                mysql.INTEGER(display_width=11),
                autoincrement=False,
                nullable=False
            ),
            sa.Column(
                "term_id",
                mysql.INTEGER(display_width=11),
                autoincrement=False,
                nullable=False
            ),
            sa.Column(
                "attendance_date",
                sa.DATE(),
                nullable=False
            ),
            sa.Column(
                "status",
                mysql.VARCHAR(length=10),
                nullable=False
            ),
            sa.Column(
                "recorded_by",
                mysql.INTEGER(display_width=11),
                autoincrement=False,
                nullable=False
            ),
            sa.Column(
                "created_at",
                mysql.DATETIME(),
                nullable=False
            ),
            sa.CheckConstraint(
                "`status` in ('present','absent')",
                name="check_teacher_attendance_status"
            ),
            sa.ForeignKeyConstraint(
                ["academic_year_id"],
                ["academic_years.id"],
                name="teacher_attendance_ibfk_1"
            ),
            sa.ForeignKeyConstraint(
                ["recorded_by"],
                ["users.id"],
                name="teacher_attendance_ibfk_2"
            ),
            sa.ForeignKeyConstraint(
                ["teacher_id"],
                ["teachers.id"],
                name="teacher_attendance_ibfk_3"
            ),
            sa.ForeignKeyConstraint(
                ["term_id"],
                ["terms.id"],
                name="teacher_attendance_ibfk_4"
            ),
            sa.PrimaryKeyConstraint("id"),
            mysql_collate="utf8mb4_general_ci",
            mysql_default_charset="utf8mb4",
            mysql_engine="InnoDB"
        )

        op.create_index(
            "unique_teacher_attendance_per_day",
            "teacher_attendance",
            ["teacher_id", "attendance_date"],
            unique=True
        )
