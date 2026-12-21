
from datetime import date

from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
)

from app.extensions import db
from app.models.academic_year import AcademicYear
from app.models.term import Term
from app.utils.decorators import roles_required


academic_bp = Blueprint(
    "academic",
    __name__,
    url_prefix="/admin/academic"
)

TERM_NAMES = ["First Term", "Second Term", "Third Term"]


def parse_date(value):
    """Convert a date input into a Python date object."""
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def valid_period(start_date, end_date):
    return bool(start_date and end_date and start_date <= end_date)


@academic_bp.route("/")
@roles_required("Administrator")
def index():
    academic_years = (
        AcademicYear.query
        .order_by(AcademicYear.start_date.desc())
        .all()
    )

    active_year = AcademicYear.query.filter_by(is_active=True).first()
    active_term = Term.query.filter_by(is_active=True).first()

    return render_template(
        "academic/index.html",
        academic_years=academic_years,
        active_year=active_year,
        active_term=active_term,
    )


@academic_bp.route("/years/create", methods=["GET", "POST"])
@roles_required("Administrator")
def create_year():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        start_date = parse_date(request.form.get("start_date"))
        end_date = parse_date(request.form.get("end_date"))

        if not name:
            flash("Please enter an academic year name.", "danger")

        elif AcademicYear.query.filter_by(name=name).first():
            flash("This academic year already exists.", "danger")

        elif not valid_period(start_date, end_date):
            flash("Please provide valid dates. The end date must not precede the start date.", "danger")

        else:
            academic_year = AcademicYear(
                name=name,
                start_date=start_date,
                end_date=end_date,
                is_active=False,
            )

            db.session.add(academic_year)
            db.session.commit()

            flash("Academic year created successfully.", "success")
            return redirect(url_for("academic.manage_terms", year_id=academic_year.id))

    return render_template("academic/create_year.html")


@academic_bp.route("/years/<int:year_id>/edit", methods=["GET", "POST"])
@roles_required("Administrator")
def edit_year(year_id):
    academic_year = db.get_or_404(AcademicYear, year_id)

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        start_date = parse_date(request.form.get("start_date"))
        end_date = parse_date(request.form.get("end_date"))

        existing_year = AcademicYear.query.filter(
            AcademicYear.name == name,
            AcademicYear.id != year_id
        ).first()

        if not name:
            flash("Please enter an academic year name.", "danger")

        elif existing_year:
            flash("Another academic year already uses this name.", "danger")

        elif not valid_period(start_date, end_date):
            flash("Please provide valid dates. The end date must not precede the start date.", "danger")

        elif any(
            term.start_date < start_date or term.end_date > end_date
            for term in academic_year.terms
        ):
            flash("The academic year dates cannot exclude existing term dates.", "danger")

        else:
            academic_year.name = name
            academic_year.start_date = start_date
            academic_year.end_date = end_date

            db.session.commit()

            flash("Academic year updated successfully.", "success")
            return redirect(url_for("academic.index"))

    return render_template(
        "academic/edit_year.html",
        academic_year=academic_year,
    )


@academic_bp.route("/years/<int:year_id>/terms")
@roles_required("Administrator")
def manage_terms(year_id):
    academic_year = db.get_or_404(AcademicYear, year_id)

    terms = (
        Term.query
        .filter_by(academic_year_id=year_id)
        .order_by(Term.start_date.asc())
        .all()
    )

    existing_names = {term.name for term in terms}
    available_terms = [
        name for name in TERM_NAMES
        if name not in existing_names
    ]

    return render_template(
        "academic/terms.html",
        academic_year=academic_year,
        terms=terms,
        available_terms=available_terms,
    )


@academic_bp.route("/years/<int:year_id>/terms/create", methods=["POST"])
@roles_required("Administrator")
def create_term(year_id):
    academic_year = db.get_or_404(AcademicYear, year_id)

    name = request.form.get("name", "").strip()
    start_date = parse_date(request.form.get("start_date"))
    end_date = parse_date(request.form.get("end_date"))

    if name not in TERM_NAMES:
        flash("Please select a valid term.", "danger")

    elif Term.query.filter_by(
        academic_year_id=year_id,
        name=name
    ).first():
        flash("This term already exists for the selected academic year.", "danger")

    elif not valid_period(start_date, end_date):
        flash("Please provide valid term dates.", "danger")

    elif start_date < academic_year.start_date or end_date > academic_year.end_date:
        flash("Term dates must fall within the academic year dates.", "danger")

    elif any(
        start_date <= term.end_date and end_date >= term.start_date
        for term in academic_year.terms
    ):
        flash("Term dates cannot overlap another term in the same academic year.", "danger")

    else:
        term = Term(
            name=name,
            start_date=start_date,
            end_date=end_date,
            academic_year_id=year_id,
            is_active=False,
        )

        db.session.add(term)
        db.session.commit()

        flash(f"{name} created successfully.", "success")

    return redirect(url_for("academic.manage_terms", year_id=year_id))


@academic_bp.route("/terms/<int:term_id>/edit", methods=["GET", "POST"])
@roles_required("Administrator")
def edit_term(term_id):
    term = db.get_or_404(Term, term_id)
    academic_year = term.academic_year

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        start_date = parse_date(request.form.get("start_date"))
        end_date = parse_date(request.form.get("end_date"))

        existing_term = Term.query.filter(
            Term.academic_year_id == academic_year.id,
            Term.name == name,
            Term.id != term.id
        ).first()

        overlapping_term = any(
            other.id != term.id
            and start_date
            and end_date
            and start_date <= other.end_date
            and end_date >= other.start_date
            for other in academic_year.terms
        )

        if name not in TERM_NAMES:
            flash("Please select a valid term.", "danger")

        elif existing_term:
            flash("This term already exists for the academic year.", "danger")

        elif not valid_period(start_date, end_date):
            flash("Please provide valid term dates.", "danger")

        elif start_date < academic_year.start_date or end_date > academic_year.end_date:
            flash("Term dates must fall within the academic year dates.", "danger")

        elif overlapping_term:
            flash("Term dates cannot overlap another term.", "danger")

        else:
            term.name = name
            term.start_date = start_date
            term.end_date = end_date

            db.session.commit()

            flash("Term updated successfully.", "success")
            return redirect(url_for("academic.manage_terms", year_id=academic_year.id))

    return render_template(
        "academic/edit_term.html",
        term=term,
        academic_year=academic_year,
        term_names=TERM_NAMES,
    )


@academic_bp.route("/years/<int:year_id>/activate", methods=["POST"])
@roles_required("Administrator")
def activate_year(year_id):
    academic_year = db.get_or_404(AcademicYear, year_id)

    years = AcademicYear.query.all()

    for year in years:
        year.is_active = (year.id == academic_year.id)

        if year.id != academic_year.id:
            for term in year.terms:
                term.is_active = False

    db.session.commit()

    flash(
        f"{academic_year.name} is now the active academic year.",
        "success"
    )

    return redirect(url_for("academic.index"))


@academic_bp.route("/years/<int:year_id>/close", methods=["POST"])
@roles_required("Administrator")
def close_year(year_id):
    academic_year = db.get_or_404(AcademicYear, year_id)

    academic_year.is_active = False

    for term in academic_year.terms:
        term.is_active = False

    db.session.commit()

    flash(
        f"{academic_year.name} has been closed.",
        "success"
    )

    return redirect(url_for("academic.index"))


@academic_bp.route("/terms/<int:term_id>/activate", methods=["POST"])
@roles_required("Administrator")
def activate_term(term_id):
    term = db.get_or_404(Term, term_id)

    if not term.academic_year.is_active:
        flash(
            "Activate this term's academic year before activating the term.",
            "warning"
        )
        return redirect(
            url_for("academic.manage_terms", year_id=term.academic_year_id)
        )

    terms = Term.query.all()

    for existing_term in terms:
        existing_term.is_active = (existing_term.id == term.id)

    db.session.commit()

    flash(f"{term.name} is now the active term.", "success")

    return redirect(
        url_for("academic.manage_terms", year_id=term.academic_year_id)
    )


@academic_bp.route("/terms/<int:term_id>/close", methods=["POST"])
@roles_required("Administrator")
def close_term(term_id):
    term = db.get_or_404(Term, term_id)

    term.is_active = False

    db.session.commit()

    flash(f"{term.name} has been closed.", "success")

    return redirect(
        url_for("academic.manage_terms", year_id=term.academic_year_id)
    )
