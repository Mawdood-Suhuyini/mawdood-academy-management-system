
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    abort,
    current_app,
)
from flask_login import login_required, current_user
from flask_wtf import FlaskForm
from sqlalchemy import or_

from app.extensions import db
from app.models.academic_year import AcademicYear
from app.models.term import Term
from app.models.school_class import SchoolClass
from app.models.class_section import ClassSection
from app.models.student import Student
from app.models.student_enrollment import StudentEnrollment
from app.models.teacher import Teacher
from app.models.teacher_class_assignment import TeacherClassAssignment
from app.models.fee_category import FeeCategory
from app.models.fee_structure import FeeStructure
from app.models.student_fee import StudentFee
from app.models.activity_log import ActivityLog


fees_bp = Blueprint(
    "fees",
    __name__,
    url_prefix="/admin/fees"
)


FEE_CATEGORY_NAMES = (
    "Tuition Fees",
    "PTA Dues",
    "Examination Fees",
)


ALLOWED_PAYMENT_STATUSES = {
    "paid",
    "not_paid",
}


class CSRFForm(FlaskForm):
    pass


# ACCESS CONTROL

def get_user_role():
    role = getattr(current_user, "role", None)

    if not role:
        return ""

    return role.name.strip().casefold()


def administrator_required():
    if get_user_role() != "administrator":
        flash(
            "You do not have permission to access this page.",
            "danger"
        )
        return False

    return True


def fee_reports_access_required():
    if get_user_role() not in ("administrator", "headmaster"):
        abort(403)


def get_current_teacher():
    if get_user_role() != "teacher":
        return None

    return Teacher.query.filter_by(
        user_id=current_user.id,
        status="active"
    ).first()


def teacher_required():
    teacher = get_current_teacher()

    if not teacher:
        abort(403)

    return teacher


# FEE CATEGORY MANAGEMENT

def ensure_fee_categories():
    for category_name in FEE_CATEGORY_NAMES:
        category = FeeCategory.query.filter_by(
            name=category_name
        ).first()

        if not category:
            db.session.add(
                FeeCategory(
                    name=category_name,
                    description=f"School {category_name.lower()}",
                    is_active=True,
                )
            )

    db.session.flush()


def get_fee_categories():
    return FeeCategory.query.filter(
        FeeCategory.name.in_(FEE_CATEGORY_NAMES),
        FeeCategory.is_active.is_(True),
    ).order_by(
        FeeCategory.id
    ).all()


# GENERAL HELPERS

def get_academic_years():
    return AcademicYear.query.order_by(
        AcademicYear.start_date.desc()
    ).all()


def get_active_classes():
    return SchoolClass.query.filter_by(
        is_active=True
    ).order_by(
        SchoolClass.name
    ).all()


def get_teacher_academic_years(teacher):
    return (
        AcademicYear.query
        .join(
            TeacherClassAssignment,
            TeacherClassAssignment.academic_year_id
            == AcademicYear.id
        )
        .filter(
            TeacherClassAssignment.teacher_id == teacher.id
        )
        .distinct()
        .order_by(
            AcademicYear.start_date.desc()
        )
        .all()
    )


def get_teacher_sections(teacher, academic_year_id):
    return (
        ClassSection.query
        .join(
            TeacherClassAssignment,
            TeacherClassAssignment.class_section_id
            == ClassSection.id
        )
        .join(SchoolClass)
        .filter(
            TeacherClassAssignment.teacher_id == teacher.id,
            TeacherClassAssignment.academic_year_id
            == academic_year_id,
            ClassSection.is_active.is_(True),
            SchoolClass.is_active.is_(True),
        )
        .order_by(
            SchoolClass.name,
            ClassSection.name
        )
        .all()
    )


def teacher_can_access_section(
    teacher,
    section_id,
    academic_year_id
):
    return TeacherClassAssignment.query.filter_by(
        teacher_id=teacher.id,
        class_section_id=section_id,
        academic_year_id=academic_year_id,
    ).first() is not None


def enrollment_overlaps_term(enrollment, term):
    if enrollment.enrollment_date > term.end_date:
        return False

    if (
        enrollment.end_date
        and enrollment.end_date < term.start_date
    ):
        return False

    return True


# FEE REPORT HELPERS

def get_report_academic_year(year_id=None):
    academic_years = get_academic_years()

    if not academic_years:
        return None, academic_years

    selected_year = None

    if year_id:
        selected_year = db.session.get(
            AcademicYear,
            year_id
        )

    if not selected_year:
        selected_year = AcademicYear.query.filter_by(
            is_active=True
        ).first()

    if not selected_year:
        selected_year = academic_years[0]

    return selected_year, academic_years


def get_report_terms(academic_year):
    if not academic_year:
        return []

    return Term.query.filter_by(
        academic_year_id=academic_year.id
    ).order_by(
        Term.start_date
    ).all()


def get_report_categories():
    return FeeCategory.query.filter(
        FeeCategory.name.in_(FEE_CATEGORY_NAMES)
    ).order_by(
        FeeCategory.id
    ).all()


def get_fee_report_records(
    academic_year,
    term=None,
    class_id=None,
    category_id=None,
):
    if not academic_year:
        return []

    query = (
        db.session.query(
            StudentFee,
            StudentEnrollment
        )
        .join(
            FeeStructure,
            StudentFee.fee_structure_id == FeeStructure.id
        )
        .join(
            Student,
            StudentFee.student_id == Student.id
        )
        .join(
            StudentEnrollment,
            StudentEnrollment.student_id == Student.id
        )
        .join(
            ClassSection,
            StudentEnrollment.class_section_id == ClassSection.id
        )
        .filter(
            FeeStructure.academic_year_id == academic_year.id,
            StudentEnrollment.academic_year_id == academic_year.id,
        )
    )

    if term:
        query = query.filter(
            FeeStructure.term_id == term.id,
            StudentEnrollment.enrollment_date <= term.end_date,
            or_(
                StudentEnrollment.end_date.is_(None),
                StudentEnrollment.end_date >= term.start_date,
            ),
        )

    if class_id:
        query = query.filter(
            FeeStructure.class_id == class_id,
            ClassSection.class_id == class_id,
        )

    if category_id:
        query = query.filter(
            FeeStructure.category_id == category_id
        )

    query = query.order_by(
        Student.last_name,
        Student.first_name,
        StudentFee.id
    )

    raw_records = query.all()

    unique_records = {}

    for student_fee, enrollment in raw_records:
        if student_fee.id not in unique_records:
            unique_records[student_fee.id] = {
                "student_fee": student_fee,
                "enrollment": enrollment,
            }

    return list(unique_records.values())


def build_fee_report_summary(records):
    total_records = len(records)

    paid_records = [
        record for record in records
        if record["student_fee"].payment_status == "paid"
    ]

    unpaid_records = [
        record for record in records
        if record["student_fee"].payment_status == "not_paid"
    ]

    paid_count = len(paid_records)
    unpaid_count = len(unpaid_records)

    paid_percentage = (
        round((paid_count / total_records) * 100, 1)
        if total_records else 0
    )

    unpaid_percentage = (
        round((unpaid_count / total_records) * 100, 1)
        if total_records else 0
    )

    return {
        "total_records": total_records,
        "paid_count": paid_count,
        "unpaid_count": unpaid_count,
        "paid_percentage": paid_percentage,
        "unpaid_percentage": unpaid_percentage,
    }


def build_class_fee_summary(records):
    summaries = {}

    for record in records:
        student_fee = record["student_fee"]
        enrollment = record["enrollment"]
        section = enrollment.class_section
        school_class = section.school_class

        section_id = section.id

        if section_id not in summaries:
            summaries[section_id] = {
                "section": section,
                "school_class": school_class,
                "total": 0,
                "paid": 0,
                "not_paid": 0,
            }

        summary = summaries[section_id]
        summary["total"] += 1

        if student_fee.payment_status == "paid":
            summary["paid"] += 1
        else:
            summary["not_paid"] += 1

    return sorted(
        summaries.values(),
        key=lambda item: (
            item["school_class"].name,
            item["section"].name
        )
    )


def build_category_fee_summary(records):
    summaries = {}

    for record in records:
        student_fee = record["student_fee"]
        category = student_fee.fee_structure.category

        category_id = category.id

        if category_id not in summaries:
            summaries[category_id] = {
                "category": category,
                "total": 0,
                "paid": 0,
                "not_paid": 0,
            }

        summary = summaries[category_id]
        summary["total"] += 1

        if student_fee.payment_status == "paid":
            summary["paid"] += 1
        else:
            summary["not_paid"] += 1

    return sorted(
        summaries.values(),
        key=lambda item: item["category"].id
    )


# FEE STRUCTURE FORM VALIDATION

def parse_fee_structure_form():
    class_id = request.form.get(
        "class_id", ""
    ).strip()

    category_id = request.form.get(
        "category_id", ""
    ).strip()

    academic_year_id = request.form.get(
        "academic_year_id", ""
    ).strip()

    term_id = request.form.get(
        "term_id", ""
    ).strip()

    amount_text = request.form.get(
        "amount", ""
    ).strip()

    if not all(
        value.isdigit()
        for value in (
            class_id,
            category_id,
            academic_year_id,
            term_id,
        )
    ):
        raise ValueError(
            "Please select a valid class, category, "
            "academic year and term."
        )

    school_class = db.session.get(
        SchoolClass,
        int(class_id)
    )

    category = db.session.get(
        FeeCategory,
        int(category_id)
    )

    academic_year = db.session.get(
        AcademicYear,
        int(academic_year_id)
    )

    term = db.session.get(
        Term,
        int(term_id)
    )

    if not school_class or not school_class.is_active:
        raise ValueError(
            "The selected class is unavailable."
        )

    if (
        not category
        or not category.is_active
        or category.name not in FEE_CATEGORY_NAMES
    ):
        raise ValueError(
            "The selected fee category is invalid."
        )

    if not academic_year:
        raise ValueError(
            "The selected academic year does not exist."
        )

    if (
        not term
        or term.academic_year_id != academic_year.id
    ):
        raise ValueError(
            "The selected term does not belong to that academic year."
        )

    try:
        amount = Decimal(amount_text)
    except (InvalidOperation, TypeError):
        raise ValueError(
            "Please enter a valid fee amount."
        )

    if not amount.is_finite() or amount < 0:
        raise ValueError(
            "The fee amount cannot be negative."
        )

    if amount.as_tuple().exponent < -2:
        raise ValueError(
            "Fee amounts can have a maximum of two decimal places."
        )

    amount = amount.quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP
    )

    return {
        "school_class": school_class,
        "category": category,
        "academic_year": academic_year,
        "term": term,
        "amount": amount,
    }


# AUTOMATIC STUDENT FEE ASSIGNMENT

def assign_fee_to_enrolled_students(fee_structure):
    enrollments = (
        StudentEnrollment.query
        .join(StudentEnrollment.student)
        .join(StudentEnrollment.class_section)
        .filter(
            StudentEnrollment.academic_year_id
            == fee_structure.academic_year_id,

            ClassSection.class_id
            == fee_structure.class_id,

            StudentEnrollment.enrollment_date
            <= fee_structure.term.end_date,

            or_(
                StudentEnrollment.end_date.is_(None),
                StudentEnrollment.end_date
                >= fee_structure.term.start_date,
            ),
        )
        .all()
    )

    assigned_count = 0
    processed_student_ids = set()

    for enrollment in enrollments:
        student_id = enrollment.student_id

        if student_id in processed_student_ids:
            continue

        processed_student_ids.add(student_id)

        existing_fee = StudentFee.query.filter_by(
            student_id=student_id,
            fee_structure_id=fee_structure.id,
        ).first()

        if existing_fee:
            continue

        student_fee = StudentFee(
            student_id=student_id,
            fee_structure_id=fee_structure.id,
            amount_charged=fee_structure.amount,
            discount_amount=Decimal("0.00"),
            payment_status="not_paid",
        )

        db.session.add(student_fee)
        assigned_count += 1

    return assigned_count


# ADMINISTRATOR: FEE STRUCTURE DASHBOARD

@fees_bp.route("/")
@login_required
def index():
    if not administrator_required():
        return redirect(url_for("home.index"))

    try:
        ensure_fee_categories()
        db.session.commit()

    except Exception:
        db.session.rollback()

        flash(
            "Unable to load fee categories.",
            "danger"
        )

    fee_structures = (
        FeeStructure.query
        .join(FeeCategory)
        .join(SchoolClass)
        .join(AcademicYear)
        .join(Term)
        .order_by(
            AcademicYear.start_date.desc(),
            Term.start_date.desc(),
            SchoolClass.name,
            FeeCategory.name,
        )
        .all()
    )

    total_student_fees = sum(
        len(fee.student_fees)
        for fee in fee_structures
    )

    return render_template(
        "fees/index.html",
        fee_structures=fee_structures,
        categories=get_fee_categories(),
        total_student_fees=total_student_fees,
        form=CSRFForm(),
    )


# ADMINISTRATOR: FEE REPORTS

@fees_bp.route("/reports")
@login_required
def reports():
    fee_reports_access_required()

    requested_year_id = request.args.get(
        "academic_year_id",
        type=int
    )

    academic_year, academic_years = get_report_academic_year(
        requested_year_id
    )

    if not academic_year:
        return render_template(
            "fees/reports.html",
            academic_years=academic_years,
            academic_year=None,
            terms=[],
            selected_term=None,
            classes=SchoolClass.query.order_by(
                SchoolClass.name
            ).all(),
            selected_class=None,
            categories=get_report_categories(),
            selected_category=None,
            records=[],
            unpaid_records=[],
            summary=build_fee_report_summary([]),
            class_summary=[],
            category_summary=[],
        )

    terms = get_report_terms(academic_year)

    requested_term_id = request.args.get(
        "term_id",
        type=int
    )

    selected_term = None

    if requested_term_id:
        selected_term = next(
            (
                term for term in terms
                if term.id == requested_term_id
            ),
            None
        )

    requested_class_id = request.args.get(
        "class_id",
        type=int
    )

    classes = SchoolClass.query.order_by(
        SchoolClass.name
    ).all()

    selected_class = None

    if requested_class_id:
        selected_class = db.session.get(
            SchoolClass,
            requested_class_id
        )

        if selected_class not in classes:
            selected_class = None

    categories = get_report_categories()

    requested_category_id = request.args.get(
        "category_id",
        type=int
    )

    selected_category = None

    if requested_category_id:
        selected_category = next(
            (
                category for category in categories
                if category.id == requested_category_id
            ),
            None
        )

    records = get_fee_report_records(
        academic_year=academic_year,
        term=selected_term,
        class_id=selected_class.id if selected_class else None,
        category_id=(
            selected_category.id
            if selected_category else None
        ),
    )

    summary = build_fee_report_summary(records)

    unpaid_records = [
        record for record in records
        if record["student_fee"].payment_status == "not_paid"
    ]

    class_summary = build_class_fee_summary(records)

    category_summary = build_category_fee_summary(records)

    return render_template(
        "fees/reports.html",
        academic_years=academic_years,
        academic_year=academic_year,
        terms=terms,
        selected_term=selected_term,
        classes=classes,
        selected_class=selected_class,
        categories=categories,
        selected_category=selected_category,
        records=records,
        unpaid_records=unpaid_records,
        summary=summary,
        class_summary=class_summary,
        category_summary=category_summary,
    )


# ADMINISTRATOR: CREATE FEE STRUCTURE

@fees_bp.route("/create", methods=["GET", "POST"])
@login_required
def create_structure():
    if not administrator_required():
        return redirect(url_for("home.index"))

    form = CSRFForm()

    try:
        ensure_fee_categories()
        db.session.commit()

    except Exception:
        db.session.rollback()

        flash(
            "Unable to prepare fee categories.",
            "danger"
        )

        return redirect(url_for("fees.index"))

    if request.method == "POST":
        try:
            data = parse_fee_structure_form()

            existing = FeeStructure.query.filter_by(
                class_id=data["school_class"].id,
                category_id=data["category"].id,
                academic_year_id=data["academic_year"].id,
                term_id=data["term"].id,
            ).first()

            if existing:
                raise ValueError(
                    "A fee structure already exists for this class, "
                    "category, academic year and term."
                )

            fee_structure = FeeStructure(
                class_id=data["school_class"].id,
                category_id=data["category"].id,
                academic_year_id=data["academic_year"].id,
                term_id=data["term"].id,
                amount=data["amount"],
                is_active=True,
            )

            db.session.add(fee_structure)
            db.session.flush()

            assigned_count = assign_fee_to_enrolled_students(
                fee_structure
            )

            log = ActivityLog(
                user_id=current_user.id,
                action="CREATE",
                module="Fees",
                description=(
                    f"Created {data['category'].name} fee structure "
                    f"for {data['school_class'].name}, "
                    f"{data['academic_year'].name} - "
                    f"{data['term'].name}. "
                    f"Amount: {data['amount']}. "
                    f"Students assigned: {assigned_count}."
                ),
                ip_address=request.remote_addr,
            )

            db.session.add(log)
            db.session.commit()

            flash(
                "Fee structure created successfully. "
                f"{assigned_count} student(s) assigned.",
                "success",
            )

            return redirect(url_for("fees.index"))

        except ValueError as error:
            db.session.rollback()
            flash(str(error), "danger")

        except Exception:
            db.session.rollback()

            flash(
                "An error occurred while creating the fee structure. "
                "Please try again.",
                "danger",
            )

    return render_template(
        "fees/structure_form.html",
        form=form,
        academic_years=get_academic_years(),
        classes=get_active_classes(),
        categories=get_fee_categories(),
        terms=Term.query.order_by(
            Term.start_date.desc()
        ).all(),
        page_title="Create Fee Structure",
    )

@fees_bp.route(
    "/teacher-fee-management",
    methods=["GET"]
)
@login_required
def teacher_manage():
    teacher = teacher_required()

    academic_years = get_teacher_academic_years(teacher)

    academic_year_id = request.args.get(
        "academic_year_id",
        type=int
    )

    academic_year = next(
        (
            year for year in academic_years
            if year.id == academic_year_id
        ),
        None
    )

    sections = []
    selected_section = None
    terms = []
    selected_term = None
    class_fee_structures = {}

    if academic_year:
        sections = get_teacher_sections(
            teacher,
            academic_year.id
        )

        class_section_id = request.args.get(
            "class_section_id",
            type=int
        )

        selected_section = next(
            (
                section for section in sections
                if section.id == class_section_id
            ),
            None
        )

        terms = Term.query.filter_by(
            academic_year_id=academic_year.id
        ).order_by(Term.id).all()

        term_id = request.args.get(
            "term_id",
            type=int
        )

        selected_term = next(
            (
                term for term in terms
                if term.id == term_id
            ),
            None
        )

    categories = get_fee_categories()

    if academic_year and selected_section and selected_term:
        structures = FeeStructure.query.filter_by(
            class_id=selected_section.class_id,
            academic_year_id=academic_year.id,
            term_id=selected_term.id
        ).all()

        class_fee_structures = {
            structure.category_id: structure
            for structure in structures
        }

    return render_template(
        "fees/teacher_manage.html",
        form=CSRFForm(),
        academic_years=academic_years,
        academic_year=academic_year,
        sections=sections,
        selected_section=selected_section,
        terms=terms,
        selected_term=selected_term,
        categories=categories,
        class_fee_structures=class_fee_structures
    )


# TEACHER: CREATE ALL THREE CLASS FEE STRUCTURES

@fees_bp.route(
    "/teacher-create-structures",
    methods=["POST"]
)
@login_required
def teacher_create_structures():
    teacher = teacher_required()
    form = CSRFForm()

    if not form.validate_on_submit():
        flash(
            "Invalid form submission. Please try again.",
            "danger"
        )
        return redirect(url_for("fees.teacher_manage"))

    try:
        academic_year_id = int(
            request.form.get("academic_year_id", "")
        )

        class_section_id = int(
            request.form.get("class_section_id", "")
        )

        term_id = int(
            request.form.get("term_id", "")
        )

    except (TypeError, ValueError):
        flash(
            "Please select a valid academic year, class and term.",
            "danger"
        )
        return redirect(url_for("fees.teacher_manage"))

    teacher_years = get_teacher_academic_years(teacher)

    academic_year = next(
        (
            year for year in teacher_years
            if year.id == academic_year_id
        ),
        None
    )

    if not academic_year:
        abort(403)

    teacher_sections = get_teacher_sections(
        teacher,
        academic_year_id
    )

    selected_section = next(
        (
            section for section in teacher_sections
            if section.id == class_section_id
        ),
        None
    )

    if not selected_section:
        abort(403)

    selected_term = Term.query.filter_by(
        id=term_id,
        academic_year_id=academic_year_id
    ).first()

    if not selected_term:
        flash(
            "The selected term does not belong to this academic year.",
            "danger"
        )

        return redirect(url_for(
            "fees.teacher_manage",
            academic_year_id=academic_year_id,
            class_section_id=class_section_id
        ))

    try:
        ensure_fee_categories()
        db.session.flush()

        categories = get_fee_categories()

        if {
            category.name for category in categories
        } != set(FEE_CATEGORY_NAMES):
            raise ValueError(
                "The three required fee categories must be active "
                "before fee amounts can be configured."
            )

        submitted_amounts = {}

        # Validate all three amounts before saving anything.
        for category in categories:
            raw_amount = request.form.get(
                f"amount_{category.id}",
                ""
            ).strip()

            try:
                amount = Decimal(raw_amount)

            except (InvalidOperation, TypeError, ValueError):
                raise ValueError(
                    f"Enter a valid amount for {category.name}."
                )

            if not amount.is_finite() or amount < 0:
                raise ValueError(
                    f"The amount for {category.name} "
                    "must be zero or greater."
                )

            if amount.as_tuple().exponent < -2:
                raise ValueError(
                    f"The amount for {category.name} "
                    "cannot have more than two decimal places."
                )

            submitted_amounts[category.id] = amount.quantize(
                Decimal("0.01"),
                rounding=ROUND_HALF_UP
            )

        existing_structures = FeeStructure.query.filter_by(
            class_id=selected_section.class_id,
            academic_year_id=academic_year_id,
            term_id=term_id
        ).all()

        existing_by_category = {
            structure.category_id: structure
            for structure in existing_structures
        }

        # Do not silently change an existing fee amount.
        for category in categories:
            existing = existing_by_category.get(category.id)

            if existing:
                existing_amount = Decimal(existing.amount)

                if existing_amount != submitted_amounts[category.id]:
                    raise ValueError(
                        f"{category.name} has already been configured "
                        "for this class and term. Its existing amount "
                        "has not been changed."
                    )

        created_count = 0
        student_fee_count = 0

        for category in categories:
            if category.id in existing_by_category:
                continue

            fee_structure = FeeStructure(
                class_id=selected_section.class_id,
                category_id=category.id,
                academic_year_id=academic_year_id,
                term_id=term_id,
                amount=submitted_amounts[category.id],
                is_active=True
            )

            db.session.add(fee_structure)
            db.session.flush()

            assigned_count = assign_fee_to_enrolled_students(
                fee_structure
            )

            student_fee_count += assigned_count
            created_count += 1

        if created_count:
            log = ActivityLog(
                user_id=current_user.id,
                action="CREATE",
                module="Fees",
                description=(
                    f"Teacher configured fee structures for "
                    f"{selected_section.display_name}, "
                    f"{academic_year.name}, "
                    f"{selected_term.name}. "
                    f"Structures created: {created_count}. "
                    f"Student fee records created: {student_fee_count}."
                ),
                ip_address=request.remote_addr
            )

            db.session.add(log)

        db.session.commit()

        if created_count:
            flash(
                f"{created_count} fee structure(s) saved successfully. "
                f"{student_fee_count} student fee record(s) were created. "
                "The amounts apply to all streams in this class.",
                "success"
            )
        else:
            flash(
                "All three fee structures already exist with these amounts. "
                "No duplicate records were created.",
                "info"
            )

    except ValueError as error:
        db.session.rollback()

        flash(
            str(error),
            "danger"
        )

    except Exception:
        db.session.rollback()

        current_app.logger.exception(
            "Error creating teacher fee structures."
        )

        flash(
            "An error occurred while saving the fee structures. "
            "Please try again.",
            "danger"
        )

    return redirect(url_for(
        "fees.teacher_manage",
        academic_year_id=academic_year_id,
        class_section_id=class_section_id,
        term_id=term_id
    ))

# TEACHER: FEE REGISTER

@fees_bp.route("/teacher-register")
@login_required
def teacher_register():
    teacher = teacher_required()

    academic_years = get_teacher_academic_years(
        teacher
    )

    if not academic_years:
        flash(
            "You do not have any class assignments.",
            "warning"
        )

        return redirect(url_for("home.index"))

    year_id = request.args.get(
        "academic_year_id",
        type=int
    )

    academic_year = next(
        (
            year for year in academic_years
            if year.id == year_id
        ),
        None
    )

    if not academic_year:
        academic_year = next(
            (
                year for year in academic_years
                if year.is_active
            ),
            academic_years[0]
        )

    sections = get_teacher_sections(
        teacher,
        academic_year.id
    )

    section_id = request.args.get(
        "class_section_id",
        type=int
    )

    selected_section = next(
        (
            section for section in sections
            if section.id == section_id
        ),
        None
    )

    terms = Term.query.filter_by(
        academic_year_id=academic_year.id
    ).order_by(
        Term.start_date
    ).all()

    term_id = request.args.get(
        "term_id",
        type=int
    )

    selected_term = next(
        (
            term for term in terms
            if term.id == term_id
        ),
        None
    )

    if not selected_term:
        selected_term = next(
            (
                term for term in terms
                if term.is_active
            ),
            terms[0] if terms else None
        )

    categories = get_fee_categories()

    category_id = request.args.get(
        "category_id",
        type=int
    )

    selected_category = next(
        (
            category for category in categories
            if category.id == category_id
        ),
        None
    )

    fee_structure = None
    student_fees = []
    class_fee_structures = {}

    # Load all configured fee structures for this class,
    # academic year and term.
    if selected_section and selected_term:
        structures = FeeStructure.query.filter_by(
            class_id=selected_section.class_id,
            academic_year_id=academic_year.id,
            term_id=selected_term.id,
            is_active=True
        ).all()

        class_fee_structures = {
            structure.category_id: structure
            for structure in structures
        }


    # Load the selected category's student fee register.
    if (
        selected_section
        and selected_term
        and selected_category
    ):
        fee_structure = class_fee_structures.get(
            selected_category.id
        )

        if fee_structure:
            student_fees = (
                StudentFee.query
                .join(StudentFee.student)
                .join(
                    StudentEnrollment,
                    StudentEnrollment.student_id
                    == StudentFee.student_id
                )
                .filter(
                    StudentFee.fee_structure_id
                    == fee_structure.id,

                    StudentEnrollment.academic_year_id
                    == academic_year.id,

                    StudentEnrollment.class_section_id
                    == selected_section.id,

                    StudentEnrollment.enrollment_date
                    <= selected_term.end_date,

                    or_(
                        StudentEnrollment.end_date.is_(None),
                        StudentEnrollment.end_date
                        >= selected_term.start_date,
                    ),
                )
                .distinct()
                .all()
            )

            student_fees.sort(
                key=lambda fee: (
                    fee.student.last_name or "",
                    fee.student.first_name or ""
                )
            )


    return render_template(
        "fees/teacher_register.html",
        form=CSRFForm(),
        academic_years=academic_years,
        academic_year=academic_year,
        sections=sections,
        selected_section=selected_section,
        terms=terms,
        selected_term=selected_term,
        categories=categories,
        selected_category=selected_category,
        fee_structure=fee_structure,
        student_fees=student_fees,
        class_fee_structures=class_fee_structures,
    )


# TEACHER: UPDATE STUDENT FEE STATUS

@fees_bp.route("/update-status", methods=["POST"])
@login_required
def update_student_status():
    teacher = teacher_required()

    form = CSRFForm()

    if not form.validate_on_submit():
        flash(
            "Your request could not be verified. Please try again.",
            "danger"
        )

        return redirect(url_for("fees.teacher_register"))

    student_fee_id = request.form.get(
        "student_fee_id",
        ""
    ).strip()

    section_id = request.form.get(
        "class_section_id",
        ""
    ).strip()

    year_id = request.form.get(
        "academic_year_id",
        ""
    ).strip()

    term_id = request.form.get(
        "term_id",
        ""
    ).strip()

    category_id = request.form.get(
        "category_id",
        ""
    ).strip()

    new_status = request.form.get(
        "payment_status",
        ""
    ).strip().casefold()

    if not all(
        value.isdigit()
        for value in (
            student_fee_id,
            section_id,
            year_id,
            term_id,
            category_id,
        )
    ):
        abort(400)

    if new_status not in ALLOWED_PAYMENT_STATUSES:
        abort(400)

    section = db.session.get(
        ClassSection,
        int(section_id)
    )

    term = db.session.get(
        Term,
        int(term_id)
    )

    category = db.session.get(
        FeeCategory,
        int(category_id)
    )

    student_fee = db.session.get(
        StudentFee,
        int(student_fee_id)
    )

    if (
        not section
        or not term
        or not category
        or not student_fee
    ):
        abort(404)

    if term.academic_year_id != int(year_id):
        abort(400)

    if not teacher_can_access_section(
        teacher,
        section.id,
        int(year_id)
    ):
        abort(403)

    fee_structure = student_fee.fee_structure

    if (
        fee_structure.class_id != section.class_id
        or fee_structure.academic_year_id != int(year_id)
        or fee_structure.term_id != term.id
        or fee_structure.category_id != category.id
        or not fee_structure.is_active
    ):
        abort(403)

    enrollment = StudentEnrollment.query.filter_by(
        student_id=student_fee.student_id,
        academic_year_id=int(year_id),
        class_section_id=section.id,
    ).filter(
        StudentEnrollment.enrollment_date
        <= term.end_date,
        or_(
            StudentEnrollment.end_date.is_(None),
            StudentEnrollment.end_date >= term.start_date,
        ),
    ).first()

    if not enrollment:
        abort(403)

    old_status = student_fee.payment_status

    if old_status == new_status:
        flash(
            "The student's fee status is already "
            f"{new_status.replace('_', ' ').title()}.",
            "info"
        )

        return redirect(
            url_for(
                "fees.teacher_register",
                academic_year_id=year_id,
                class_section_id=section_id,
                term_id=term_id,
                category_id=category_id,
            )
        )

    try:
        student_fee.payment_status = new_status
        student_fee.status_updated_by = current_user.id
        student_fee.status_updated_at = datetime.utcnow()

        student = student_fee.student

        log = ActivityLog(
            user_id=current_user.id,
            action="UPDATE",
            module="Fees",
            description=(
                f"Changed fee status for "
                f"{student.first_name} {student.last_name} "
                f"from {old_status.replace('_', ' ').title()} "
                f"to {new_status.replace('_', ' ').title()}. "
                f"Category: {category.name}. "
                f"Class section: {section.display_name}. "
                f"Academic year: {term.academic_year.name}. "
                f"Term: {term.name}."
            ),
            ip_address=request.remote_addr,
        )

        db.session.add(log)
        db.session.commit()

        flash(
            f"{student.first_name} {student.last_name}'s "
            f"fee status updated to "
            f"{new_status.replace('_', ' ').title()}.",
            "success",
        )

    except Exception:
        db.session.rollback()

        flash(
            "Unable to update the student's fee status. "
            "Please try again.",
            "danger",
        )

    return redirect(
        url_for(
            "fees.teacher_register",
            academic_year_id=year_id,
            class_section_id=section_id,
            term_id=term_id,
            category_id=category_id,
        )
    )
