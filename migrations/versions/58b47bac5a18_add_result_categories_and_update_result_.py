
"""Add result categories and update result constraints.

Revision ID: 58b47bac5a18
Revises: 6b18673b01ac
"""

from alembic import op
import sqlalchemy as sa


revision = '58b47bac5a18'
down_revision = '6b18673b01ac'
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    inspector = sa.inspect(connection)

    columns = {
        column["name"]
        for column in inspector.get_columns("student_results")
    }

    indexes = {
        index["name"]
        for index in inspector.get_indexes("student_results")
    }

    # Add result_type if it does not already exist.
    if "result_type" not in columns:
        op.add_column(
            "student_results",
            sa.Column(
                "result_type",
                sa.String(30),
                nullable=False,
                server_default="examination_only"
            )
        )

    # Preserve foreign-key support for student_id.
    if "ix_student_results_student_id" not in indexes:
        op.create_index(
            "ix_student_results_student_id",
            "student_results",
            ["student_id"],
            unique=False
        )

    # Refresh index information.
    inspector = sa.inspect(connection)
    indexes = {
        index["name"]
        for index in inspector.get_indexes("student_results")
    }

    # Remove the old unique index.
    if "unique_student_subject_result" in indexes:
        op.drop_index(
            "unique_student_subject_result",
            table_name="student_results"
        )

    # Refresh index information.
    inspector = sa.inspect(connection)
    indexes = {
        index["name"]
        for index in inspector.get_indexes("student_results")
    }

    # Create the new unique index.
    if "unique_student_subject_result_type" not in indexes:
        op.create_index(
            "unique_student_subject_result_type",
            "student_results",
            [
                "student_id",
                "class_subject_id",
                "class_section_id",
                "academic_year_id",
                "term_id",
                "result_type"
            ],
            unique=True
        )


def downgrade():
    connection = op.get_bind()
    inspector = sa.inspect(connection)

    indexes = {
        index["name"]
        for index in inspector.get_indexes("student_results")
    }

    if "unique_student_subject_result_type" in indexes:
        op.drop_index(
            "unique_student_subject_result_type",
            table_name="student_results"
        )

    inspector = sa.inspect(connection)
    indexes = {
        index["name"]
        for index in inspector.get_indexes("student_results")
    }

    if "unique_student_subject_result" not in indexes:
        op.create_index(
            "unique_student_subject_result",
            "student_results",
            [
                "student_id",
                "class_subject_id",
                "class_section_id",
                "academic_year_id",
                "term_id"
            ],
            unique=True
        )

    # Keep the student_id index because a foreign key may depend on it.
