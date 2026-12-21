
from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP

from flask import Blueprint, render_template, request, abort
from flask_login import current_user
from sqlalchemy import or_

from app.extensions import db
from app.models.academic_year import AcademicYear
from app.models.term import Term
from app.models.school_class import SchoolClass
from app.models.class_section import ClassSection
from app.models.teacher import Teacher
from app.models.teacher_class_assignment import TeacherClassAssignment
from app.models.student import Student
from app.models.student_enrollment import StudentEnrollment
from app.models.student_result import StudentResult
from app.models.class_subject import ClassSubject
from app.models.subject import Subject
from app.models.attendance_record import AttendanceRecord
from app.models.attendance_setting import AttendanceSetting
from app.models.school_holiday import SchoolHoliday
from app.services.grading_service import (
    get_grade_and_remark,
    get_result_grade_and_remark
)
from app.utils.decorators import roles_required


reports_bp = Blueprint(
    "reports",
    __name__,
    url_prefix="/reports"
)


# GENERAL HELPERS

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

    return AcademicYear.query.join(
        TeacherClassAssignment,
        TeacherClassAssignment.academic_year_id == AcademicYear.id
    ).filter(
        TeacherClassAssignment.teacher_id == teacher.id
    ).distinct().order_by(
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

    assigned_section_ids = db.session.query(
        TeacherClassAssignment.class_section_id
    ).filter(
        TeacherClassAssignment.teacher_id == teacher.id,
        TeacherClassAssignment.academic_year_id == academic_year_id
    ).subquery()

    return ClassSection.query.join(
        SchoolClass,
        ClassSection.class_id == SchoolClass.id
    ).filter(
        ClassSection.id.in_(assigned_section_ids),
        ClassSection.is_active.is_(True),
        SchoolClass.is_active.is_(True)
    ).order_by(
        SchoolClass.name.asc(),
        ClassSection.name.asc()
    ).all()


def get_enrolled_students(academic_year, section, start_date, end_date):
    return Student.query.join(
        StudentEnrollment,
        StudentEnrollment.student_id == Student.id
    ).filter(
        StudentEnrollment.academic_year_id == academic_year.id,
        StudentEnrollment.class_section_id == section.id,
        StudentEnrollment.status == "active",
        Student.status == "active",
        StudentEnrollment.enrollment_date <= end_date,
        or_(
            StudentEnrollment.end_date.is_(None),
            StudentEnrollment.end_date >= start_date
        )
    ).distinct().order_by(
        Student.first_name.asc(),
        Student.last_name.asc()
    ).all()


def get_class_subjects(section):
    return ClassSubject.query.join(
        Subject,
        ClassSubject.subject_id == Subject.id
    ).filter(
        ClassSubject.class_id == section.class_id,
        Subject.is_active.is_(True)
    ).order_by(
        Subject.name.asc()
    ).all()


def calculate_positions(rows):
    ranked_rows = sorted(
        [
            row for row in rows
            if row["complete"] and row["total_marks"] is not None
        ],
        key=lambda row: (
            -row["total_marks"],
            row["student"].last_name,
            row["student"].first_name
        )
    )

    previous_total = None
    previous_position = 0

    for index, row in enumerate(ranked_rows, start=1):
        if row["total_marks"] != previous_total:
            previous_position = index
            previous_total = row["total_marks"]

        row["position"] = previous_position

    rows.sort(
        key=lambda row: (
            row["position"] is None,
            row["position"] or 999999,
            row["student"].last_name,
            row["student"].first_name
        )
    )

    return rows


# ATTENDANCE CALCULATIONS

def get_working_days():
    setting = AttendanceSetting.query.first()

    if not setting or not setting.working_days:
        return {0, 1, 2, 3, 4}

    try:
        return {
            int(day)
            for day in setting.working_days
            if 0 <= int(day) <= 6
        }
    except (TypeError, ValueError):
        return {0, 1, 2, 3, 4}


def calculate_attendance(
    students,
    academic_year,
    section,
    period_start,
    period_end
):
    attendance = {
        student.id: {
            "present": 0,
            "total": 0
        }
        for student in students
    }

    if not students or not period_start or not period_end:
        return attendance

    student_ids = [student.id for student in students]

    enrollments = StudentEnrollment.query.filter(
        StudentEnrollment.academic_year_id == academic_year.id,
        StudentEnrollment.class_section_id == section.id,
        StudentEnrollment.student_id.in_(student_ids)
    ).all()

    enrollment_lookup = {
        enrollment.student_id: enrollment
        for enrollment in enrollments
    }

    holidays = SchoolHoliday.query.filter(
        SchoolHoliday.academic_year_id == academic_year.id,
        SchoolHoliday.start_date <= period_end,
        SchoolHoliday.end_date >= period_start
    ).all()

    holiday_dates = set()

    for holiday in holidays:
        current_date = max(holiday.start_date, period_start)
        holiday_end = min(holiday.end_date, period_end)

        while current_date <= holiday_end:
            holiday_dates.add(current_date)
            current_date += timedelta(days=1)

    working_days = get_working_days()

    attendance_records = AttendanceRecord.query.filter(
        AttendanceRecord.academic_year_id == academic_year.id,
        AttendanceRecord.class_section_id == section.id,
        AttendanceRecord.student_id.in_(student_ids),
        AttendanceRecord.attendance_date >= period_start,
        AttendanceRecord.attendance_date <= period_end
    ).all()

    present_dates = {}

    for record in attendance_records:
        if record.status == "present":
            present_dates.setdefault(
                record.student_id,
                set()
            ).add(record.attendance_date)

    for student in students:
        enrollment = enrollment_lookup.get(student.id)

        if not enrollment:
            continue

        student_start = max(
            period_start,
            enrollment.enrollment_date
        )

        student_end = min(
            period_end,
            enrollment.end_date or period_end
        )

        if student_start > student_end:
            continue

        scheduled_dates = set()
        current_date = student_start

        while current_date <= student_end:
            if (
                current_date.weekday() in working_days
                and current_date not in holiday_dates
            ):
                scheduled_dates.add(current_date)

            current_date += timedelta(days=1)

        present = len(
            present_dates.get(student.id, set())
            .intersection(scheduled_dates)
        )

        attendance[student.id] = {
            "present": present,
            "total": len(scheduled_dates)
        }

    return attendance


def attach_attendance(report_rows, attendance_data):
    for row in report_rows:
        student_attendance = attendance_data.get(
            row["student"].id,
            {"present": 0, "total": 0}
        )

        row["attendance_present"] = student_attendance["present"]
        row["attendance_total"] = student_attendance["total"]


# REPORTS DASHBOARD AND STUDENT REPORT LIST

@reports_bp.route("/", methods=["GET"])
@roles_required("Administrator", "Teacher")
def index():

    academic_years = get_available_years()

    available_year_ids = {
        year.id for year in academic_years
    }

    active_year = next(
        (
            year for year in academic_years
            if year.is_active
        ),
        None
    )

    selected_year_id = request.args.get(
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

    selected_term = None
    selected_section = None

    selected_term_id = request.args.get(
        "term_id",
        type=int
    )

    selected_section_id = request.args.get(
        "class_section_id",
        type=int
    )

    report_type = request.args.get(
        "report_type",
        ""
    )

    allowed_report_types = (
        "examination_only",
        "assessment_examination",
        "three_term_summary"
    )

    if report_type not in allowed_report_types:
        report_type = ""

    report_rows = []
    subjects = []
    summary_ready = False
    missing_students = 0

    if selected_year:

        terms = Term.query.filter_by(
            academic_year_id=selected_year.id
        ).order_by(
            Term.start_date.asc()
        ).all()

        sections = get_available_sections(
            selected_year.id
        )

        if selected_term_id:
            selected_term = next(
                (
                    term for term in terms
                    if term.id == selected_term_id
                ),
                None
            )

            if not selected_term:
                abort(404)

        if selected_section_id:
            selected_section = next(
                (
                    section for section in sections
                    if section.id == selected_section_id
                ),
                None
            )

            if not selected_section:
                abort(403)

    # GENERATE REPORT DATA

    if (
        selected_year
        and selected_term
        and selected_section
        and report_type
    ):

        subjects = get_class_subjects(selected_section)

        if report_type == "three_term_summary":

            if len(terms) != 3:
                abort(
                    400,
                    description=(
                        "The selected academic year must have exactly three terms."
                    )
                )

            students = get_enrolled_students(
                selected_year,
                selected_section,
                selected_year.start_date,
                selected_year.end_date
            )

            term_ids = [term.id for term in terms]

            results = StudentResult.query.filter(
                StudentResult.academic_year_id == selected_year.id,
                StudentResult.class_section_id == selected_section.id,
                StudentResult.term_id.in_(term_ids),
                StudentResult.result_type == "examination_only",
                StudentResult.student_id.in_(
                    [student.id for student in students]
                )
            ).all() if students else []

            result_lookup = {
                (
                    result.student_id,
                    result.class_subject_id,
                    result.term_id
                ): result
                for result in results
            }

            for student in students:

                subject_rows = []
                subject_averages = []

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

                        term_marks.append(
                            Decimal(str(result.examination_mark))
                            if result else None
                        )

                    complete = all(
                        mark is not None
                        for mark in term_marks
                    )

                    if complete:
                        average = (
                            sum(term_marks) / Decimal("3")
                        ).quantize(
                            Decimal("0.01"),
                            rounding=ROUND_HALF_UP
                        )

                        grade, remark = get_grade_and_remark(average)
                        subject_averages.append(average)

                    else:
                        average = None
                        grade = None
                        remark = None

                    subject_rows.append({
                        "subject": class_subject.subject.name,
                        "term_marks": term_marks,
                        "total": average,
                        "grade": grade,
                        "remark": remark,
                        "complete": complete
                    })

                complete = (
                    bool(subjects)
                    and len(subject_averages) == len(subjects)
                )

                total_marks = (
                    sum(subject_averages)
                    if complete else None
                )

                report_rows.append({
                    "student": student,
                    "subjects": subject_rows,
                    "total_marks": total_marks,
                    "position": None,
                    "complete": complete
                })

            attendance_data = calculate_attendance(
                students,
                selected_year,
                selected_section,
                selected_year.start_date,
                selected_year.end_date
            )

        else:

            students = get_enrolled_students(
                selected_year,
                selected_section,
                selected_term.start_date,
                selected_term.end_date
            )

            results = StudentResult.query.filter(
                StudentResult.academic_year_id == selected_year.id,
                StudentResult.term_id == selected_term.id,
                StudentResult.class_section_id == selected_section.id,
                StudentResult.result_type == report_type,
                StudentResult.student_id.in_(
                    [student.id for student in students]
                )
            ).all() if students else []

            result_lookup = {
                (
                    result.student_id,
                    result.class_subject_id
                ): result
                for result in results
            }

            for student in students:

                subject_rows = []
                subject_totals = []

                for class_subject in subjects:

                    result = result_lookup.get(
                        (
                            student.id,
                            class_subject.id
                        )
                    )

                    if result:

                        if report_type == "examination_only":
                            total = Decimal(
                                str(result.examination_mark)
                            )
                        else:
                            total = Decimal(
                                str(result.total_mark)
                            )

                        grade, remark = get_result_grade_and_remark(result)
                        subject_totals.append(total)

                        subject_rows.append({
                            "subject": class_subject.subject.name,
                            "assessment": result.assessment_mark,
                            "examination": result.examination_mark,
                            "total": total,
                            "grade": grade,
                            "remark": remark,
                            "complete": True
                        })

                    else:

                        subject_rows.append({
                            "subject": class_subject.subject.name,
                            "assessment": None,
                            "examination": None,
                            "total": None,
                            "grade": None,
                            "remark": None,
                            "complete": False
                        })

                complete = (
                    bool(subjects)
                    and len(subject_totals) == len(subjects)
                )

                total_marks = (
                    sum(subject_totals)
                    if complete else None
                )

                report_rows.append({
                    "student": student,
                    "subjects": subject_rows,
                    "total_marks": total_marks,
                    "position": None,
                    "complete": complete
                })

            attendance_data = calculate_attendance(
                students,
                selected_year,
                selected_section,
                selected_term.start_date,
                selected_term.end_date
            )

        report_rows = calculate_positions(report_rows)

        attach_attendance(
            report_rows,
            attendance_data
        )

        missing_students = sum(
            1 for row in report_rows
            if not row["complete"]
        )

        summary_ready = True

    return render_template(
        "reports/dashboard.html",
        academic_years=academic_years,
        selected_year=selected_year,
        terms=terms,
        selected_term=selected_term,
        sections=sections,
        selected_section=selected_section,
        report_type=report_type,
        report_rows=report_rows,
        subjects=subjects,
        summary_ready=summary_ready,
        missing_students=missing_students,
        is_administrator=is_administrator()
    )


# INDIVIDUAL STUDENT PRINTABLE REPORT CARD

@reports_bp.route("/student/<int:student_id>", methods=["GET"])
@roles_required("Administrator", "Teacher")
def student_report_card(student_id):

    academic_year_id = request.args.get(
        "academic_year_id",
        type=int
    )

    term_id = request.args.get(
        "term_id",
        type=int
    )

    class_section_id = request.args.get(
        "class_section_id",
        type=int
    )

    report_type = request.args.get("report_type", "")

    allowed_report_types = (
        "examination_only",
        "assessment_examination",
        "three_term_summary"
    )

    if (
        not academic_year_id
        or not term_id
        or not class_section_id
        or report_type not in allowed_report_types
    ):
        abort(400, description="Invalid report selection.")

    # Validate academic year access.
    available_year_ids = {
        year.id for year in get_available_years()
    }

    if academic_year_id not in available_year_ids:
        abort(403)

    academic_year = db.session.get(
        AcademicYear,
        academic_year_id
    )

    if not academic_year:
        abort(404)

    # Validate term.
    terms = Term.query.filter_by(
        academic_year_id=academic_year.id
    ).order_by(
        Term.start_date.asc()
    ).all()

    selected_term = next(
        (term for term in terms if term.id == term_id),
        None
    )

    if not selected_term:
        abort(404)

    # Validate class section access.
    available_sections = get_available_sections(
        academic_year.id
    )

    selected_section = next(
        (
            section for section in available_sections
            if section.id == class_section_id
        ),
        None
    )

    if not selected_section:
        abort(403)

    if report_type == "three_term_summary" and len(terms) != 3:
        abort(
            400,
            description="The academic year must have exactly three terms."
        )

    subjects = get_class_subjects(selected_section)

    # Get all students in the selected reporting period.
    if report_type == "three_term_summary":
        period_start = academic_year.start_date
        period_end = academic_year.end_date
    else:
        period_start = selected_term.start_date
        period_end = selected_term.end_date

    students = get_enrolled_students(
        academic_year,
        selected_section,
        period_start,
        period_end
    )

    student = next(
        (
            item for item in students
            if item.id == student_id
        ),
        None
    )

    if not student:
        abort(404)

    student_ids = [item.id for item in students]

    # Retrieve results for all students so positions
    # are calculated against the entire class section.
    if report_type == "three_term_summary":

        term_ids = [term.id for term in terms]

        results = StudentResult.query.filter(
            StudentResult.academic_year_id == academic_year.id,
            StudentResult.class_section_id == selected_section.id,
            StudentResult.term_id.in_(term_ids),
            StudentResult.result_type == "examination_only",
            StudentResult.student_id.in_(student_ids)
        ).all() if student_ids else []

        result_lookup = {
            (
                result.student_id,
                result.class_subject_id,
                result.term_id
            ): result
            for result in results
        }

    else:

        results = StudentResult.query.filter(
            StudentResult.academic_year_id == academic_year.id,
            StudentResult.term_id == selected_term.id,
            StudentResult.class_section_id == selected_section.id,
            StudentResult.result_type == report_type,
            StudentResult.student_id.in_(student_ids)
        ).all() if student_ids else []

        result_lookup = {
            (
                result.student_id,
                result.class_subject_id
            ): result
            for result in results
        }

    # Build the same report calculations used by the dashboard.
    report_rows = []

    for enrolled_student in students:

        subject_rows = []
        subject_totals = []

        if report_type == "three_term_summary":

            for class_subject in subjects:

                term_marks = []

                for term in terms:
                    result = result_lookup.get(
                        (
                            enrolled_student.id,
                            class_subject.id,
                            term.id
                        )
                    )

                    term_marks.append(
                        Decimal(str(result.examination_mark))
                        if result else None
                    )

                complete_subject = all(
                    mark is not None for mark in term_marks
                )

                if complete_subject:
                    average = (
                        sum(term_marks) / Decimal("3")
                    ).quantize(
                        Decimal("0.01"),
                        rounding=ROUND_HALF_UP
                    )

                    grade, remark = get_grade_and_remark(average)
                    subject_totals.append(average)
                else:
                    average = None
                    grade = None
                    remark = None

                subject_rows.append({
                    "subject": class_subject.subject.name,
                    "term_marks": term_marks,
                    "assessment": None,
                    "examination": None,
                    "total": average,
                    "grade": grade,
                    "remark": remark,
                    "complete": complete_subject
                })

        else:

            for class_subject in subjects:

                result = result_lookup.get(
                    (
                        enrolled_student.id,
                        class_subject.id
                    )
                )

                if result:

                    if report_type == "examination_only":
                        total = Decimal(
                            str(result.examination_mark)
                        )
                    else:
                        total = Decimal(
                            str(result.total_mark)
                        )

                    grade, remark = get_result_grade_and_remark(result)
                    subject_totals.append(total)

                    subject_rows.append({
                        "subject": class_subject.subject.name,
                        "assessment": result.assessment_mark,
                        "examination": result.examination_mark,
                        "total": total,
                        "grade": grade,
                        "remark": remark,
                        "complete": True
                    })

                else:

                    subject_rows.append({
                        "subject": class_subject.subject.name,
                        "assessment": None,
                        "examination": None,
                        "total": None,
                        "grade": None,
                        "remark": None,
                        "complete": False
                    })

        complete = (
            bool(subjects)
            and len(subject_totals) == len(subjects)
        )

        total_marks = (
            sum(subject_totals)
            if complete else None
        )

        report_rows.append({
            "student": enrolled_student,
            "subjects": subject_rows,
            "total_marks": total_marks,
            "position": None,
            "complete": complete
        })

    # Calculate class positions.
    report_rows = calculate_positions(report_rows)

    # Calculate attendance for the reporting period.
    attendance_data = calculate_attendance(
        students,
        academic_year,
        selected_section,
        period_start,
        period_end
    )

    attach_attendance(
        report_rows,
        attendance_data
    )

    # Find the selected student's complete report data.
    report_row = next(
        (
            row for row in report_rows
            if row["student"].id == student.id
        ),
        None
    )

    if not report_row:
        abort(404)

    return render_template(
        "reports/student_report_card.html",
        report=report_row,
        student=student,
        academic_year=academic_year,
        selected_term=selected_term,
        selected_section=selected_section,
        report_type=report_type,
        terms=terms,
        is_administrator=is_administrator()
    )


# BATCH PRINT STUDENT REPORT CARDS

@reports_bp.route("/batch", methods=["GET"])
@roles_required("Administrator", "Teacher")
def batch_report_cards():

    academic_year_id = request.args.get(
        "academic_year_id",
        type=int
    )

    term_id = request.args.get(
        "term_id",
        type=int
    )

    class_section_id = request.args.get(
        "class_section_id",
        type=int
    )

    report_type = request.args.get("report_type", "")

    allowed_report_types = (
        "examination_only",
        "assessment_examination",
        "three_term_summary"
    )

    if (
        not academic_year_id
        or not term_id
        or not class_section_id
        or report_type not in allowed_report_types
    ):
        abort(400, description="Invalid batch report selection.")

    available_year_ids = {
        year.id for year in get_available_years()
    }

    if academic_year_id not in available_year_ids:
        abort(403)

    academic_year = db.session.get(
        AcademicYear,
        academic_year_id
    )

    if not academic_year:
        abort(404)

    terms = Term.query.filter_by(
        academic_year_id=academic_year.id
    ).order_by(
        Term.start_date.asc()
    ).all()

    selected_term = next(
        (term for term in terms if term.id == term_id),
        None
    )

    if not selected_term:
        abort(404)

    available_sections = get_available_sections(
        academic_year.id
    )

    selected_section = next(
        (
            section for section in available_sections
            if section.id == class_section_id
        ),
        None
    )

    if not selected_section:
        abort(403)

    if report_type == "three_term_summary" and len(terms) != 3:
        abort(
            400,
            description="The academic year must have exactly three terms."
        )

    subjects = get_class_subjects(selected_section)

    if report_type == "three_term_summary":
        period_start = academic_year.start_date
        period_end = academic_year.end_date
    else:
        period_start = selected_term.start_date
        period_end = selected_term.end_date

    students = get_enrolled_students(
        academic_year,
        selected_section,
        period_start,
        period_end
    )

    student_ids = [student.id for student in students]

    if report_type == "three_term_summary":

        term_ids = [term.id for term in terms]

        results = StudentResult.query.filter(
            StudentResult.academic_year_id == academic_year.id,
            StudentResult.class_section_id == selected_section.id,
            StudentResult.term_id.in_(term_ids),
            StudentResult.result_type == "examination_only",
            StudentResult.student_id.in_(student_ids)
        ).all() if student_ids else []

        result_lookup = {
            (
                result.student_id,
                result.class_subject_id,
                result.term_id
            ): result
            for result in results
        }

    else:

        results = StudentResult.query.filter(
            StudentResult.academic_year_id == academic_year.id,
            StudentResult.term_id == selected_term.id,
            StudentResult.class_section_id == selected_section.id,
            StudentResult.result_type == report_type,
            StudentResult.student_id.in_(student_ids)
        ).all() if student_ids else []

        result_lookup = {
            (
                result.student_id,
                result.class_subject_id
            ): result
            for result in results
        }

    report_rows = []

    for student in students:

        subject_rows = []
        subject_totals = []

        if report_type == "three_term_summary":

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

                    term_marks.append(
                        Decimal(str(result.examination_mark))
                        if result else None
                    )

                complete_subject = all(
                    mark is not None for mark in term_marks
                )

                if complete_subject:
                    average = (
                        sum(term_marks) / Decimal("3")
                    ).quantize(
                        Decimal("0.01"),
                        rounding=ROUND_HALF_UP
                    )

                    grade, remark = get_grade_and_remark(average)
                    subject_totals.append(average)

                else:
                    average = None
                    grade = None
                    remark = None

                subject_rows.append({
                    "subject": class_subject.subject.name,
                    "term_marks": term_marks,
                    "assessment": None,
                    "examination": None,
                    "total": average,
                    "grade": grade,
                    "remark": remark,
                    "complete": complete_subject
                })

        else:

            for class_subject in subjects:

                result = result_lookup.get(
                    (
                        student.id,
                        class_subject.id
                    )
                )

                if result:

                    if report_type == "examination_only":
                        total = Decimal(
                            str(result.examination_mark)
                        )
                    else:
                        total = Decimal(
                            str(result.total_mark)
                        )

                    grade, remark = get_result_grade_and_remark(result)
                    subject_totals.append(total)

                    subject_rows.append({
                        "subject": class_subject.subject.name,
                        "assessment": result.assessment_mark,
                        "examination": result.examination_mark,
                        "total": total,
                        "grade": grade,
                        "remark": remark,
                        "complete": True
                    })

                else:

                    subject_rows.append({
                        "subject": class_subject.subject.name,
                        "assessment": None,
                        "examination": None,
                        "total": None,
                        "grade": None,
                        "remark": None,
                        "complete": False
                    })

        complete = (
            bool(subjects)
            and len(subject_totals) == len(subjects)
        )

        total_marks = (
            sum(subject_totals)
            if complete else None
        )

        report_rows.append({
            "student": student,
            "subjects": subject_rows,
            "total_marks": total_marks,
            "position": None,
            "complete": complete
        })

    # Calculate positions across the entire selected section.
    report_rows = calculate_positions(report_rows)

    # Calculate attendance for every student.
    attendance_data = calculate_attendance(
        students,
        academic_year,
        selected_section,
        period_start,
        period_end
    )

    attach_attendance(
        report_rows,
        attendance_data
    )

    return render_template(
        "reports/batch_report_cards.html",
        reports=report_rows,
        academic_year=academic_year,
        selected_term=selected_term,
        selected_section=selected_section,
        report_type=report_type,
        terms=terms,
        is_administrator=is_administrator()
    )
