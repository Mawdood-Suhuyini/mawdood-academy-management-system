
from app.extensions import db


DEFAULT_SECTION_NAME = "DEFAULT"


class ClassSection(db.Model):
    __tablename__ = "class_sections"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(10), nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    class_id = db.Column(
        db.Integer,
        db.ForeignKey("classes.id"),
        nullable=False
    )

    school_class = db.relationship(
        "SchoolClass",
        back_populates="sections"
    )

    @property
    def display_name(self):
        if not self.school_class.has_sections:
            return self.school_class.name

        return f"{self.school_class.name} {self.name}"

    def __repr__(self):
        return f"<ClassSection {self.display_name}>"

    __table_args__ = (
        db.UniqueConstraint(
            "class_id",
            "name",
            name="unique_section_per_class"
        ),
    )
