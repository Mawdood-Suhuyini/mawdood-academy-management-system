from app.extensions import db


class Guardian(db.Model):
    __tablename__ = "guardians"

    id = db.Column(db.Integer, primary_key=True)

    full_name = db.Column(db.String(150), nullable=False)
    relationship = db.Column(db.String(50), nullable=False)

    phone = db.Column(db.String(25), nullable=False)
    alternative_phone = db.Column(db.String(25))
    email = db.Column(db.String(120))
    address = db.Column(db.Text)

    student_links = db.relationship(
        "StudentGuardian",
        back_populates="guardian"
    )

    def __repr__(self):
        return f"<Guardian {self.full_name}>"