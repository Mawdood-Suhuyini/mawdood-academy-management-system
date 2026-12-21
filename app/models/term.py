from app.extensions import db


class Term(db.Model):
    __tablename__ = "terms"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(20), nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    is_active = db.Column(db.Boolean, default=False, nullable=False)

    academic_year_id = db.Column(
        db.Integer,
        db.ForeignKey("academic_years.id"),
        nullable=False
    )

    academic_year = db.relationship(
        "AcademicYear",
        back_populates="terms"
    )

    __table_args__ = (
        db.UniqueConstraint(
            "academic_year_id",
            "name",
            name="unique_term_per_academic_year"
        ),
    )

    def __repr__(self):
        return f"<Term {self.name}>"