from datetime import datetime

from app.extensions import db


class BECEBatch(db.Model):
    __tablename__ = "bece_batches"

    id = db.Column(db.Integer, primary_key=True)

    batch_year = db.Column(db.Integer, unique=True, nullable=False)

    academic_year_id = db.Column(
        db.Integer,
        db.ForeignKey("academic_years.id"),
        nullable=False
    )

    description = db.Column(db.String(255))
    is_archived = db.Column(db.Boolean, default=False, nullable=False)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    academic_year = db.relationship("AcademicYear")

    students = db.relationship(
        "BECEBatchStudent",
        back_populates="batch"
    )

    def __repr__(self):
        return f"<BECEBatch {self.batch_year}>"