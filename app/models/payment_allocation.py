from app.extensions import db


class PaymentAllocation(db.Model):
    __tablename__ = "payment_allocations"

    id = db.Column(db.Integer, primary_key=True)

    payment_id = db.Column(
        db.Integer,
        db.ForeignKey("fee_payments.id", ondelete="RESTRICT"),
        nullable=False
    )

    student_fee_id = db.Column(
        db.Integer,
        db.ForeignKey("student_fees.id", ondelete="RESTRICT"),
        nullable=False
    )

    amount = db.Column(db.Numeric(10, 2), nullable=False)

    payment = db.relationship(
        "FeePayment",
        back_populates="allocations"
    )

    student_fee = db.relationship(
        "StudentFee",
        back_populates="allocations"
    )

    __table_args__ = (
        db.CheckConstraint(
            "amount > 0",
            name="valid_payment_allocation"
        ),
    )