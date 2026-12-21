from app.extensions import db


class AttendanceSetting(db.Model):
    __tablename__ = "attendance_settings"

    id = db.Column(db.Integer, primary_key=True)

    working_days = db.Column(
        db.JSON,
        nullable=False,
        default=lambda: [0, 1, 2, 3, 4]
    )

    updated_at = db.Column(
        db.DateTime,
        default=db.func.current_timestamp(),
        onupdate=db.func.current_timestamp()
    )