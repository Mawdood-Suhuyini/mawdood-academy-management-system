from datetime import datetime

from app.extensions import db


class AcademicEvent(db.Model):
    __tablename__ = "academic_events"

    id = db.Column(db.Integer, primary_key=True)

    title = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text)

    event_type = db.Column(db.String(30), nullable=False)

    start_datetime = db.Column(db.DateTime, nullable=False)
    end_datetime = db.Column(db.DateTime, nullable=False)

    is_all_day = db.Column(db.Boolean, default=False, nullable=False)

    location = db.Column(db.String(150))
    audience = db.Column(db.String(30), default="everyone", nullable=False)

    academic_year_id = db.Column(
        db.Integer,
        db.ForeignKey("academic_years.id")
    )

    term_id = db.Column(
        db.Integer,
        db.ForeignKey("terms.id")
    )

    created_by = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False
    )

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    academic_year = db.relationship("AcademicYear")
    term = db.relationship("Term")
    creator = db.relationship("User")

    __table_args__ = (
        db.CheckConstraint(
            "end_datetime >= start_datetime",
            name="valid_event_dates"
        ),
    )

    def __repr__(self):
        return f"<AcademicEvent {self.title}>"