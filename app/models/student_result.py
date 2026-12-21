
from datetime import datetime

from app.extensions import db


class StudentResult(db.Model):
    __tablename__ = "student_results"

    id = db.Column(db.Integer, primary_key=True)

    student_id = db.Column(
        db.Integer,
        db.ForeignKey("students.id", ondelete="RESTRICT"),
        nullable=False
    )

    class_subject_id = db.Column(
        db.Integer,
        db.ForeignKey("class_subjects.id"),
        nullable=False
    )

    class_section_id = db.Column(
        db.Integer,
        db.ForeignKey("class_sections.id"),
        nullable=False
    )

    academic_year_id = db.Column(
        db.Integer,
        db.ForeignKey("academic_years.id"),
        nullable=False
    )

    term_id = db.Column(
        db.Integer,
        db.ForeignKey("terms.id"),
        nullable=False
    )

    result_type = db.Column(
        db.String(30),
        nullable=False,
        default="examination_only"
    )

    assessment_mark = db.Column(
        db.Numeric(6, 2),
        nullable=False,
        default=0
    )

    examination_mark = db.Column(
        db.Numeric(6, 2),
        nullable=False,
        default=0
    )

    total_mark = db.Column(
        db.Numeric(6, 2),
        nullable=False,
        default=0
    )

    grade = db.Column(db.String(5))
    remark = db.Column(db.String(100))

    recorded_by = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False
    )

    is_published = db.Column(
        db.Boolean,
        default=False,
        nullable=False
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )

    updated_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow
    )

    student = db.relationship("Student")
    class_subject = db.relationship("ClassSubject")
    class_section = db.relationship("ClassSection")
    academic_year = db.relationship("AcademicYear")
    term = db.relationship("Term")
    recorder = db.relationship("User")

    __table_args__ = (
        db.UniqueConstraint(
            "student_id",
            "class_subject_id",
            "class_section_id",
            "academic_year_id",
            "term_id",
            "result_type",
            name="unique_student_subject_result_type"
        ),
        db.CheckConstraint(
            "assessment_mark >= 0 "
            "AND examination_mark >= 0 "
            "AND total_mark >= 0 "
            "AND assessment_mark <= 100 "
            "AND examination_mark <= 100 "
            "AND total_mark <= 100",
            name="valid_result_marks"
        ),
        db.CheckConstraint(
            "result_type IN "
            "('examination_only', 'assessment_examination')",
            name="valid_result_type"
        ),
    )

    def __repr__(self):
        return (
            f"<StudentResult {self.student_id} "
            f"- {self.result_type}>"
        )
