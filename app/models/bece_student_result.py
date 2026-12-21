from app.extensions import db


class BECEStudentResult(db.Model):
    __tablename__ = "bece_student_results"

    id = db.Column(db.Integer, primary_key=True)

    batch_student_id = db.Column(
        db.Integer,
        db.ForeignKey("bece_batch_students.id", ondelete="RESTRICT"),
        nullable=False
    )

    subject_id = db.Column(
        db.Integer,
        db.ForeignKey("subjects.id"),
        nullable=False
    )

    grade = db.Column(db.String(5), nullable=False)
    remarks = db.Column(db.String(100))

    batch_student = db.relationship(
        "BECEBatchStudent",
        back_populates="results"
    )

    subject = db.relationship("Subject")

    __table_args__ = (
        db.UniqueConstraint(
            "batch_student_id",
            "subject_id",
            name="unique_bece_subject_per_student"
        ),
    )