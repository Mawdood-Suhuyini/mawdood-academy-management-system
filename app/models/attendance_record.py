from datetime import datetime

from app.extensions import db


class AttendanceRecord(db.Model):
    __tablename__ = "attendance_records"

    id = db.Column(db.Integer, primary_key=True)

    student_id = db.Column(
        db.Integer,
        db.ForeignKey("students.id", ondelete="RESTRICT"),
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

    class_section_id = db.Column(
        db.Integer,
        db.ForeignKey("class_sections.id"),
        nullable=False
    )

    attendance_date = db.Column(db.Date, nullable=False)

    status = db.Column(db.String(10), nullable=False)

    recorded_by = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False
    )

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    student = db.relationship("Student")
    academic_year = db.relationship("AcademicYear")
    term = db.relationship("Term")
    class_section = db.relationship("ClassSection")
    recorder = db.relationship("User")

    __table_args__ = (
        db.UniqueConstraint(
            "student_id",
            "attendance_date",
            name="unique_student_attendance_per_day"
        ),
        db.CheckConstraint(
            "status IN ('present', 'absent')",
            name="valid_attendance_status"
        ),
    )

    def __repr__(self):
        return f"<AttendanceRecord {self.student_id} - {self.attendance_date}>"