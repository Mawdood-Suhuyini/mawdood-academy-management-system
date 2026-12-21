
from datetime import date, timedelta

from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
)
from flask_login import current_user
from flask_wtf import FlaskForm
from sqlalchemy import or_

from app.extensions import db
from app.models.academic_year import AcademicYear
from app.models.term import Term
from app.models.school_class import SchoolClass
from app.models.class_section import ClassSection
from app.models.student import Student
from app.models.student_enrollment import StudentEnrollment
from app.models.attendance_record import AttendanceRecord
from app.models.attendance_setting import AttendanceSetting
from app.models.teacher import Teacher
from app.models.teacher_class_assignment import TeacherClassAssignment
from app.utils.decorators import roles_required


attendance_bp = Blueprint(
    "attendance",
    __name__,
    url_prefix="/admin/attendance"
)


class CSRFForm(FlaskForm):
    pass


WEEKDAY_NAMES = {
    0: "Monday",
    1: "Tuesday",
    2: "Wednesday",
    3: "Thursday",
    4: "Friday",
    5: "Saturday",
    6: "Sunday",
}


def get_attendance_setting():
    setting = AttendanceSetting.query.first()

    if not setting:
        setting = AttendanceSetting(
            working_days=[0, 1, 2, 3, 4]
        )
        db.session.add(setting)
        db.session.commit()

    return setting


def get_teacher():
    return Teacher.query.filter_by(
        user_id=current_user.id
    ).first()


def get_available_sections(academic_year_id):
    role = (
        current_user.role.name.strip().casefold()
        if current_user.role else ""
    )

    if role == "administrator":
        return (
            db.session.query(ClassSection)
            .join(SchoolClass)
            .filter(
                ClassSection.is_active.is_(True),
                SchoolClass.is_active.is_(True),
            )
            .order_by(SchoolClass.name, ClassSection.name)
            .all()
        )

    if role == "teacher":
        teacher = get_teacher()

        if not teacher:
            return []

        return (
            db.session.query(ClassSection)
            .join(TeacherClassAssignment)
            .join(SchoolClass)
            .filter(
                TeacherClassAssignment.teacher_id == teacher.id,
                TeacherClassAssignment.academic_year_id == academic_year_id,
                ClassSection.is_active.is_(True),
                SchoolClass.is_active.is_(True),
            )
            .order_by(SchoolClass.name, ClassSection.name)
            .all()
        )

    return []


def teacher_can_access_section(section_id, academic_year_id):
    role = (
        current_user.role.name.strip().casefold()
        if current_user.role else ""
    )

    if role == "administrator":
        return True

    if role != "teacher":
        return False

    teacher = get_teacher()

    if not teacher:
        return False

    return TeacherClassAssignment.query.filter_by(
        teacher_id=teacher.id,
        class_section_id=section_id,
        academic_year_id=academic_year_id,
    ).first() is not None


def get_week_dates(week_start, term, academic_year, working_days):
    """
    Generate the configured school days within the selected week,
    academic year and term.
    """

    dates = []

    for offset in range(7):
        attendance_date = week_start + timedelta(days=offset)

        if attendance_date.weekday() not in working_days:
            continue

        if not (
            academic_year.start_date
            <= attendance_date
            <= academic_year.end_date
        ):
            continue

        if not (
            term.start_date
            <= attendance_date
            <= term.end_date
        ):
            continue

        dates.append(attendance_date)

    return dates


def get_enrolled_students(
    academic_year_id,
    class_section_id,
    week_start,
    week_end,
):
    """
    Find students whose enrollment overlaps the selected week.

    Completed enrollments are also included when their dates overlap
    the selected week, so historical attendance can be accessed.
    """

    return (
        Student.query
        .join(StudentEnrollment)
        .filter(
            StudentEnrollment.academic_year_id == academic_year_id,
            StudentEnrollment.class_section_id == class_section_id,
            StudentEnrollment.enrollment_date <= week_end,
            or_(
                StudentEnrollment.end_date.is_(None),
                StudentEnrollment.end_date >= week_start,
            ),
            Student.status == "active",
        )
        .order_by(
            Student.first_name,
            Student.last_name,
        )
        .all()
    )


def get_selected_records(
    students,
    attendance_dates,
    academic_year_id,
    term_id,
    class_section_id,
):
    student_ids = [student.id for student in students]

    if not student_ids or not attendance_dates:
        return {}

    records = AttendanceRecord.query.filter(
        AttendanceRecord.student_id.in_(student_ids),
        AttendanceRecord.attendance_date.in_(attendance_dates),
    ).all()

    record_map = {}

    for record in records:
        if (
            record.academic_year_id != academic_year_id
            or record.term_id != term_id
            or record.class_section_id != class_section_id
        ):
            raise ValueError(
                "An existing attendance record conflicts with the "
                "selected academic year, term or class section."
            )

        record_map[
            (record.student_id, record.attendance_date)
        ] = record.status

    return record_map


@attendance_bp.route("/", methods=["GET"])
@roles_required("Administrator", "Teacher")
def index():
    form = CSRFForm()

    academic_years = AcademicYear.query.order_by(
        AcademicYear.start_date.desc()
    ).all()

    active_year = AcademicYear.query.filter_by(
        is_active=True
    ).first()

    academic_year_id = request.args.get(
        "academic_year_id",
        type=int,
    )

    if academic_year_id is None and active_year:
        academic_year_id = active_year.id

    selected_year = db.session.get(
        AcademicYear,
        academic_year_id,
    ) if academic_year_id else None

    terms = []
    sections = []

    if selected_year:
        terms = Term.query.filter_by(
            academic_year_id=selected_year.id
        ).order_by(Term.start_date).all()

        sections = get_available_sections(selected_year.id)

    selected_term_id = request.args.get("term_id", type=int)
    selected_section_id = request.args.get(
        "class_section_id",
        type=int,
    )

    selected_term = db.session.get(
        Term,
        selected_term_id,
    ) if selected_term_id else None

    selected_section = db.session.get(
        ClassSection,
        selected_section_id,
    ) if selected_section_id else None

    week_start_value = request.args.get("week_start", "")

    setting = get_attendance_setting()

    attendance_dates = []
    students = []
    attendance_records = {}

    if selected_year and selected_term and selected_section:

        if selected_term.academic_year_id != selected_year.id:
            flash("The selected term does not belong to that academic year.", "danger")

        elif not teacher_can_access_section(
            selected_section.id,
            selected_year.id,
        ):
            flash("You are not assigned to this class section.", "danger")

        elif week_start_value:
            try:
                week_start = date.fromisoformat(week_start_value)

                week_end = week_start + timedelta(days=6)

                attendance_dates = get_week_dates(
                    week_start,
                    selected_term,
                    selected_year,
                    setting.working_days,
                )

                if not attendance_dates:
                    flash(
                        "There are no configured school days within "
                        "this week and the selected term.",
                        "warning",
                    )
                else:
                    students = get_enrolled_students(
                        selected_year.id,
                        selected_section.id,
                        min(attendance_dates),
                        max(attendance_dates),
                    )

                    attendance_records = get_selected_records(
                        students,
                        attendance_dates,
                        selected_year.id,
                        selected_term.id,
                        selected_section.id,
                    )

            except ValueError as error:
                flash(str(error), "danger")

    return render_template(
        "attendance/index.html",
        form=form,
        academic_years=academic_years,
        active_year=active_year,
        selected_year=selected_year,
        terms=terms,
        selected_term=selected_term,
        sections=sections,
        selected_section=selected_section,
        week_start_value=week_start_value,
        attendance_dates=attendance_dates,
        students=students,
        attendance_records=attendance_records,
        working_days=setting.working_days,
        weekday_names=WEEKDAY_NAMES,
    )


@attendance_bp.route("/save", methods=["POST"])
@roles_required("Administrator", "Teacher")
def save():
    form = CSRFForm()

    if not form.validate_on_submit():
        flash("Invalid attendance submission. Please try again.", "danger")
        return redirect(url_for("attendance.index"))

    academic_year_id = request.form.get(
        "academic_year_id",
        type=int,
    )

    term_id = request.form.get("term_id", type=int)

    class_section_id = request.form.get(
        "class_section_id",
        type=int,
    )

    week_start_value = request.form.get("week_start", "")

    academic_year = db.session.get(
        AcademicYear,
        academic_year_id,
    ) if academic_year_id else None

    term = db.session.get(
        Term,
        term_id,
    ) if term_id else None

    section = db.session.get(
        ClassSection,
        class_section_id,
    ) if class_section_id else None

    if not academic_year or not term or not section:
        flash("Please select valid academic information.", "danger")
        return redirect(url_for("attendance.index"))

    if term.academic_year_id != academic_year.id:
        flash("The selected term does not belong to the academic year.", "danger")
        return redirect(url_for("attendance.index"))

    if not teacher_can_access_section(
        section.id,
        academic_year.id,
    ):
        flash("You are not authorized to record attendance for this class.", "danger")
        return redirect(url_for("attendance.index"))

    if not section.is_active or not section.school_class.is_active:
        flash("The selected class section is inactive.", "danger")
        return redirect(url_for("attendance.index"))

    try:
        week_start = date.fromisoformat(week_start_value)
    except (ValueError, TypeError):
        flash("Please select a valid attendance week.", "danger")
        return redirect(url_for("attendance.index"))

    setting = get_attendance_setting()

    attendance_dates = get_week_dates(
        week_start,
        term,
        academic_year,
        setting.working_days,
    )

    if not attendance_dates:
        flash("There are no school days to record for this week.", "warning")
        return redirect(url_for("attendance.index"))

    students = get_enrolled_students(
        academic_year.id,
        section.id,
        min(attendance_dates),
        max(attendance_dates),
    )

    selected_student_ids = request.form.getlist("student_ids")

    expected_ids = {str(student.id) for student in students}

    if set(selected_student_ids) != expected_ids:
        flash(
            "The student list has changed. Please reload the attendance page.",
            "danger",
        )
        return redirect(url_for("attendance.index"))

    if not students:
        flash("There are no enrolled students in this class.", "warning")
        return redirect(url_for("attendance.index"))

    try:
        existing_records = get_selected_records(
            students,
            attendance_dates,
            academic_year.id,
            term.id,
            section.id,
        )

        for student in students:
            for attendance_date in attendance_dates:

                field_name = (
                    f"attendance_{student.id}_"
                    f"{attendance_date.isoformat()}"
                )

                status = request.form.get(field_name)

                if status not in ("present", "absent"):
                    raise ValueError(
                        f"Please select Present or Absent for "
                        f"{student.first_name} {student.last_name} "
                        f"on {attendance_date.strftime('%d %B %Y')}."
                    )

                record = existing_records.get(
                    (student.id, attendance_date)
                )

                if record:
                    record.status = status
                    record.recorded_by = current_user.id

                else:
                    record = AttendanceRecord(
                        student_id=student.id,
                        academic_year_id=academic_year.id,
                        term_id=term.id,
                        class_section_id=section.id,
                        attendance_date=attendance_date,
                        status=status,
                        recorded_by=current_user.id,
                    )

                    db.session.add(record)

        db.session.commit()

        flash(
            f"Attendance saved successfully for {len(students)} students "
            f"across {len(attendance_dates)} school day(s).",
            "success",
        )

    except ValueError as error:
        db.session.rollback()
        flash(str(error), "danger")

    except Exception:
        db.session.rollback()
        flash(
            "An unexpected error occurred. Attendance was not saved.",
            "danger",
        )

    return redirect(
        url_for(
            "attendance.index",
            academic_year_id=academic_year.id,
            term_id=term.id,
            class_section_id=section.id,
            week_start=week_start.isoformat(),
        )
    )


@attendance_bp.route("/settings", methods=["GET", "POST"])
@roles_required("Administrator")
def settings():
    form = CSRFForm()
    setting = get_attendance_setting()

    if request.method == "POST":
        if not form.validate_on_submit():
            flash("Invalid request. Please try again.", "danger")
            return redirect(url_for("attendance.settings"))

        selected_days = request.form.getlist("working_days")

        try:
            working_days = sorted({
                int(day) for day in selected_days
            })

            if not working_days:
                raise ValueError(
                    "Select at least one working day."
                )

            if any(day not in range(7) for day in working_days):
                raise ValueError(
                    "One or more selected working days are invalid."
                )

            setting.working_days = working_days

            db.session.commit()

            flash(
                "Attendance working days updated successfully.",
                "success",
            )

        except ValueError as error:
            db.session.rollback()
            flash(str(error), "danger")

        except Exception:
            db.session.rollback()
            flash(
                "Unable to update attendance settings.",
                "danger",
            )

        return redirect(url_for("attendance.settings"))

    return render_template(
        "attendance/settings.html",
        form=form,
        setting=setting,
        weekday_names=WEEKDAY_NAMES,
    )
