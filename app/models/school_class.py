
from app.extensions import db


class SchoolClass(db.Model):
    __tablename__ = "classes"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), unique=True, nullable=False)
    description = db.Column(db.String(255))
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    has_sections = db.Column(
        db.Boolean,
        default=True,
        server_default=db.true(),
        nullable=False
    )

    sections = db.relationship(
        "ClassSection",
        back_populates="school_class"
    )

    def __repr__(self):
        return f"<SchoolClass {self.name}>"
