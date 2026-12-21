from app.extensions import db


class GradeScale(db.Model):
    __tablename__ = "grade_scales"

    id = db.Column(db.Integer, primary_key=True)

    grade = db.Column(db.String(5), unique=True, nullable=False)
    minimum_score = db.Column(db.Numeric(5, 2), nullable=False)
    maximum_score = db.Column(db.Numeric(5, 2), nullable=False)
    remark = db.Column(db.String(100), nullable=False)
    grade_point = db.Column(db.Numeric(4, 2))

    is_active = db.Column(db.Boolean, default=True, nullable=False)

    __table_args__ = (
        db.CheckConstraint(
            "minimum_score >= 0 AND maximum_score <= 100",
            name="valid_grade_score_range"
        ),
        db.CheckConstraint(
            "minimum_score <= maximum_score",
            name="valid_grade_range_order"
        ),
    )

    def __repr__(self):
        return f"<GradeScale {self.grade}>"