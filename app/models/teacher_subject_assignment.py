from app.extensions import db


class TeacherSubjectAssignment(db.Model):
    __tablename__ = "teacher_subject_assignments"

    id = db.Column(db.Integer, primary_key=True)

    teacher_id = db.Column(
        db.Integer,
        db.ForeignKey("teachers.id"),
        nullable=False
    )

    class_subject_id = db.Column(
        db.Integer,
        db.ForeignKey("class_subjects.id"),
        nullable=False
    )

    class_section_id = db.Column(
        db.Integer,
        db.ForeignKey("class_sections.id"),
        nullable=False
    )

    academic_year_id = db.Column(
        db.Integer,
        db.ForeignKey("academic_years.id"),
        nullable=False
    )

    teacher = db.relationship(
        "Teacher",
        back_populates="subject_assignments"
    )

    class_subject = db.relationship(
        "ClassSubject",
        back_populates="teacher_assignments"
    )

    class_section = db.relationship("ClassSection")
    academic_year = db.relationship("AcademicYear")

    __table_args__ = (
        db.UniqueConstraint(
            "class_subject_id",
            "class_section_id",
            "academic_year_id",
            name="unique_subject_assignment_per_section"
        ),
    )