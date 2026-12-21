from datetime import datetime

from app.extensions import db


class Student(db.Model):
    __tablename__ = "students"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.String(30), unique=True, nullable=False, index=True)

    first_name = db.Column(db.String(80), nullable=False)
    middle_name = db.Column(db.String(80))
    last_name = db.Column(db.String(80), nullable=False)

    date_of_birth = db.Column(db.Date)
    gender = db.Column(db.String(10), nullable=False)

    address = db.Column(db.Text)
    photo = db.Column(db.String(255))

    medical_information = db.Column(db.Text)
    admission_date = db.Column(db.Date, nullable=False)

    status = db.Column(db.String(20), default="active", nullable=False)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    guardians = db.relationship(
        "StudentGuardian",
        back_populates="student"
    )

    enrollments = db.relationship(
        "StudentEnrollment",
        back_populates="student"
    )

    def __repr__(self):
        return f"<Student {self.student_id}>"