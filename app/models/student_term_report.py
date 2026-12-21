from datetime import datetime

from app.extensions import db


class StudentTermReport(db.Model):
    __tablename__ = "student_term_reports"

    id = db.Column(db.Integer, primary_key=True)

    student_id = db.Column(
        db.Integer,
        db.ForeignKey("students.id", ondelete="RESTRICT"),
        nullable=False
    )

    academic_year_id = db.Column(
        db.Integer,
        db.ForeignKey("academic_years.id", ondelete="RESTRICT"),
        nullable=False
    )

    term_id = db.Column(
        db.Integer,
        db.ForeignKey("terms.id", ondelete="RESTRICT"),
        nullable=False
    )

    class_section_id = db.Column(
        db.Integer,
        db.ForeignKey("class_sections.id", ondelete="RESTRICT"),
        nullable=False
    )

    class_teacher_remarks = db.Column(db.Text)
    headteacher_remarks = db.Column(db.Text)

    next_term_opening_date = db.Column(db.Date)

    promotion_status = db.Column(db.String(20))

    is_published = db.Column(
        db.Boolean,
        default=False,
        nullable=False
    )

    published_at = db.Column(db.DateTime)

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        nullable=False
    )

    updated_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False
    )

    student = db.relationship("Student")
    academic_year = db.relationship("AcademicYear")
    term = db.relationship("Term")
    class_section = db.relationship("ClassSection")

    __table_args__ = (
        db.UniqueConstraint(
            "student_id",
            "academic_year_id",
            "term_id",
            name="unique_student_term_report"
        ),
    )

    def __repr__(self):
        return (
            f"<StudentTermReport "
            f"{self.student_id} - {self.academic_year_id} - {self.term_id}>"
        )