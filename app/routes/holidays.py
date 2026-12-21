
from datetime import datetime

from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
)
from flask_login import login_required, current_user
from flask_wtf import FlaskForm

from app.extensions import db
from app.models.academic_year import AcademicYear
from app.models.school_holiday import SchoolHoliday


holidays_bp = Blueprint(
    "holidays",
    __name__,
    url_prefix="/admin/holidays"
)


class CSRFForm(FlaskForm):
    pass


def administrator_required():
    """Allow access only to Administrators."""
    role = getattr(current_user, "role", None)

    if not role or role.name.strip().lower() != "administrator":
        flash("You do not have permission to access this page.", "danger")
        return False

    return True


def get_academic_years():
    return AcademicYear.query.order_by(
        AcademicYear.start_date.desc()
    ).all()


def parse_holiday_dates():
    """Read and validate holiday dates from the submitted form."""
    name = request.form.get("name", "").strip()
    description = request.form.get("description", "").strip()

    start_date_text = request.form.get("start_date", "")
    end_date_text = request.form.get("end_date", "")
    academic_year_id = request.form.get("academic_year_id", "")

    if not name:
        raise ValueError("Please enter the holiday name.")

    if len(name) > 150:
        raise ValueError("Holiday name must not exceed 150 characters.")

    if not academic_year_id.isdigit():
        raise ValueError("Please select a valid academic year.")

    try:
        start_date = datetime.strptime(
            start_date_text, "%Y-%m-%d"
        ).date()

        end_date = datetime.strptime(
            end_date_text, "%Y-%m-%d"
        ).date()
    except (ValueError, TypeError):
        raise ValueError("Please provide valid holiday dates.")

    if end_date < start_date:
        raise ValueError("The end date cannot be earlier than the start date.")

    academic_year = db.session.get(
        AcademicYear, int(academic_year_id)
    )

    if not academic_year:
        raise ValueError("The selected academic year does not exist.")

    if (
        start_date < academic_year.start_date
        or end_date > academic_year.end_date
    ):
        raise ValueError(
            "Holiday dates must fall within the selected academic year."
        )

    return {
        "name": name,
        "description": description or None,
        "start_date": start_date,
        "end_date": end_date,
        "academic_year_id": academic_year.id,
    }


@holidays_bp.route("/")
@login_required
def index():
    if not administrator_required():
        return redirect(url_for("home.index"))

    holidays = (
        SchoolHoliday.query
        .join(AcademicYear)
        .order_by(SchoolHoliday.start_date.desc())
        .all()
    )

    form = CSRFForm()

    return render_template(
        "holidays/index.html",
        holidays=holidays,
        form=form,
    )


@holidays_bp.route("/create", methods=["GET", "POST"])
@login_required
def create():
    if not administrator_required():
        return redirect(url_for("home.index"))

    form = CSRFForm()
    academic_years = get_academic_years()

    if request.method == "POST":
        try:
            data = parse_holiday_dates()

            holiday = SchoolHoliday(
                **data,
                created_by=current_user.id,
            )

            db.session.add(holiday)
            db.session.commit()

            flash("School holiday added successfully.", "success")
            return redirect(url_for("holidays.index"))

        except ValueError as error:
            flash(str(error), "danger")

        except Exception:
            db.session.rollback()
            flash(
                "An error occurred while adding the holiday. Please try again.",
                "danger",
            )

    return render_template(
        "holidays/form.html",
        form=form,
        academic_years=academic_years,
        holiday=None,
        page_title="Add School Holiday",
    )


@holidays_bp.route("/edit/<int:holiday_id>", methods=["GET", "POST"])
@login_required
def edit(holiday_id):
    if not administrator_required():
        return redirect(url_for("home.index"))

    holiday = db.session.get(SchoolHoliday, holiday_id)

    if not holiday:
        flash("The requested holiday was not found.", "danger")
        return redirect(url_for("holidays.index"))

    form = CSRFForm()
    academic_years = get_academic_years()

    if request.method == "POST":
        try:
            data = parse_holiday_dates()

            holiday.name = data["name"]
            holiday.description = data["description"]
            holiday.start_date = data["start_date"]
            holiday.end_date = data["end_date"]
            holiday.academic_year_id = data["academic_year_id"]

            db.session.commit()

            flash("School holiday updated successfully.", "success")
            return redirect(url_for("holidays.index"))

        except ValueError as error:
            flash(str(error), "danger")

        except Exception:
            db.session.rollback()
            flash(
                "An error occurred while updating the holiday. Please try again.",
                "danger",
            )

    return render_template(
        "holidays/form.html",
        form=form,
        academic_years=academic_years,
        holiday=holiday,
        page_title="Edit School Holiday",
    )


@holidays_bp.route("/delete/<int:holiday_id>", methods=["POST"])
@login_required
def delete(holiday_id):
    if not administrator_required():
        return redirect(url_for("home.index"))

    holiday = db.session.get(SchoolHoliday, holiday_id)

    if not holiday:
        flash("The requested holiday was not found.", "danger")
        return redirect(url_for("holidays.index"))

    try:
        db.session.delete(holiday)
        db.session.commit()

        flash("School holiday deleted successfully.", "success")

    except Exception:
        db.session.rollback()
        flash(
            "An error occurred while deleting the holiday.",
            "danger",
        )

    return redirect(url_for("holidays.index"))
