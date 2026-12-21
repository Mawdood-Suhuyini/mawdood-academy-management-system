from datetime import date

from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    abort
)
from flask_login import login_required, current_user
from flask_wtf import FlaskForm
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.academic_year import AcademicYear
from app.models.school_class import SchoolClass
from app.models.class_section import ClassSection
from app.models.student import Student
from app.models.student_enrollment import StudentEnrollment
from app.models.subject import Subject
from app.models.class_subject import ClassSubject
from app.models.teacher import Teacher
from app.models.teacher_class_assignment import TeacherClassAssignment
from app.models.bece_batch import BECEBatch
from app.models.bece_batch_student import BECEBatchStudent
from app.models.bece_student_result import BECEStudentResult


bece_bp = Blueprint(
    "bece",
    __name__,
    url_prefix="/bece"
)


class CSRFForm(FlaskForm):
    pass


# GENERAL HELPERS


def get_role_name():
    if not current_user.is_authenticated or not current_user.role:
        return ""

    return current_user.role.name.lower().strip()


def is_bece_admin():
    return get_role_name() in ("administrator", "headmaster")


def get_teacher():
    if get_role_name() != "teacher":
        return None

    return Teacher.query.filter_by(
        user_id=current_user.id,
        status="active"
    ).first()


def get_jhs3_class():
    return SchoolClass.query.filter(
        db.func.lower(SchoolClass.name) == "jhs 3"
    ).first()


def get_teacher_jhs3_assignment(academic_year_id):
    teacher = get_teacher()

    if not teacher:
        return None

    jhs3 = get_jhs3_class()

    if not jhs3:
        return None

    return (
        TeacherClassAssignment.query
        .join(
            ClassSection,
            TeacherClassAssignment.class_section_id == ClassSection.id
        )
        .join(
            SchoolClass,
            ClassSection.class_id == SchoolClass.id
        )
        .filter(
            TeacherClassAssignment.teacher_id == teacher.id,
            TeacherClassAssignment.academic_year_id == academic_year_id,
            SchoolClass.id == jhs3.id,
            ClassSection.is_active.is_(True)
        )
        .first()
    )


def teacher_can_access_batch(batch):
    if is_bece_admin():
        return True

    if get_role_name() != "teacher":
        return False

    return get_teacher_jhs3_assignment(
        batch.academic_year_id
    ) is not None


def teacher_can_access_candidate(batch, candidate):
    if is_bece_admin():
        return True

    assignment = get_teacher_jhs3_assignment(
        batch.academic_year_id
    )

    if not assignment:
        return False

    enrollment = StudentEnrollment.query.filter_by(
        student_id=candidate.student_id,
        academic_year_id=batch.academic_year_id,
        class_section_id=assignment.class_section_id,
        status="active"
    ).first()

    return enrollment is not None


def get_form_id(field_name):
    try:
        return int(request.form.get(field_name, ""))
    except (TypeError, ValueError):
        return None



# JHS 3 STUDENT HELPERS


def get_jhs3_students(academic_year_id):
    """
    Return all active students enrolled in any JHS 3 section
    for the selected academic year.
    """

    jhs3 = get_jhs3_class()

    if not jhs3:
        return []

    section_ids = [
        section.id
        for section in ClassSection.query.filter_by(
            class_id=jhs3.id,
            is_active=True
        ).all()
    ]

    if not section_ids:
        return []

    return (
        Student.query
        .join(
            StudentEnrollment,
            StudentEnrollment.student_id == Student.id
        )
        .filter(
            StudentEnrollment.academic_year_id == academic_year_id,
            StudentEnrollment.class_section_id.in_(section_ids),
            StudentEnrollment.status == "active",
            Student.status == "active"
        )
        .distinct()
        .order_by(
            Student.first_name.asc(),
            Student.last_name.asc()
        )
        .all()
    )


def register_jhs3_candidates(batch):
    """
    Automatically register all eligible JHS 3 students
    in a BECE batch without creating duplicate candidates.

    This also populates previously created empty batches.
    """

    if batch.is_archived:
        return 0

    eligible_students = get_jhs3_students(
        batch.academic_year_id
    )

    existing_candidates = BECEBatchStudent.query.filter_by(
        batch_id=batch.id
    ).all()

    existing_student_ids = {
        candidate.student_id
        for candidate in existing_candidates
    }

    added_count = 0

    for student in eligible_students:

        if student.id in existing_student_ids:
            continue

        db.session.add(
            BECEBatchStudent(
                batch_id=batch.id,
                student_id=student.id
            )
        )

        added_count += 1

    if added_count:
        db.session.commit()

    return added_count



# BECE SUBJECT HELPERS


def get_jhs3_subjects():
    jhs3 = get_jhs3_class()

    if not jhs3:
        return []

    assignments = (
        ClassSubject.query
        .filter_by(class_id=jhs3.id)
        .join(
            Subject,
            ClassSubject.subject_id == Subject.id
        )
        .filter(
            Subject.is_active.is_(True)
        )
        .order_by(
            Subject.name.asc()
        )
        .all()
    )

    return [
        assignment.subject
        for assignment in assignments
    ]


def normalize_subject_name(name):
    return "".join(
        character
        for character in (name or "").casefold()
        if character.isalnum()
    )


def classify_bece_subjects(subjects):
    """
    Identify BECE core subjects by name.
    All other active JHS 3 subjects are treated as optional.
    """
    core_aliases = {
        "English Language": ("englishlanguage", "english"),
        "Mathematics": ("mathematics", "maths", "math"),
        "Integrated Science": ("integratedscience", "science"),
        "Social Studies": ("socialstudies",),
    }

    recognized_core_ids = set()
    selected_core = {}

    for subject in subjects:
        normalized_name = normalize_subject_name(subject.name)

        for core_name, aliases in core_aliases.items():
            if normalized_name not in aliases:
                continue

            recognized_core_ids.add(subject.id)
            current = selected_core.get(core_name)

            if (
                current is None
                or normalized_name == normalize_subject_name(core_name)
            ):
                selected_core[core_name] = subject

            break

    core_subjects = [
        selected_core[core_name]
        for core_name in core_aliases
        if core_name in selected_core
    ]

    optional_subjects = [
        subject
        for subject in subjects
        if subject.id not in recognized_core_ids
    ]

    missing_core_subjects = [
        core_name
        for core_name in core_aliases
        if core_name not in selected_core
    ]

    return core_subjects, optional_subjects, missing_core_subjects


def calculate_bece_aggregate(subjects, grades):
    core_subjects, optional_subjects, _ = classify_bece_subjects(subjects)

    if len(core_subjects) != 4 or len(optional_subjects) < 2:
        return None

    if any(subject.id not in grades for subject in core_subjects):
        return None

    optional_grades = [
        grades[subject.id]
        for subject in optional_subjects
        if subject.id in grades
    ]

    if len(optional_grades) < 2:
        return None

    core_total = sum(
        grades[subject.id]
        for subject in core_subjects
    )

    best_two_optional = sorted(optional_grades)[:2]

    return core_total + sum(best_two_optional)



# BECE DASHBOARD


@bece_bp.route("/")
@login_required
def dashboard():

    role_name = get_role_name()

    if not is_bece_admin() and role_name != "teacher":
        abort(403)

    if is_bece_admin():

        batches = BECEBatch.query.order_by(
            BECEBatch.batch_year.desc()
        ).all()

    else:

        teacher = get_teacher()

        if not teacher:
            abort(403)

        assignments = TeacherClassAssignment.query.filter_by(
            teacher_id=teacher.id
        ).all()

        assigned_year_ids = {
            assignment.academic_year_id
            for assignment in assignments
            if get_teacher_jhs3_assignment(
                assignment.academic_year_id
            )
        }

        if not assigned_year_ids:
            abort(403)

        batches = BECEBatch.query.filter(
            BECEBatch.academic_year_id.in_(assigned_year_ids)
        ).order_by(
            BECEBatch.batch_year.desc()
        ).all()

    visible_batches = []

    for batch in batches:

        if not batch.is_archived:
            try:
                register_jhs3_candidates(batch)
            except Exception:
                db.session.rollback()
                raise

        if is_bece_admin():
            visible_candidates = batch.students

        else:
            visible_candidates = [
                candidate
                for candidate in batch.students
                if teacher_can_access_candidate(batch, candidate)
            ]

        visible_batches.append({
            "batch": batch,
            "candidate_count": len(visible_candidates)
        })

    total_batches = len(visible_batches)

    active_batches = sum(
        1 for item in visible_batches
        if not item["batch"].is_archived
    )

    total_candidates = sum(
        item["candidate_count"]
        for item in visible_batches
    )

    return render_template(
        "bece/dashboard.html",
        batches=batches,
        visible_batches=visible_batches,
        total_batches=total_batches,
        active_batches=active_batches,
        total_candidates=total_candidates
    )


# CREATE BECE BATCH


@bece_bp.route("/batches/create", methods=["GET", "POST"])
@login_required
def create_batch():

    if not is_bece_admin():
        abort(403)

    form = CSRFForm()

    academic_years = AcademicYear.query.order_by(
        AcademicYear.start_date.desc()
    ).all()

    if request.method == "POST":

        if not form.validate_on_submit():
            flash(
                "Invalid request. Please refresh the page and try again.",
                "danger"
            )
            return redirect(url_for("bece.create_batch"))

        batch_year = request.form.get(
            "batch_year",
            ""
        ).strip()

        academic_year_id = get_form_id("academic_year_id")

        description = request.form.get(
            "description",
            ""
        ).strip()

        if not batch_year.isdigit():
            flash("Enter a valid BECE year.", "danger")
            return redirect(url_for("bece.create_batch"))

        batch_year = int(batch_year)

        if batch_year < 2000 or batch_year > 2100:
            flash("Enter a valid BECE year.", "danger")
            return redirect(url_for("bece.create_batch"))

        academic_year = (
            db.session.get(AcademicYear, academic_year_id)
            if academic_year_id else None
        )

        if not academic_year:
            flash("Please select a valid academic year.", "danger")
            return redirect(url_for("bece.create_batch"))

        existing_batch = BECEBatch.query.filter_by(
            batch_year=batch_year
        ).first()

        if existing_batch:
            flash(
                f"A BECE batch for {batch_year} already exists.",
                "warning"
            )
            return redirect(url_for("bece.dashboard"))

        batch = BECEBatch(
            batch_year=batch_year,
            academic_year_id=academic_year.id,
            description=description or None
        )

        try:
            db.session.add(batch)
            db.session.flush()

            registered_count = 0

            eligible_students = get_jhs3_students(
                academic_year.id
            )

            for student in eligible_students:
                db.session.add(
                    BECEBatchStudent(
                        batch_id=batch.id,
                        student_id=student.id
                    )
                )
                registered_count += 1

            db.session.commit()

            flash(
                f"BECE batch {batch_year} created successfully. "
                f"{registered_count} JHS 3 student(s) registered automatically.",
                "success"
            )

            return redirect(
                url_for(
                    "bece.view_batch",
                    batch_id=batch.id
                )
            )

        except IntegrityError:
            db.session.rollback()

            flash(
                "A batch for this BECE year already exists.",
                "warning"
            )

        except Exception:
            db.session.rollback()

            flash(
                "An error occurred while creating the BECE batch.",
                "danger"
            )

        return redirect(url_for("bece.create_batch"))

    return render_template(
        "bece/create_batch.html",
        form=form,
        academic_years=academic_years,
        current_year=date.today().year
    )


# VIEW BECE BATCH

@bece_bp.route("/batches/<int:batch_id>")
@login_required
def view_batch(batch_id):

    batch = db.session.get(BECEBatch, batch_id)

    if not batch:
        abort(404)

    if not teacher_can_access_batch(batch):
        abort(403)

    if not batch.is_archived:
        register_jhs3_candidates(batch)

    candidates = (
        BECEBatchStudent.query
        .filter_by(batch_id=batch.id)
        .join(
            Student,
            BECEBatchStudent.student_id == Student.id
        )
        .order_by(
            Student.first_name.asc(),
            Student.last_name.asc()
        )
        .all()
    )

    if not is_bece_admin():

        candidates = [
            candidate
            for candidate in candidates
            if teacher_can_access_candidate(batch, candidate)
        ]

    return render_template(
        "bece/view_batch.html",
        batch=batch,
        candidates=candidates,
        is_bece_admin=is_bece_admin()
    )


# MANAGE BECE STUDENTS

@bece_bp.route(
    "/batches/<int:batch_id>/students",
    methods=["GET", "POST"]
)
@login_required
def manage_students(batch_id):

    if not is_bece_admin():
        abort(403)

    form = CSRFForm()

    batch = db.session.get(BECEBatch, batch_id)

    if not batch:
        abort(404)

    if not batch.is_archived:
        register_jhs3_candidates(batch)

    eligible_students = get_jhs3_students(
        batch.academic_year_id
    )

    existing_candidates = BECEBatchStudent.query.filter_by(
        batch_id=batch.id
    ).all()

    existing_student_ids = {
        candidate.student_id
        for candidate in existing_candidates
    }

    available_students = [
        student
        for student in eligible_students
        if student.id not in existing_student_ids
    ]

    if request.method == "POST":

        if not form.validate_on_submit():
            flash(
                "Invalid request. Please refresh the page and try again.",
                "danger"
            )
            return redirect(
                url_for(
                    "bece.manage_students",
                    batch_id=batch.id
                )
            )

        if batch.is_archived:
            flash(
                "Archived BECE batches cannot be modified.",
                "warning"
            )
            return redirect(
                url_for(
                    "bece.view_batch",
                    batch_id=batch.id
                )
            )

        selected_ids = request.form.getlist("student_ids")

        if not selected_ids:
            flash("Select at least one student.", "warning")
            return redirect(
                url_for(
                    "bece.manage_students",
                    batch_id=batch.id
                )
            )

        valid_student_ids = {
            student.id
            for student in available_students
        }

        try:
            added_count = 0

            for selected_id in selected_ids:

                try:
                    student_id = int(selected_id)
                except (TypeError, ValueError):
                    continue

                if student_id not in valid_student_ids:
                    continue

                db.session.add(
                    BECEBatchStudent(
                        batch_id=batch.id,
                        student_id=student_id
                    )
                )

                added_count += 1

            if added_count == 0:
                db.session.rollback()

                flash(
                    "No eligible students were selected.",
                    "warning"
                )

            else:
                db.session.commit()

                flash(
                    f"{added_count} student(s) added to the BECE batch.",
                    "success"
                )

        except Exception:
            db.session.rollback()

            flash(
                "An error occurred while adding students.",
                "danger"
            )

        return redirect(
            url_for(
                "bece.view_batch",
                batch_id=batch.id
            )
        )

    return render_template(
        "bece/manage_students.html",
        form=form,
        batch=batch,
        available_students=available_students
    )


# ENTER BECE RESULTS

@bece_bp.route(
    "/batches/<int:batch_id>/candidates/<int:candidate_id>/results",
    methods=["GET", "POST"]
)
@login_required
def enter_results(batch_id, candidate_id):

    if not is_bece_admin() and get_role_name() != "teacher":
        abort(403)

    form = CSRFForm()

    batch = db.session.get(BECEBatch, batch_id)

    if not batch:
        abort(404)

    if not teacher_can_access_batch(batch):
        abort(403)

    if batch.is_archived:
        flash(
            "Results cannot be modified in an archived BECE batch.",
            "warning"
        )
        return redirect(
            url_for(
                "bece.view_batch",
                batch_id=batch.id
            )
        )

    candidate = BECEBatchStudent.query.filter_by(
        id=candidate_id,
        batch_id=batch.id
    ).first()

    if not candidate:
        abort(404)

    if not teacher_can_access_candidate(batch, candidate):
        abort(403)

    subjects = get_jhs3_subjects()
    core_subjects, optional_subjects, missing_core = (
        classify_bece_subjects(subjects)
    )

    if len(core_subjects) != 4 or len(optional_subjects) < 2:
        if missing_core:
            message = (
                "The following BECE core subject(s) are missing from "
                "the JHS 3 subject list: " + ", ".join(missing_core) + "."
            )
        else:
            message = (
                "At least two optional JHS 3 subjects are required "
                "in addition to the four core subjects."
            )

        flash(message, "danger")
        return redirect(
            url_for(
                "bece.view_batch",
                batch_id=batch.id
            )
        )

    existing_results = BECEStudentResult.query.filter_by(
        batch_student_id=candidate.id
    ).all()

    results_by_subject = {
        result.subject_id: result
        for result in existing_results
    }

    if request.method == "POST":

        if not form.validate_on_submit():
            flash(
                "Invalid request. Please refresh the page and try again.",
                "danger"
            )
            return redirect(
                url_for(
                    "bece.enter_results",
                    batch_id=batch.id,
                    candidate_id=candidate.id
                )
            )

        submitted_grades = {}
        validation_errors = []

        for subject in subjects:

            raw_grade = request.form.get(
                f"grade_{subject.id}",
                ""
            ).strip()

            if not raw_grade:
                submitted_grades[subject.id] = None
                continue

            if not raw_grade.isdigit():
                validation_errors.append(
                    f"{subject.name}: enter a whole-number grade."
                )
                continue

            grade = int(raw_grade)

            if grade < 1 or grade > 9:
                validation_errors.append(
                    f"{subject.name}: grade must be between 1 and 9."
                )
                continue

            submitted_grades[subject.id] = grade

        if validation_errors:
            for error in validation_errors:
                flash(error, "danger")

            return redirect(
                url_for(
                    "bece.enter_results",
                    batch_id=batch.id,
                    candidate_id=candidate.id
                )
            )

        try:
            for subject in subjects:

                grade = submitted_grades[subject.id]

                existing_result = results_by_subject.get(
                    subject.id
                )

                if grade is None:

                    if existing_result:
                        db.session.delete(existing_result)

                    continue

                if existing_result:
                    existing_result.grade = str(grade)

                else:
                    db.session.add(
                        BECEStudentResult(
                            batch_student_id=candidate.id,
                            subject_id=subject.id,
                            grade=str(grade)
                        )
                    )

            db.session.flush()

            saved_results = BECEStudentResult.query.filter_by(
                batch_student_id=candidate.id
            ).all()

            saved_grades = {
                result.subject_id: int(result.grade)
                for result in saved_results
                if result.grade.isdigit()
            }

            candidate.aggregate = calculate_bece_aggregate(
                subjects,
                saved_grades
            )

            db.session.commit()

            if candidate.aggregate is not None:
                flash(
                    "BECE grades saved and aggregate calculated successfully.",
                    "success"
                )
            else:
                flash(
                    "BECE grades saved. The aggregate will be calculated "
                    "when all four core subjects and at least two optional "
                    "subjects have grades.",
                    "success"
                )

            return redirect(
                url_for(
                    "bece.enter_results",
                    batch_id=batch.id,
                    candidate_id=candidate.id
                )
            )

        except Exception:
            db.session.rollback()

            flash(
                "An error occurred while saving BECE results.",
                "danger"
            )

            return redirect(
                url_for(
                    "bece.enter_results",
                    batch_id=batch.id,
                    candidate_id=candidate.id
                )
            )

    return render_template(
        "bece/enter_results.html",
        form=form,
        batch=batch,
        candidate=candidate,
        subjects=subjects,
        core_subjects=core_subjects,
        optional_subjects=optional_subjects,
        results_by_subject=results_by_subject
    )


# ARCHIVE BECE BATCH

@bece_bp.route(
    "/batches/<int:batch_id>/archive",
    methods=["POST"]
)
@login_required
def archive_batch(batch_id):

    if not is_bece_admin():
        abort(403)

    form = CSRFForm()

    if not form.validate_on_submit():
        flash(
            "Invalid request. Please refresh the page and try again.",
            "danger"
        )
        return redirect(url_for("bece.dashboard"))

    batch = db.session.get(BECEBatch, batch_id)

    if not batch:
        abort(404)

    batch.is_archived = True

    try:
        db.session.commit()

        flash(
            f"BECE batch {batch.batch_year} archived successfully.",
            "success"
        )

    except Exception:
        db.session.rollback()

        flash(
            "Unable to archive the BECE batch.",
            "danger"
        )

    return redirect(
        url_for(
            "bece.view_batch",
            batch_id=batch.id
        )
    )
