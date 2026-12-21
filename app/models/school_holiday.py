
from datetime import datetime

from app.extensions import db


class SchoolHoliday(db.Model):
    __tablename__ = "school_holidays"

    id = db.Column(db.Integer, primary_key=True)

    name = db.Column(
        db.String(150),
        nullable=False
    )

    description = db.Column(db.Text)

    start_date = db.Column(
        db.Date,
        nullable=False
    )

    end_date = db.Column(
        db.Date,
        nullable=False
    )

    academic_year_id = db.Column(
        db.Integer,
        db.ForeignKey("academic_years.id", ondelete="RESTRICT"),
        nullable=False
    )

    created_by = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        nullable=False
    )

    academic_year = db.relationship("AcademicYear")

    creator = db.relationship("User")

    __table_args__ = (
        db.CheckConstraint(
            "end_date >= start_date",
            name="valid_school_holiday_dates"
        ),
    )

    def __repr__(self):
        return f"<SchoolHoliday {self.name}>"
