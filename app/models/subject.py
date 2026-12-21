
from app.extensions import db


class Subject(db.Model):
    __tablename__ = "subjects"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    code = db.Column(db.String(20), unique=True, nullable=False)
    description = db.Column(db.String(255))

    is_active = db.Column(db.Boolean, default=True, nullable=False)

    is_bece_core = db.Column(
        db.Boolean,
        default=False,
        nullable=False
    )

    class_subjects = db.relationship(
        "ClassSubject",
        back_populates="subject"
    )

    def __repr__(self):
        return f"<Subject {self.name}>"
