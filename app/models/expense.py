from datetime import datetime

from app.extensions import db


class Expense(db.Model):
    __tablename__ = "expenses"

    id = db.Column(db.Integer, primary_key=True)

    category_id = db.Column(
        db.Integer,
        db.ForeignKey("expense_categories.id"),
        nullable=False
    )

    description = db.Column(db.Text, nullable=False)
    amount = db.Column(db.Numeric(10, 2), nullable=False)

    payment_method = db.Column(db.String(30), nullable=False)
    transaction_reference = db.Column(db.String(100))

    expense_date = db.Column(db.Date, nullable=False)

    recorded_by = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False
    )

    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    category = db.relationship(
        "ExpenseCategory",
        back_populates="expenses"
    )

    recorder = db.relationship("User")

    __table_args__ = (
        db.CheckConstraint(
            "amount > 0",
            name="valid_expense_amount"
        ),
    )

    def __repr__(self):
        return f"<Expense {self.id}>"