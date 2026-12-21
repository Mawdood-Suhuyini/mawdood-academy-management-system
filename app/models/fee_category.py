from app.extensions import db


class FeeCategory(db.Model):
    __tablename__ = "fee_categories"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.String(255))
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    fee_structures = db.relationship(
        "FeeStructure",
        back_populates="category"
    )

    def __repr__(self):
        return f"<FeeCategory {self.name}>"