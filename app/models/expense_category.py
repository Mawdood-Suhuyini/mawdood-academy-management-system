from app.extensions import db


class ExpenseCategory(db.Model):
    __tablename__ = "expense_categories"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.String(255))
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    expenses = db.relationship(
        "Expense",
        back_populates="category"
    )

    def __repr__(self):
        return f"<ExpenseCategory {self.name}>"