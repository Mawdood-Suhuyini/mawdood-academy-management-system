from app.extensions import db


class FeeStructure(db.Model):
    __tablename__ = "fee_structures"

    id = db.Column(db.Integer, primary_key=True)

    class_id = db.Column(
        db.Integer,
        db.ForeignKey("classes.id"),
        nullable=False
    )

    category_id = db.Column(
        db.Integer,
        db.ForeignKey("fee_categories.id"),
        nullable=False
    )

    academic_year_id = db.Column(
        db.Integer,
        db.ForeignKey("academic_years.id"),
        nullable=False
    )

    term_id = db.Column(
        db.Integer,
        db.ForeignKey("terms.id"),
        nullable=False
    )

    amount = db.Column(db.Numeric(10, 2), nullable=False)

    is_active = db.Column(db.Boolean, default=True, nullable=False)

    school_class = db.relationship("SchoolClass")
    category = db.relationship(
        "FeeCategory",
        back_populates="fee_structures"
    )
    academic_year = db.relationship("AcademicYear")
    term = db.relationship("Term")

    student_fees = db.relationship(
        "StudentFee",
        back_populates="fee_structure"
    )

    __table_args__ = (
        db.UniqueConstraint(
            "class_id",
            "category_id",
            "academic_year_id",
            "term_id",
            name="unique_class_fee_per_term"
        ),
        db.CheckConstraint(
            "amount >= 0",
            name="valid_fee_amount"
        ),
    )