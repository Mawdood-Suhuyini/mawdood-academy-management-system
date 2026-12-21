from app.extensions import db


class ClassSubject(db.Model):
    __tablename__ = "class_subjects"

    id = db.Column(db.Integer, primary_key=True)

    class_id = db.Column(
        db.Integer,
        db.ForeignKey("classes.id"),
        nullable=False
    )

    subject_id = db.Column(
        db.Integer,
        db.ForeignKey("subjects.id"),
        nullable=False
    )

    school_class = db.relationship("SchoolClass")

    subject = db.relationship(
        "Subject",
        back_populates="class_subjects"
    )

    teacher_assignments = db.relationship(
        "TeacherSubjectAssignment",
        back_populates="class_subject"
    )

    __table_args__ = (
        db.UniqueConstraint(
            "class_id",
            "subject_id",
            name="unique_subject_per_class"
        ),
    )