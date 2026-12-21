
from datetime import datetime

from app.extensions import db


class StudentFee(db.Model):
    __tablename__ = "student_fees"

    id = db.Column(db.Integer, primary_key=True)

    student_id = db.Column(
        db.Integer,
        db.ForeignKey("students.id", ondelete="RESTRICT"),
        nullable=False
    )

    fee_structure_id = db.Column(
        db.Integer,
        db.ForeignKey("fee_structures.id"),
        nullable=False
    )

    amount_charged = db.Column(db.Numeric(10, 2), nullable=False)
    discount_amount = db.Column(
        db.Numeric(10, 2),
        default=0,
        nullable=False
    )

    payment_status = db.Column(
        db.String(10),
        default="not_paid",
        nullable=False
    )

    status_updated_by = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=True
    )

    status_updated_at = db.Column(
        db.DateTime,
        nullable=True
    )

    student = db.relationship("Student")

    fee_structure = db.relationship(
        "FeeStructure",
        back_populates="student_fees"
    )

    status_updater = db.relationship(
        "User",
        foreign_keys=[status_updated_by]
    )

    allocations = db.relationship(
        "PaymentAllocation",
        back_populates="student_fee"
    )

    __table_args__ = (
        db.UniqueConstraint(
            "student_id",
            "fee_structure_id",
            name="unique_student_fee_structure"
        ),
        db.CheckConstraint(
            "amount_charged >= 0 AND discount_amount >= 0 "
            "AND discount_amount <= amount_charged",
            name="valid_student_fee_discount"
        ),
        db.CheckConstraint(
            "payment_status IN ('paid', 'not_paid')",
            name="valid_student_fee_payment_status"
        ),
    )

    @property
    def net_amount(self):
        return self.amount_charged - self.discount_amount

    @property
    def amount_paid(self):
        return sum(
            (allocation.amount for allocation in self.allocations),
            start=0
        )

    @property
    def balance(self):
        return self.net_amount - self.amount_paid

    def __repr__(self):
        return f"<StudentFee {self.student_id}: {self.payment_status}>"
