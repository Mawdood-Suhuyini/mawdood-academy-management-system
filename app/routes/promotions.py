
from datetime import date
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
from sqlalchemy import func
from app.extensions import db
from app.models.academic_year import AcademicYear
from app.models.school_class import SchoolClass
from app.models.class_section import ClassSection
from app.models.student import Student
from app.models.student_enrollment import StudentEnrollment
from app.utils.decorators import roles_required


promotions_bp = Blueprint(
    "promotions",
    __name__,
    url_prefix="/admin/promotions"
)


class CSRFForm(FlaskForm):
    pass


# The normal progression for Mawdood Academy.
CLASS_PROGRESSION = {
    "creche": "Nursery 1",
    "nursery 1": "Nursery 2",
    "nursery 2": "KG 1",
    "kg 1": "KG 2",
    "kg 2": "Basic 1",
    "basic 1": "Basic 2",
    "basic 2": "Basic 3",
    "basic 3": "Basic 4",
    "basic 4": "Basic 5",
    "basic 5": "Basic 6",
    "basic 6": "JHS 1",
    "jhs 1": "JHS 2",
    "jhs 2": "JHS 3",
}


def get_years():
    return AcademicYear.query.order_by(
        AcademicYear.start_date.desc()
    ).all()


def get_active_sections():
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


def get_next_class(current_class_name):
    return CLASS_PROGRESSION.get(
        current_class_name.strip().casefold()
    )


def find_section_for_class(class_name, section_name=None):
    school_class = SchoolClass.query.filter(
        func.lower(SchoolClass.name) == class_name.strip().lower(),
        SchoolClass.is_active.is_(True),
    ).first()

    if not school_class:
        return None, []

    sections = ClassSection.query.filter_by(
        class_id=school_class.id,
        is_active=True,
    ).order_by(ClassSection.name).all()

    suggested_section = None

    if section_name:
        suggested_section = next(
            (
                section for section in sections
                if section.name.strip().casefold()
                == section_name.strip().casefold()
            ),
            None,
        )

    if not suggested_section and sections:
        suggested_section = sections[0]

    return suggested_section, sections


@promotions_bp.route("/", methods=["GET", "POST"])
@roles_required("Administrator")
def index():
    form = CSRFForm()

    academic_years = get_years()
    active_year = AcademicYear.query.filter_by(
        is_active=True
    ).first()

    sections = get_active_sections()

    if request.method == "POST":
        if not form.validate_on_submit():
            flash("Invalid request. Please try again.", "danger")
            return redirect(url_for("promotions.index"))

        source_year_id = request.form.get("source_year_id", type=int)
        target_year_id = request.form.get("target_year_id", type=int)
        source_section_id = request.form.get(
            "source_section_id",
            type=int,
        )

        source_year = db.session.get(AcademicYear, source_year_id)
        target_year = db.session.get(AcademicYear, target_year_id)
        source_section = db.session.get(
            ClassSection,
            source_section_id,
        )

        if not source_year or not target_year or not source_section:
            flash("Please select valid academic years and a class section.", "danger")
            return redirect(url_for("promotions.index"))

        if source_year.id == target_year.id:
            flash("Please select two different academic years.", "danger")
            return redirect(url_for("promotions.index"))

        if not source_section.is_active or not source_section.school_class.is_active:
            flash("The selected class section is inactive.", "danger")
            return redirect(url_for("promotions.index"))

        if target_year.start_date <= source_year.start_date:
            flash("The new academic year must start after the previous academic year.", "danger")
            return redirect(url_for("promotions.index"))

        enrollments = (
            StudentEnrollment.query
            .join(Student)
            .filter(
                StudentEnrollment.academic_year_id == source_year.id,
                StudentEnrollment.class_section_id == source_section.id,
                StudentEnrollment.status == "active",
                Student.status == "active",
            )
            .order_by(Student.first_name, Student.last_name)
            .all()
        )

        if not enrollments:
            flash("There are no active students enrolled in the selected section.", "warning")
            return redirect(url_for("promotions.index"))

        current_class = source_section.school_class
        next_class_name = get_next_class(current_class.name)

        if next_class_name:
            suggested_section, target_sections = find_section_for_class(
                next_class_name,
                source_section.name,
            )

            if not target_sections:
                flash(
                    f"No active sections have been created for {next_class_name}. "
                    "Please create the sections before promoting these students.",
                    "warning",
                )
                return redirect(url_for("promotions.index"))
        else:
            suggested_section = None
            target_sections = []

        return render_template(
            "promotions/preview.html",
            form=form,
            source_year=source_year,
            target_year=target_year,
            source_section=source_section,
            enrollments=enrollments,
            next_class_name=next_class_name,
            suggested_section=suggested_section,
            target_sections=target_sections,
            today=date.today(),
        )

    return render_template(
        "promotions/index.html",
        form=form,
        academic_years=academic_years,
        active_year=active_year,
        sections=sections,
    )


@promotions_bp.route("/confirm", methods=["POST"])
@roles_required("Administrator")
def confirm():
    form = CSRFForm()

    if not form.validate_on_submit():
        flash("Invalid request. Please try again.", "danger")
        return redirect(url_for("promotions.index"))

    source_year_id = request.form.get("source_year_id", type=int)
    target_year_id = request.form.get("target_year_id", type=int)
    source_section_id = request.form.get(
        "source_section_id",
        type=int,
    )

    source_year = db.session.get(AcademicYear, source_year_id)
    target_year = db.session.get(AcademicYear, target_year_id)
    source_section = db.session.get(
        ClassSection,
        source_section_id,
    )

    if not source_year or not target_year or not source_section:
        flash("The selected academic year or class section is invalid.", "danger")
        return redirect(url_for("promotions.index"))

    if source_year.id == target_year.id:
        flash("The previous and new academic years cannot be the same.", "danger")
        return redirect(url_for("promotions.index"))

    if target_year.start_date <= source_year.start_date:
        flash("The new academic year must start after the previous academic year.", "danger")
        return redirect(url_for("promotions.index"))

    if not source_section.is_active or not source_section.school_class.is_active:
        flash("The selected class section is inactive.", "danger")
        return redirect(url_for("promotions.index"))

    current_class = source_section.school_class
    next_class_name = get_next_class(current_class.name)

    enrollment_ids = request.form.getlist("enrollment_ids")

    if not enrollment_ids:
        flash("No students were selected for promotion.", "warning")
        return redirect(url_for("promotions.index"))

    processed_count = 0
    graduated_count = 0

    try:
        for enrollment_id in enrollment_ids:
            enrollment = StudentEnrollment.query.filter_by(
                id=int(enrollment_id),
                academic_year_id=source_year.id,
                class_section_id=source_section.id,
                status="active",
            ).with_for_update().first()

            if not enrollment:
                continue

            student = enrollment.student

            if not student or student.status != "active":
                continue

            # JHS 3 students are handled as graduates.
            if not next_class_name:
                graduate_choice = request.form.get(
                    f"destination_{enrollment.id}"
                )

                if graduate_choice != "graduated":
                    continue

                existing_enrollment = StudentEnrollment.query.filter_by(
                    student_id=student.id,
                    academic_year_id=target_year.id,
                    status="active",
                ).first()

                if existing_enrollment:
                    raise ValueError(
                        f"{student.first_name} {student.last_name} "
                        "already has an active enrollment in the new academic year."
                    )

                enrollment.end_date = source_year.end_date
                enrollment.status = "completed"
                student.status = "graduated"

                graduated_count += 1
                continue

            target_section_id = request.form.get(
                f"destination_{enrollment.id}",
                type=int,
            )

            target_section = db.session.get(
                ClassSection,
                target_section_id,
            )

            if (
                not target_section
                or not target_section.is_active
                or not target_section.school_class.is_active
                or target_section.school_class.name.strip().casefold()
                != next_class_name.casefold()
            ):
                raise ValueError(
                    f"Invalid destination selected for "
                    f"{student.first_name} {student.last_name}."
                )

            existing_enrollment = StudentEnrollment.query.filter_by(
                student_id=student.id,
                academic_year_id=target_year.id,
                status="active",
            ).first()

            if existing_enrollment:
                raise ValueError(
                    f"{student.first_name} {student.last_name} "
                    "already has an active enrollment in the new academic year."
                )

            enrollment.end_date = source_year.end_date
            enrollment.status = "completed"

            new_enrollment = StudentEnrollment(
                student_id=student.id,
                academic_year_id=target_year.id,
                class_section_id=target_section.id,
                enrollment_date=target_year.start_date,
                status="active",
            )

            db.session.add(new_enrollment)
            processed_count += 1

        if processed_count == 0 and graduated_count == 0:
            db.session.rollback()
            flash("No student records were changed. Please review your selections.", "warning")
            return redirect(url_for("promotions.index"))

        db.session.commit()

        flash(
            f"Promotion completed successfully. "
            f"{processed_count} student(s) promoted and "
            f"{graduated_count} student(s) graduated.",
            "success",
        )

    except (ValueError, TypeError) as error:
        db.session.rollback()
        flash(str(error), "danger")

    except Exception:
        db.session.rollback()
        current_user  # Keep the authenticated request context intact.
        flash(
            "An unexpected error occurred. No promotion changes were saved.",
            "danger",
        )

    return redirect(url_for("promotions.index"))
