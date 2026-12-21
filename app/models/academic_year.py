from datetime import date

from app.extensions import db


class AcademicYear(db.Model):
    __tablename__ = "academic_years"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(20), unique=True, nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    is_active = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=db.func.current_timestamp())

    terms = db.relationship(
        "Term",
        back_populates="academic_year",
        cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<AcademicYear {self.name}>"