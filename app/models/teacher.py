from datetime import datetime

from app.extensions import db


class Teacher(db.Model):
    __tablename__ = "teachers"

    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.String(30), unique=True, nullable=False)

    full_name = db.Column(db.String(150), nullable=False)
    gender = db.Column(db.String(10), nullable=False)

    phone = db.Column(db.String(25), nullable=False)
    email = db.Column(db.String(120), unique=True)
    address = db.Column(db.Text)

    employment_date = db.Column(db.Date, nullable=False)
    photo = db.Column(db.String(255))

    status = db.Column(db.String(20), default="active", nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        unique=True
    )

    user = db.relationship("User")

    class_assignments = db.relationship(
        "TeacherClassAssignment",
        back_populates="teacher"
    )

    subject_assignments = db.relationship(
        "TeacherSubjectAssignment",
        back_populates="teacher"
    )

    def __repr__(self):
        return f"<Teacher {self.employee_id}>"