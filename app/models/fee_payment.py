from datetime import datetime

from app.extensions import db


class FeePayment(db.Model):
    __tablename__ = "fee_payments"

    id = db.Column(db.Integer, primary_key=True)

    receipt_number = db.Column(
        db.String(40),
        unique=True,
        nullable=False
    )

    student_id = db.Column(
        db.Integer,
        db.ForeignKey("students.id", ondelete="RESTRICT"),
        nullable=False
    )

    amount = db.Column(db.Numeric(10, 2), nullable=False)
    payment_method = db.Column(db.String(30), nullable=False)
    payment_date = db.Column(db.Date, nullable=False)

    transaction_reference = db.Column(db.String(100))
    notes = db.Column(db.Text)

    recorded_by = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False
    )

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    student = db.relationship("Student")
    recorder = db.relationship("User")

    allocations = db.relationship(
        "PaymentAllocation",
        back_populates="payment"
    )

    __table_args__ = (
        db.CheckConstraint(
            "amount > 0",
            name="valid_payment_amount"
        ),
    )