
from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    abort
)
from flask_login import current_user
from flask_wtf import FlaskForm
from sqlalchemy import func

from app.extensions import db
from app.models.subject import Subject
from app.models.school_class import SchoolClass
from app.models.class_section import ClassSection
from app.models.class_subject import ClassSubject
from app.models.teacher import Teacher
from app.models.teacher_class_assignment import TeacherClassAssignment
from app.models.teacher_subject_assignment import TeacherSubjectAssignment
from app.models.academic_year import AcademicYear
from app.utils.decorators import roles_required


subjects_bp = Blueprint(
    "subjects",
    __name__,
    url_prefix="/admin/subjects"
)


class CSRFForm(FlaskForm):
    pass


def get_form_id(field_name):
    """Safely read an integer ID from a submitted form."""
    try:
        return int(request.form.get(field_name, ""))
    except (TypeError, ValueError):
        return None


# SUBJECT MANAGEMENT

@subjects_bp.route("/")
@roles_required("Administrator")
def index():
    all_subjects = Subject.query.order_by(
        Subject.name.asc()
    ).all()

    return render_template(
        "subjects/index.html",
        subjects=all_subjects,
        form=CSRFForm()
    )


@subjects_bp.route("/create", methods=["GET", "POST"])
@roles_required("Administrator")
def create():
    form = CSRFForm()

    if form.validate_on_submit():
        name = request.form.get("name", "").strip()
        code = request.form.get("code", "").strip().upper()
        description = request.form.get("description", "").strip()

        if not name or not code:
            flash("Subject name and subject code are required.", "danger")
            return render_template("subjects/create.html", form=form)

        existing_name = Subject.query.filter(
            func.lower(Subject.name) == name.lower()
        ).first()

        existing_code = Subject.query.filter(
            func.lower(Subject.code) == code.lower()
        ).first()

        if existing_name:
            flash("A subject with this name already exists.", "danger")
            return render_template("subjects/create.html", form=form)

        if existing_code:
            flash("This subject code is already in use.", "danger")
            return render_template("subjects/create.html", form=form)

        subject = Subject(
            name=name,
            code=code,
            description=description or None
        )

        db.session.add(subject)
        db.session.commit()

        flash("Subject created successfully.", "success")
        return redirect(url_for("subjects.index"))

    return render_template(
        "subjects/create.html",
        form=form
    )


@subjects_bp.route("/<int:subject_id>/edit", methods=["GET", "POST"])
@roles_required("Administrator")
def edit(subject_id):
    subject = db.get_or_404(Subject, subject_id)
    form = CSRFForm()

    if form.validate_on_submit():
        name = request.form.get("name", "").strip()
        code = request.form.get("code", "").strip().upper()
        description = request.form.get("description", "").strip()

        if not name or not code:
            flash("Subject name and subject code are required.", "danger")
            return render_template(
                "subjects/edit.html",
                subject=subject,
                form=form
            )

        existing_name = Subject.query.filter(
            func.lower(Subject.name) == name.lower(),
            Subject.id != subject.id
        ).first()

        existing_code = Subject.query.filter(
            func.lower(Subject.code) == code.lower(),
            Subject.id != subject.id
        ).first()

        if existing_name:
            flash("Another subject already uses this name.", "danger")
            return render_template(
                "subjects/edit.html",
                subject=subject,
                form=form
            )

        if existing_code:
            flash("Another subject already uses this code.", "danger")
            return render_template(
                "subjects/edit.html",
                subject=subject,
                form=form
            )

        subject.name = name
        subject.code = code
        subject.description = description or None

        db.session.commit()

        flash("Subject updated successfully.", "success")
        return redirect(url_for("subjects.index"))

    return render_template(
        "subjects/edit.html",
        subject=subject,
        form=form
    )


@subjects_bp.route("/<int:subject_id>/toggle", methods=["POST"])
@roles_required("Administrator")
def toggle_status(subject_id):
    subject = db.get_or_404(Subject, subject_id)
    form = CSRFForm()

    if form.validate_on_submit():
        subject.is_active = not subject.is_active
        db.session.commit()

        status = "activated" if subject.is_active else "deactivated"

        flash(
            f"{subject.name} has been {status}.",
            "success"
        )
    else:
        flash("Invalid request. Please try again.", "danger")

    return redirect(url_for("subjects.index"))


# SUBJECT ASSIGNMENT LANDING PAGE

@subjects_bp.route("/class-assignments")
@roles_required("Administrator")
def class_assignment_index():
    school_classes = SchoolClass.query.order_by(
        SchoolClass.name.asc()
    ).all()

    subject_counts = dict(
        db.session.query(
            ClassSubject.class_id,
            func.count(ClassSubject.id)
        ).group_by(
            ClassSubject.class_id
        ).all()
    )

    return render_template(
        "subjects/class_assignment_index.html",
        school_classes=school_classes,
        subject_counts=subject_counts
    )


# ASSIGN SUBJECTS TO CLASSES

@subjects_bp.route("/classes/<int:class_id>")
@roles_required("Administrator")
def class_subjects(class_id):
    school_class = db.get_or_404(SchoolClass, class_id)

    assigned_subjects = ClassSubject.query.filter_by(
        class_id=school_class.id
    ).all()

    assigned_subject_ids = {
        item.subject_id for item in assigned_subjects
    }

    available_subjects = Subject.query.filter(
        Subject.is_active.is_(True),
        ~Subject.id.in_(assigned_subject_ids)
    ).order_by(
        Subject.name.asc()
    ).all() if assigned_subject_ids else (
        Subject.query.filter_by(is_active=True)
        .order_by(Subject.name.asc())
        .all()
    )

    return render_template(
        "subjects/class_subjects.html",
        school_class=school_class,
        assigned_subjects=assigned_subjects,
        available_subjects=available_subjects,
        form=CSRFForm()
    )


@subjects_bp.route(
    "/classes/<int:class_id>/add",
    methods=["POST"]
)
@roles_required("Administrator")
def add_class_subject(class_id):
    school_class = db.get_or_404(SchoolClass, class_id)
    form = CSRFForm()

    if not form.validate_on_submit():
        flash("Invalid request. Please try again.", "danger")
        return redirect(
            url_for("subjects.class_subjects", class_id=class_id)
        )

    subject_id = get_form_id("subject_id")
    subject = db.session.get(Subject, subject_id) if subject_id else None

    if not school_class.is_active:
        flash("Activate this class before assigning subjects.", "warning")

    elif not subject or not subject.is_active:
        flash("Please select an active subject.", "danger")

    else:
        existing = ClassSubject.query.filter_by(
            class_id=school_class.id,
            subject_id=subject.id
        ).first()

        if existing:
            flash("This subject is already assigned to the class.", "warning")
        else:
            assignment = ClassSubject(
                class_id=school_class.id,
                subject_id=subject.id
            )

            db.session.add(assignment)
            db.session.commit()

            flash(
                f"{subject.name} has been assigned to {school_class.name}.",
                "success"
            )

    return redirect(
        url_for("subjects.class_subjects", class_id=class_id)
    )


@subjects_bp.route(
    "/class-subjects/<int:class_subject_id>/remove",
    methods=["POST"]
)
@roles_required("Administrator")
def remove_class_subject(class_subject_id):
    class_subject = db.get_or_404(ClassSubject, class_subject_id)
    form = CSRFForm()
    class_id = class_subject.class_id

    if not form.validate_on_submit():
        flash("Invalid request. Please try again.", "danger")
        return redirect(
            url_for("subjects.class_subjects", class_id=class_id)
        )

    if class_subject.teacher_assignments:
        flash(
            "This subject has teacher assignment records. "
            "It cannot be removed.",
            "warning"
        )
    else:
        db.session.delete(class_subject)
        db.session.commit()
        flash("Subject removed from this class.", "success")

    return redirect(
        url_for("subjects.class_subjects", class_id=class_id)
    )


# TEACHER ASSIGNMENT OVERVIEW

@subjects_bp.route("/assignments")
@roles_required("Administrator")
def assignments():
    academic_years = AcademicYear.query.order_by(
        AcademicYear.start_date.desc()
    ).all()

    active_year = AcademicYear.query.filter_by(
        is_active=True
    ).first()

    selected_year_id = request.args.get("academic_year_id", type=int)

    selected_year = (
        db.session.get(AcademicYear, selected_year_id)
        if selected_year_id
        else active_year
    )

    class_assignments = []
    subject_assignments = []

    if selected_year:
        class_assignments = TeacherClassAssignment.query.filter_by(
            academic_year_id=selected_year.id
        ).all()

        subject_assignments = TeacherSubjectAssignment.query.filter_by(
            academic_year_id=selected_year.id
        ).all()

    return render_template(
        "subjects/assignments.html",
        academic_years=academic_years,
        selected_year=selected_year,
        class_assignments=class_assignments,
        subject_assignments=subject_assignments
    )


# ASSIGN CLASS TEACHERS

@subjects_bp.route(
    "/assignments/class-teacher",
    methods=["GET", "POST"]
)
@roles_required("Administrator")
def assign_class_teacher():
    form = CSRFForm()

    if form.validate_on_submit():
        teacher_id = get_form_id("teacher_id")
        section_id = get_form_id("class_section_id")
        academic_year_id = get_form_id("academic_year_id")

        teacher = db.session.get(Teacher, teacher_id) if teacher_id else None
        section = (
            db.session.get(ClassSection, section_id)
            if section_id else None
        )
        academic_year = (
            db.session.get(AcademicYear, academic_year_id)
            if academic_year_id else None
        )

        if not teacher or teacher.status != "active":
            flash("Please select an active teacher.", "danger")

        elif not section or not section.is_active:
            flash("Please select an active class section.", "danger")

        elif not academic_year:
            flash("Please select a valid academic year.", "danger")

        else:
            assignment = TeacherClassAssignment.query.filter_by(
                class_section_id=section.id,
                academic_year_id=academic_year.id
            ).first()

            if assignment:
                assignment.teacher_id = teacher.id
                message = "Class teacher assignment updated successfully."
            else:
                assignment = TeacherClassAssignment(
                    teacher_id=teacher.id,
                    class_section_id=section.id,
                    academic_year_id=academic_year.id
                )
                db.session.add(assignment)
                message = "Class teacher assigned successfully."

            db.session.commit()
            flash(message, "success")

            return redirect(
                url_for(
                    "subjects.assignments",
                    academic_year_id=academic_year.id
                )
            )

    return render_template(
        "subjects/assign_class_teacher.html",
        teachers=Teacher.query.filter_by(
            status="active"
        ).order_by(Teacher.full_name.asc()).all(),
        sections=ClassSection.query.join(
            SchoolClass,
            ClassSection.class_id == SchoolClass.id
        ).filter(
            ClassSection.is_active.is_(True),
            SchoolClass.is_active.is_(True)
        ).order_by(
            SchoolClass.name.asc(),
            ClassSection.name.asc()
        ).all(),
        academic_years=AcademicYear.query.order_by(
            AcademicYear.start_date.desc()
        ).all(),
        active_year=AcademicYear.query.filter_by(
            is_active=True
        ).first(),
        form=form
    )


# ASSIGN SUBJECT TEACHERS

@subjects_bp.route(
    "/assignments/subject-teacher",
    methods=["GET", "POST"]
)
@roles_required("Administrator")
def assign_subject_teacher():
    form = CSRFForm()

    if form.validate_on_submit():
        teacher_id = get_form_id("teacher_id")
        class_subject_id = get_form_id("class_subject_id")
        section_id = get_form_id("class_section_id")
        academic_year_id = get_form_id("academic_year_id")

        teacher = db.session.get(Teacher, teacher_id) if teacher_id else None
        class_subject = (
            db.session.get(ClassSubject, class_subject_id)
            if class_subject_id else None
        )
        section = (
            db.session.get(ClassSection, section_id)
            if section_id else None
        )
        academic_year = (
            db.session.get(AcademicYear, academic_year_id)
            if academic_year_id else None
        )

        if not teacher or teacher.status != "active":
            flash("Please select an active teacher.", "danger")

        elif not class_subject or not class_subject.subject.is_active:
            flash("Please select a valid active class subject.", "danger")

        elif not section or not section.is_active:
            flash("Please select an active class section.", "danger")

        elif not academic_year:
            flash("Please select a valid academic year.", "danger")

        elif class_subject.class_id != section.class_id:
            flash(
                "The selected subject does not belong to the selected class.",
                "danger"
            )

        else:
            assignment = TeacherSubjectAssignment.query.filter_by(
                class_subject_id=class_subject.id,
                class_section_id=section.id,
                academic_year_id=academic_year.id
            ).first()

            if assignment:
                assignment.teacher_id = teacher.id
                message = "Subject teacher assignment updated successfully."
            else:
                assignment = TeacherSubjectAssignment(
                    teacher_id=teacher.id,
                    class_subject_id=class_subject.id,
                    class_section_id=section.id,
                    academic_year_id=academic_year.id
                )
                db.session.add(assignment)
                message = "Subject teacher assigned successfully."

            db.session.commit()
            flash(message, "success")

            return redirect(
                url_for(
                    "subjects.assignments",
                    academic_year_id=academic_year.id
                )
            )

    return render_template(
        "subjects/assign_subject_teacher.html",
        teachers=Teacher.query.filter_by(
            status="active"
        ).order_by(Teacher.full_name.asc()).all(),
        class_subjects=ClassSubject.query.join(
            SchoolClass,
            ClassSubject.class_id == SchoolClass.id
        ).join(
            Subject,
            ClassSubject.subject_id == Subject.id
        ).filter(
            SchoolClass.is_active.is_(True),
            Subject.is_active.is_(True)
        ).all(),
        sections=ClassSection.query.join(
            SchoolClass,
            ClassSection.class_id == SchoolClass.id
        ).filter(
            ClassSection.is_active.is_(True),
            SchoolClass.is_active.is_(True)
        ).order_by(
            SchoolClass.name.asc(),
            ClassSection.name.asc()
        ).all(),
        academic_years=AcademicYear.query.order_by(
            AcademicYear.start_date.desc()
        ).all(),
        active_year=AcademicYear.query.filter_by(
            is_active=True
        ).first(),
        form=form
    )


# TEACHER SUBJECT ASSIGNMENTS


@subjects_bp.route("/teacher", methods=["GET", "POST"])
@roles_required("Teacher")
def teacher_assignments():

    teacher = Teacher.query.filter_by(
        user_id=current_user.id,
        status="active"
    ).first()

    if not teacher:
        abort(403)

    active_year = AcademicYear.query.filter_by(
        is_active=True
    ).first()

    form = CSRFForm()

    if not active_year:
        flash("There is no active academic year.", "warning")

        return render_template(
            "subjects/teacher_subject_assignment.html",
            teacher=teacher,
            active_year=None,
            sections=[],
            selected_section=None,
            all_active_subjects=[],
            assigned_subject_ids=set(),
            subject_assignments=[],
            form=form
        )

    teacher_sections = TeacherClassAssignment.query.filter_by(
        teacher_id=teacher.id,
        academic_year_id=active_year.id
    ).join(
        ClassSection,
        TeacherClassAssignment.class_section_id == ClassSection.id
    ).join(
        SchoolClass,
        ClassSection.class_id == SchoolClass.id
    ).filter(
        ClassSection.is_active.is_(True),
        SchoolClass.is_active.is_(True)
    ).all()

    sections = [
        assignment.class_section
        for assignment in teacher_sections
    ]

    selected_section_id = (
        request.form.get("class_section_id", type=int)
        if request.method == "POST"
        else request.args.get("class_section_id", type=int)
    )

    selected_section = next(
        (
            section for section in sections
            if section.id == selected_section_id
        ),
        None
    )

    # PROCESS SUBJECT ASSIGNMENT
    if request.method == "POST":

        if not form.validate_on_submit():
            flash("Invalid request. Please try again.", "danger")

        elif not selected_section:
            flash(
                "You can only assign subjects to your own assigned classes.",
                "danger"
            )

        else:
            subject_id = request.form.get("subject_id", type=int)

            subject = (
                db.session.get(Subject, subject_id)
                if subject_id else None
            )

            if not subject or not subject.is_active:
                flash("Please select an active subject.", "danger")

            else:
                class_subject = ClassSubject.query.filter_by(
                    class_id=selected_section.class_id,
                    subject_id=subject.id
                ).first()

                existing_assignment = None

                if class_subject:
                    existing_assignment = TeacherSubjectAssignment.query.filter_by(
                        class_subject_id=class_subject.id,
                        class_section_id=selected_section.id,
                        academic_year_id=active_year.id
                    ).first()

                if existing_assignment:
                    if existing_assignment.teacher_id == teacher.id:
                        flash(
                            "You have already assigned this subject to your class.",
                            "warning"
                        )
                    else:
                        flash(
                            "This subject has already been assigned to another "
                            "teacher for this class section.",
                            "warning"
                        )

                else:
                    if not class_subject:
                        class_subject = ClassSubject(
                            class_id=selected_section.class_id,
                            subject_id=subject.id
                        )

                        db.session.add(class_subject)
                        db.session.flush()

                    assignment = TeacherSubjectAssignment(
                        teacher_id=teacher.id,
                        class_subject_id=class_subject.id,
                        class_section_id=selected_section.id,
                        academic_year_id=active_year.id
                    )

                    db.session.add(assignment)
                    db.session.commit()

                    flash(
                        f"{subject.name} assigned successfully.",
                        "success"
                    )

            return redirect(
                url_for(
                    "subjects.teacher_assignments",
                    class_section_id=selected_section.id
                )
            )

    # LOAD ALL ACTIVE SUBJECTS CREATED BY ADMINISTRATOR
    all_active_subjects = Subject.query.filter_by(
        is_active=True
    ).order_by(
        Subject.name.asc()
    ).all()

    assigned_subject_ids = set()
    subject_assignments = []

    if selected_section:

        assigned_subject_rows = db.session.query(
            ClassSubject.subject_id
        ).join(
            TeacherSubjectAssignment,
            TeacherSubjectAssignment.class_subject_id == ClassSubject.id
        ).filter(
            TeacherSubjectAssignment.class_section_id == selected_section.id,
            TeacherSubjectAssignment.academic_year_id == active_year.id
        ).all()

        assigned_subject_ids = {
            row[0] for row in assigned_subject_rows
        }

        subject_assignments = TeacherSubjectAssignment.query.filter_by(
            teacher_id=teacher.id,
            class_section_id=selected_section.id,
            academic_year_id=active_year.id
        ).all()

    return render_template(
        "subjects/teacher_subject_assignment.html",
        teacher=teacher,
        active_year=active_year,
        sections=sections,
        selected_section=selected_section,
        all_active_subjects=all_active_subjects,
        assigned_subject_ids=assigned_subject_ids,
        subject_assignments=subject_assignments,
        form=form
    )
