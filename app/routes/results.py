
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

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
from sqlalchemy import or_

from app.extensions import db
from app.models.academic_year import AcademicYear
from app.models.term import Term
from app.models.school_class import SchoolClass
from app.models.class_section import ClassSection
from app.models.subject import Subject
from app.models.class_subject import ClassSubject
from app.models.teacher import Teacher
from app.models.teacher_subject_assignment import TeacherSubjectAssignment
from app.models.student import Student
from app.models.student_enrollment import StudentEnrollment
from app.models.student_result import StudentResult
from app.services.grading_service import get_grade_and_remark
from app.utils.decorators import roles_required
from app.models.teacher_class_assignment import TeacherClassAssignment


results_bp = Blueprint(
    "results",
    __name__,
    url_prefix="/results"
)


class CSRFForm(FlaskForm):
    pass


# GENERAL HELPERS

def get_form_id(field_name):
    try:
        return int(request.form.get(field_name, ""))
    except (TypeError, ValueError):
        return None


def is_administrator():
    return bool(
        current_user.role
        and current_user.role.name.strip().casefold() == "administrator"
    )


def get_teacher():
    teacher = Teacher.query.filter_by(
        user_id=current_user.id
    ).first()

    if not teacher or teacher.status != "active":
        abort(403)

    return teacher






def get_available_years():
    if is_administrator():
        return AcademicYear.query.order_by(
            AcademicYear.start_date.desc()
        ).all()

    teacher = get_teacher()

    class_year_ids = db.session.query(
        TeacherClassAssignment.academic_year_id
    ).filter_by(
        teacher_id=teacher.id
    ).distinct().all()

    subject_year_ids = db.session.query(
        TeacherSubjectAssignment.academic_year_id
    ).filter_by(
        teacher_id=teacher.id
    ).distinct().all()

    year_ids = {
        row[0] for row in class_year_ids
    } | {
        row[0] for row in subject_year_ids
    }

    if not year_ids:
        return []

    return AcademicYear.query.filter(
        AcademicYear.id.in_(year_ids)
    ).order_by(
        AcademicYear.start_date.desc()
    ).all()


def get_available_sections(academic_year_id):
    if is_administrator():
        return ClassSection.query.join(
            SchoolClass,
            ClassSection.class_id == SchoolClass.id
        ).filter(
            ClassSection.is_active.is_(True),
            SchoolClass.is_active.is_(True)
        ).order_by(
            SchoolClass.name.asc(),
            ClassSection.name.asc()
        ).all()

    teacher = get_teacher()

    class_section_ids = db.session.query(
        TeacherClassAssignment.class_section_id
    ).filter_by(
        teacher_id=teacher.id,
        academic_year_id=academic_year_id
    ).distinct().all()

    subject_section_ids = db.session.query(
        TeacherSubjectAssignment.class_section_id
    ).filter_by(
        teacher_id=teacher.id,
        academic_year_id=academic_year_id
    ).distinct().all()

    section_ids = {
        row[0] for row in class_section_ids
    } | {
        row[0] for row in subject_section_ids
    }

    if not section_ids:
        return []

    return ClassSection.query.join(
        SchoolClass,
        ClassSection.class_id == SchoolClass.id
    ).filter(
        ClassSection.id.in_(section_ids),
        ClassSection.is_active.is_(True),
        SchoolClass.is_active.is_(True)
    ).order_by(
        SchoolClass.name.asc(),
        ClassSection.name.asc()
    ).all()


def get_available_subjects(section_id, academic_year_id):
    section = db.session.get(ClassSection, section_id)

    if not section:
        return []

    if is_administrator():
        return ClassSubject.query.join(
            Subject,
            ClassSubject.subject_id == Subject.id
        ).filter(
            ClassSubject.class_id == section.class_id,
            Subject.is_active.is_(True)
        ).order_by(
            Subject.name.asc()
        ).all()

    teacher = get_teacher()

    # A class teacher can access the subjects assigned
    # to their assigned class section.
    class_teacher_assignment = TeacherClassAssignment.query.filter_by(
        teacher_id=teacher.id,
        class_section_id=section_id,
        academic_year_id=academic_year_id
    ).first()

    if class_teacher_assignment:
        return ClassSubject.query.join(
            Subject,
            ClassSubject.subject_id == Subject.id
        ).filter(
            ClassSubject.class_id == section.class_id,
            Subject.is_active.is_(True)
        ).order_by(
            Subject.name.asc()
        ).all()

    # Subject teachers can access only their assigned subjects.
    return ClassSubject.query.join(
        TeacherSubjectAssignment,
        TeacherSubjectAssignment.class_subject_id == ClassSubject.id
    ).join(
        Subject,
        ClassSubject.subject_id == Subject.id
    ).filter(
        TeacherSubjectAssignment.teacher_id == teacher.id,
        TeacherSubjectAssignment.class_section_id == section_id,
        TeacherSubjectAssignment.academic_year_id == academic_year_id,
        ClassSubject.class_id == section.class_id,
        Subject.is_active.is_(True)
    ).order_by(
        Subject.name.asc()
    ).all()


def teacher_can_enter_result(
    teacher,
    class_subject_id,
    section_id,
    academic_year_id
):
    # Allow a teacher assigned to the entire class section.
    class_assignment = TeacherClassAssignment.query.filter_by(
        teacher_id=teacher.id,
        class_section_id=section_id,
        academic_year_id=academic_year_id
    ).first()

    if class_assignment:
        return True

    # Otherwise, require a specific subject assignment.
    return TeacherSubjectAssignment.query.filter_by(
        teacher_id=teacher.id,
        class_subject_id=class_subject_id,
        class_section_id=section_id,
        academic_year_id=academic_year_id
    ).first() is not None

def get_enrolled_students(academic_year_id, section_id, term):
    return Student.query.join(
        StudentEnrollment,
        StudentEnrollment.student_id == Student.id
    ).filter(
        StudentEnrollment.academic_year_id == academic_year_id,
        StudentEnrollment.class_section_id == section_id,
        StudentEnrollment.status == "active",
        Student.status == "active",
        StudentEnrollment.enrollment_date <= term.end_date,
        or_(
            StudentEnrollment.end_date.is_(None),
            StudentEnrollment.end_date >= term.start_date
        )
    ).order_by(
        Student.first_name.asc(),
        Student.last_name.asc()
    ).all()


def teacher_can_enter_result(
    teacher,
    class_subject_id,
    section_id,
    academic_year_id
):
    return TeacherSubjectAssignment.query.filter_by(
        teacher_id=teacher.id,
        class_subject_id=class_subject_id,
        class_section_id=section_id,
        academic_year_id=academic_year_id
    ).first() is not None


def parse_mark(value):
    try:
        mark = Decimal(value.strip())

        if not mark.is_finite():
            return None

        if mark < 0 or mark > 100:
            return None

        return mark.quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP
        )

    except (InvalidOperation, AttributeError):
        return None


def results_url(
    academic_year_id=None,
    term_id=None,
    class_section_id=None,
    class_subject_id=None,
    result_type="examination_only"
):
    return url_for(
        "results.index",
        academic_year_id=academic_year_id,
        term_id=term_id,
        class_section_id=class_section_id,
        class_subject_id=class_subject_id,
        result_type=result_type
    )


# RESULTS DASHBOARD AND MARK ENTRY

@results_bp.route("/", methods=["GET", "POST"])
@roles_required("Administrator", "Teacher")
def index():

    form = CSRFForm()

    academic_years = get_available_years()
    available_year_ids = {year.id for year in academic_years}

    active_year = next(
        (
            year for year in academic_years
            if year.is_active
        ),
        academic_years[0] if academic_years else None
    )

    selected_year_id = request.values.get(
        "academic_year_id",
        type=int
    )

    selected_year = (
        db.session.get(AcademicYear, selected_year_id)
        if selected_year_id
        else active_year
    )

    if selected_year and selected_year.id not in available_year_ids:
        abort(403)

    terms = []
    sections = []
    subjects = []
    students = []
    existing_results = {}

    selected_term = None
    selected_section = None
    selected_subject = None

    selected_term_id = request.values.get(
        "term_id",
        type=int
    )

    selected_section_id = request.values.get(
        "class_section_id",
        type=int
    )

    selected_subject_id = request.values.get(
        "class_subject_id",
        type=int
    )

    result_type = request.values.get(
        "result_type",
        "examination_only"
    )

    if result_type not in (
        "examination_only",
        "assessment_examination"
    ):
        result_type = "examination_only"

    # A direct visit to /results/ displays the dashboard.
    # Category links include result_type and display their
    # respective mark-entry pages.

    entry_mode = "result_type" in request.values

    if selected_year:

        terms = Term.query.filter_by(
            academic_year_id=selected_year.id
        ).order_by(
            Term.start_date.asc()
        ).all()

        sections = get_available_sections(selected_year.id)

        if selected_term_id:
            selected_term = next(
                (
                    term for term in terms
                    if term.id == selected_term_id
                ),
                None
            )

        if selected_section_id:
            selected_section = next(
                (
                    section for section in sections
                    if section.id == selected_section_id
                ),
                None
            )

        if selected_section:

            subjects = get_available_subjects(
                selected_section.id,
                selected_year.id
            )

            if selected_subject_id:
                selected_subject = next(
                    (
                        item for item in subjects
                        if item.id == selected_subject_id
                    ),
                    None
                )

        if selected_term and selected_section and selected_subject:

            students = get_enrolled_students(
                selected_year.id,
                selected_section.id,
                selected_term
            )

            if students:

                student_ids = [
                    student.id for student in students
                ]

                results = StudentResult.query.filter(
                    StudentResult.student_id.in_(student_ids),
                    StudentResult.class_subject_id == selected_subject.id,
                    StudentResult.class_section_id == selected_section.id,
                    StudentResult.academic_year_id == selected_year.id,
                    StudentResult.term_id == selected_term.id,
                    StudentResult.result_type == result_type
                ).all()

                existing_results = {
                    result.student_id: result
                    for result in results
                }

    # SAVE STUDENT RESULTS

    if request.method == "POST":

        if not form.validate_on_submit():
            flash(
                "Invalid request. Please refresh the page and try again.",
                "danger"
            )
            return redirect(url_for("results.index"))

        academic_year_id = get_form_id("academic_year_id")
        term_id = get_form_id("term_id")
        section_id = get_form_id("class_section_id")
        class_subject_id = get_form_id("class_subject_id")

        result_type = request.form.get(
            "result_type",
            "examination_only"
        )

        academic_year = (
            db.session.get(AcademicYear, academic_year_id)
            if academic_year_id else None
        )

        term = (
            db.session.get(Term, term_id)
            if term_id else None
        )

        section = (
            db.session.get(ClassSection, section_id)
            if section_id else None
        )

        class_subject = (
            db.session.get(ClassSubject, class_subject_id)
            if class_subject_id else None
        )

        if result_type not in (
            "examination_only",
            "assessment_examination"
        ):
            flash("Invalid result category.", "danger")
            return redirect(url_for("results.index"))

        if (
            not academic_year
            or academic_year.id not in available_year_ids
        ):
            abort(403)

        if (
            not term
            or term.academic_year_id != academic_year.id
        ):
            flash("Please select a valid term.", "danger")
            return redirect(url_for("results.index"))

        if (
            not section
            or not section.is_active
            or not section.school_class.is_active
        ):
            flash("Please select a valid class section.", "danger")
            return redirect(url_for("results.index"))

        if (
            not class_subject
            or class_subject.class_id != section.class_id
            or not class_subject.subject.is_active
        ):
            flash("Please select a valid subject.", "danger")
            return redirect(url_for("results.index"))

        if not is_administrator():

            teacher = get_teacher()

            if not teacher_can_enter_result(
                teacher,
                class_subject.id,
                section.id,
                academic_year.id
            ):
                abort(403)

        students = get_enrolled_students(
            academic_year.id,
            section.id,
            term
        )

        if not students:
            flash(
                "There are no active students enrolled in this section.",
                "warning"
            )

            return redirect(
                results_url(
                    academic_year.id,
                    term.id,
                    section.id,
                    class_subject.id,
                    result_type
                )
            )

        student_ids = [
            student.id for student in students
        ]

        existing_records = StudentResult.query.filter(
            StudentResult.student_id.in_(student_ids),
            StudentResult.class_subject_id == class_subject.id,
            StudentResult.class_section_id == section.id,
            StudentResult.academic_year_id == academic_year.id,
            StudentResult.term_id == term.id,
            StudentResult.result_type == result_type
        ).all()

        existing_by_student = {
            result.student_id: result
            for result in existing_records
        }

        pending_updates = []
        skipped_published = 0

        for student in students:

            result = existing_by_student.get(student.id)

            # Teachers cannot edit published results.
            # However, published records for other students
            # must not prevent saving editable student results.

            if (
                result
                and result.is_published
                and not is_administrator()
            ):
                skipped_published += 1
                continue

            assessment_value = request.form.get(
                f"assessment_{student.id}",
                ""
            ).strip()

            examination_value = request.form.get(
                f"examination_{student.id}",
                ""
            ).strip()

            if result_type == "examination_only":

                if not examination_value:
                    continue

                examination_mark = parse_mark(examination_value)

                if examination_mark is None:
                    flash(
                        f"Invalid examination mark for "
                        f"{student.first_name} {student.last_name}. "
                        "Marks must be between 0 and 100.",
                        "danger"
                    )

                    return redirect(
                        results_url(
                            academic_year.id,
                            term.id,
                            section.id,
                            class_subject.id,
                            result_type
                        )
                    )

                assessment_mark = Decimal("0.00")
                total_mark = examination_mark

            else:

                if not assessment_value and not examination_value:
                    continue

                if not assessment_value or not examination_value:
                    flash(
                        f"Both assessment and examination marks are "
                        f"required for {student.first_name} "
                        f"{student.last_name}.",
                        "danger"
                    )

                    return redirect(
                        results_url(
                            academic_year.id,
                            term.id,
                            section.id,
                            class_subject.id,
                            result_type
                        )
                    )

                assessment_mark = parse_mark(assessment_value)
                examination_mark = parse_mark(examination_value)

                if (
                    assessment_mark is None
                    or examination_mark is None
                ):
                    flash(
                        f"Invalid marks for {student.first_name} "
                        f"{student.last_name}. Both marks must be "
                        "between 0 and 100.",
                        "danger"
                    )

                    return redirect(
                        results_url(
                            academic_year.id,
                            term.id,
                            section.id,
                            class_subject.id,
                            result_type
                        )
                    )

                total_mark = (
                        assessment_mark + examination_mark
                ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

            grade, remark = get_grade_and_remark(total_mark)

            if not result:
                result = StudentResult(
                    student_id=student.id,
                    class_subject_id=class_subject.id,
                    class_section_id=section.id,
                    academic_year_id=academic_year.id,
                    term_id=term.id,
                    result_type=result_type,
                    recorded_by=current_user.id
                )

            result.assessment_mark = assessment_mark
            result.examination_mark = examination_mark
            result.total_mark = total_mark
            result.grade = grade
            result.remark = remark
            result.recorded_by = current_user.id

            pending_updates.append(result)

        if not pending_updates:

            if skipped_published:
                message = (
                    "There are no editable student results. "
                    "The existing results have already been published."
                )
            else:
                message = (
                    "No marks were entered. Please enter at least one result."
                )

            flash(message, "warning")

            return redirect(
                results_url(
                    academic_year.id,
                    term.id,
                    section.id,
                    class_subject.id,
                    result_type
                )
            )

        try:

            for result in pending_updates:
                db.session.add(result)

            db.session.commit()

            success_message = (
                f"{len(pending_updates)} student result(s) saved successfully."
            )

            if skipped_published:
                success_message += (
                    f" {skipped_published} published result(s) were left unchanged."
                )

            flash(success_message, "success")

        except Exception:
            db.session.rollback()

            flash(
                "An error occurred while saving results. "
                "Please try again.",
                "danger"
            )

        return redirect(
            results_url(
                academic_year.id,
                term.id,
                section.id,
                class_subject.id,
                result_type
            )
        )

    # SELECT THE CORRECT RESULTS PAGE

    if not entry_mode:
        template = "results/dashboard.html"

    elif result_type == "assessment_examination":
        template = "results/assessment_examination.html"

    else:
        template = "results/examination_only.html"

    return render_template(
        template,
        form=form,
        academic_years=academic_years,
        selected_year=selected_year,
        terms=terms,
        selected_term=selected_term,
        sections=sections,
        selected_section=selected_section,
        subjects=subjects,
        selected_subject=selected_subject,
        students=students,
        existing_results=existing_results,
        result_type=result_type,
        is_administrator=is_administrator()
    )


# RESULT CATEGORY ROUTES

@results_bp.route("/examination-only")
@roles_required("Administrator", "Teacher")
def examination_only():
    return redirect(
        url_for(
            "results.index",
            result_type="examination_only"
        )
    )


@results_bp.route("/assessment-examination")
@roles_required("Administrator", "Teacher")
def assessment_examination():
    return redirect(
        url_for(
            "results.index",
            result_type="assessment_examination"
        )
    )


# THREE-TERM EXAMINATION SUMMARY

@results_bp.route("/three-term-summary", methods=["GET"])
@roles_required("Administrator")
def three_term_summary():

    academic_years = get_available_years()

    selected_year_id = request.args.get(
        "academic_year_id",
        type=int
    )

    selected_section_id = request.args.get(
        "class_section_id",
        type=int
    )

    selected_year = (
        db.session.get(AcademicYear, selected_year_id)
        if selected_year_id
        else next(
            (year for year in academic_years if year.is_active),
            None
        )
    )

    if selected_year and selected_year not in academic_years:
        abort(403)

    sections = []
    selected_section = None
    terms = []
    summary_rows = []
    subjects = []
    summary_ready = False
    missing_term_count = 0

    if selected_year:

        sections = get_available_sections(selected_year.id)

        terms = Term.query.filter_by(
            academic_year_id=selected_year.id
        ).order_by(
            Term.start_date.asc()
        ).all()

        if selected_section_id:
            selected_section = next(
                (
                    section for section in sections
                    if section.id == selected_section_id
                ),
                None
            )

        if selected_section:

            if len(terms) != 3:
                flash(
                    "This academic year must have exactly three terms "
                    "before the summary can be generated.",
                    "warning"
                )

            else:

                term_ids = [term.id for term in terms]

                class_subjects = ClassSubject.query.filter_by(
                    class_id=selected_section.class_id
                ).join(
                    Subject,
                    ClassSubject.subject_id == Subject.id
                ).filter(
                    Subject.is_active.is_(True)
                ).order_by(
                    Subject.name.asc()
                ).all()

                subjects = class_subjects

                enrolled_students = Student.query.join(
                    StudentEnrollment,
                    StudentEnrollment.student_id == Student.id
                ).filter(
                    StudentEnrollment.academic_year_id == selected_year.id,
                    StudentEnrollment.class_section_id == selected_section.id,
                    StudentEnrollment.status == "active",
                    Student.status == "active",
                    StudentEnrollment.enrollment_date <= selected_year.end_date,
                    or_(
                        StudentEnrollment.end_date.is_(None),
                        StudentEnrollment.end_date >= selected_year.start_date
                    )
                ).distinct().order_by(
                    Student.first_name.asc(),
                    Student.last_name.asc()
                ).all()

                student_ids = [
                    student.id for student in enrolled_students
                ]

                results = []

                if student_ids and subjects:
                    results = StudentResult.query.filter(
                        StudentResult.student_id.in_(student_ids),
                        StudentResult.class_section_id == selected_section.id,
                        StudentResult.academic_year_id == selected_year.id,
                        StudentResult.term_id.in_(term_ids),
                        StudentResult.result_type == "examination_only"
                    ).all()

                result_lookup = {
                    (
                        result.student_id,
                        result.class_subject_id,
                        result.term_id
                    ): result
                    for result in results
                }

                for student in enrolled_students:

                    subject_results = []
                    student_subject_averages = []

                    for class_subject in subjects:

                        term_marks = []

                        for term in terms:
                            result = result_lookup.get(
                                (
                                    student.id,
                                    class_subject.id,
                                    term.id
                                )
                            )

                            mark = (
                                Decimal(str(result.examination_mark))
                                if result
                                and result.examination_mark is not None
                                else None
                            )

                            term_marks.append(mark)

                        complete = all(
                            mark is not None
                            for mark in term_marks
                        )

                        if complete:
                            subject_average = (
                                sum(term_marks) / Decimal("3")
                            ).quantize(
                                Decimal("0.01"),
                                rounding=ROUND_HALF_UP
                            )

                            grade, remark = get_grade_and_remark(subject_average)

                            student_subject_averages.append(
                                subject_average
                            )

                        else:
                            subject_average = None
                            grade = None
                            remark = None

                        subject_results.append({
                            "subject": class_subject.subject.name,
                            "term_marks": term_marks,
                            "average": subject_average,
                            "grade": grade,
                            "remark": remark,
                            "complete": complete
                        })

                    all_subjects_complete = (
                        bool(subjects)
                        and len(student_subject_averages) == len(subjects)
                    )

                    if all_subjects_complete:
                        overall_average = (
                            sum(student_subject_averages)
                            / Decimal(len(student_subject_averages))
                        ).quantize(
                            Decimal("0.01"),
                            rounding=ROUND_HALF_UP
                        )

                        overall_grade, overall_remark = get_grade_and_remark(
                            overall_average
                        )
                    else:
                        overall_average = None
                        overall_grade = None
                        overall_remark = None

                    if not all_subjects_complete:
                        missing_term_count += 1

                    summary_rows.append({
                        "student": student,
                        "subjects": subject_results,
                        "overall_average": overall_average,
                        "overall_grade": overall_grade,
                        "overall_remark": overall_remark,
                        "complete": all_subjects_complete,
                        "position": None
                    })

                ranked_students = sorted(
                    [
                        row for row in summary_rows
                        if row["overall_average"] is not None
                    ],
                    key=lambda row: (
                        -row["overall_average"],
                        row["student"].last_name,
                        row["student"].first_name
                    )
                )

                previous_average = None
                previous_position = 0

                for index, row in enumerate(ranked_students, start=1):

                    if row["overall_average"] != previous_average:
                        previous_position = index
                        previous_average = row["overall_average"]

                    row["position"] = previous_position

                summary_rows.sort(
                    key=lambda row: (
                        row["position"] is None,
                        row["position"] or 999999,
                        row["student"].last_name,
                        row["student"].first_name
                    )
                )

                summary_ready = True

    return render_template(
        "results/three_term_summary.html",
        academic_years=academic_years,
        selected_year=selected_year,
        sections=sections,
        selected_section=selected_section,
        terms=terms,
        subjects=subjects,
        summary_rows=summary_rows,
        summary_ready=summary_ready,
        missing_term_count=missing_term_count
    )
