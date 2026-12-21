from app.extensions import db


class StudentGuardian(db.Model):
    __tablename__ = "student_guardians"

    id = db.Column(db.Integer, primary_key=True)

    student_id = db.Column(
        db.Integer,
        db.ForeignKey("students.id", ondelete="RESTRICT"),
        nullable=False
    )

    guardian_id = db.Column(
        db.Integer,
        db.ForeignKey("guardians.id", ondelete="RESTRICT"),
        nullable=False
    )

    is_primary = db.Column(db.Boolean, default=False, nullable=False)
    is_emergency_contact = db.Column(db.Boolean, default=False, nullable=False)

    student = db.relationship(
        "Student",
        back_populates="guardians"
    )

    guardian = db.relationship(
        "Guardian",
        back_populates="student_links"
    )

    __table_args__ = (
        db.UniqueConstraint(
            "student_id",
            "guardian_id",
            name="unique_student_guardian"
        ),
    )