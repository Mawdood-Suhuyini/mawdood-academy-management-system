from datetime import datetime

from app.extensions import db


class StudentEnrollment(db.Model):
    __tablename__ = "student_enrollments"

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

    class_section_id = db.Column(
        db.Integer,
        db.ForeignKey("class_sections.id", ondelete="RESTRICT"),
        nullable=False
    )

    enrollment_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date)

    status = db.Column(
        db.String(20),
        default="active",
        nullable=False
    )

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    student = db.relationship(
        "Student",
        back_populates="enrollments"
    )

    academic_year = db.relationship("AcademicYear")
    class_section = db.relationship("ClassSection")

    def __repr__(self):
        return f"<StudentEnrollment {self.student_id}>"