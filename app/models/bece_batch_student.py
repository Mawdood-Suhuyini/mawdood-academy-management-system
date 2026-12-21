from app.extensions import db


class BECEBatchStudent(db.Model):
    __tablename__ = "bece_batch_students"

    id = db.Column(db.Integer, primary_key=True)

    batch_id = db.Column(
        db.Integer,
        db.ForeignKey("bece_batches.id", ondelete="RESTRICT"),
        nullable=False
    )

    student_id = db.Column(
        db.Integer,
        db.ForeignKey("students.id", ondelete="RESTRICT"),
        nullable=False
    )

    aggregate = db.Column(db.Numeric(6, 2))
    remarks = db.Column(db.Text)

    batch = db.relationship(
        "BECEBatch",
        back_populates="students"
    )

    student = db.relationship("Student")

    results = db.relationship(
        "BECEStudentResult",
        back_populates="batch_student"
    )

    __table_args__ = (
        db.UniqueConstraint(
            "batch_id",
            "student_id",
            name="unique_student_per_bece_batch"
        ),
    )