
from decimal import Decimal

from flask import Blueprint, render_template, request
from flask_login import login_required, current_user
from sqlalchemy import func

from app.extensions import db

from app.models.teacher import Teacher
from app.models.teacher_class_assignment import TeacherClassAssignment
from app.models.class_section import ClassSection
from app.models.school_class import SchoolClass
from app.models.academic_year import AcademicYear
from app.models.term import Term
from app.models.student import Student
from app.models.student_enrollment import StudentEnrollment
from app.models.fee_category import FeeCategory
from app.models.fee_structure import FeeStructure
from app.models.student_fee import StudentFee
from app.models.student_result import StudentResult
from app.models.grade_scale import GradeScale


home_bp = Blueprint("home", __name__)


def get_selected_academic_year():
    academic_years = (
        AcademicYear.query
        .order_by(AcademicYear.start_date.desc())
        .all()
    )

    if not academic_years:
        return None, academic_years

    selected_id = request.args.get("academic_year", type=int)

    selected_year = None

    if selected_id:
        selected_year = next(
            (year for year in academic_years if year.id == selected_id),
            None
        )

    if selected_year is None:
        selected_year = next(
            (year for year in academic_years if year.is_active),
            academic_years[0]
        )

    return selected_year, academic_years


def get_selected_term(academic_year):
    if not academic_year:
        return None, []

    terms = (
        Term.query
        .filter_by(academic_year_id=academic_year.id)
        .order_by(Term.start_date.asc())
        .all()
    )

    if not terms:
        return None, terms

    selected_id = request.args.get("term", type=int)

    selected_term = None

    if selected_id:
        selected_term = next(
            (term for term in terms if term.id == selected_id),
            None
        )

    if selected_term is None:
        selected_term = next(
            (term for term in terms if term.is_active),
            terms[0]
        )

    return selected_term, terms


def get_dashboard_population(academic_year, term):
    if not academic_year:
        return {
            "total": 0,
            "male": 0,
            "female": 0,
            "other": 0
        }, []

    start_date = term.start_date if term else academic_year.start_date
    end_date = term.end_date if term else academic_year.end_date

    enrollments = (
        StudentEnrollment.query
        .join(Student, StudentEnrollment.student_id == Student.id)
        .join(
            ClassSection,
            StudentEnrollment.class_section_id == ClassSection.id
        )
        .filter(
            StudentEnrollment.academic_year_id == academic_year.id,
            StudentEnrollment.enrollment_date <= end_date,
            db.or_(
                StudentEnrollment.end_date.is_(None),
                StudentEnrollment.end_date >= start_date
            )
        )
        .order_by(
            StudentEnrollment.enrollment_date.desc(),
            StudentEnrollment.id.desc()
        )
        .all()
    )

    latest_enrollments = {}
    class_counts = {}

    gender_counts = {
        "male": 0,
        "female": 0,
        "other": 0
    }

    for enrollment in enrollments:
        student = enrollment.student

        if student.id in latest_enrollments:
            continue

        latest_enrollments[student.id] = enrollment

        gender = (student.gender or "").strip().lower()

        if gender == "male":
            gender_counts["male"] += 1
        elif gender == "female":
            gender_counts["female"] += 1
        else:
            gender_counts["other"] += 1

        section = enrollment.class_section
        class_name = section.display_name

        if class_name not in class_counts:
            class_counts[class_name] = 0

        class_counts[class_name] += 1

    population = {
        "total": len(latest_enrollments),
        "male": gender_counts["male"],
        "female": gender_counts["female"],
        "other": gender_counts["other"]
    }

    class_population = [
        {
            "name": name,
            "total": total
        }
        for name, total in sorted(class_counts.items())
    ]

    return population, class_population


def get_dashboard_fee_statistics(academic_year, term):
    summary = {
        "paid": 0.0,
        "outstanding": 0.0,
        "total": 0.0,
        "paid_count": 0,
        "unpaid_count": 0
    }

    category_totals = {}

    if not academic_year:
        return summary, []

    query = (
        StudentFee.query
        .join(
            FeeStructure,
            StudentFee.fee_structure_id == FeeStructure.id
        )
        .join(
            FeeCategory,
            FeeStructure.category_id == FeeCategory.id
        )
        .filter(
            FeeStructure.academic_year_id == academic_year.id
        )
    )

    if term:
        query = query.filter(FeeStructure.term_id == term.id)

    fee_records = query.all()

    for record in fee_records:
        net_amount = (
            Decimal(record.amount_charged or 0)
            - Decimal(record.discount_amount or 0)
        )

        amount = float(net_amount)

        category_name = record.fee_structure.category.name

        if category_name not in category_totals:
            category_totals[category_name] = {
                "name": category_name,
                "paid": 0.0,
                "outstanding": 0.0,
                "total": 0.0
            }

        category = category_totals[category_name]

        category["total"] += amount
        summary["total"] += amount

        if record.payment_status == "paid":
            summary["paid"] += amount
            summary["paid_count"] += 1
            category["paid"] += amount

        else:
            summary["outstanding"] += amount
            summary["unpaid_count"] += 1
            category["outstanding"] += amount

    category_summary = sorted(
        category_totals.values(),
        key=lambda item: item["name"]
    )

    return summary, category_summary


def get_dashboard_academic_statistics(academic_year, term):
    result_types = [
        "examination_only",
        "assessment_examination"
    ]

    academic_performance = {}
    class_performance = {}

    for result_type in result_types:
        academic_performance[result_type] = {
            "average": 0.0,
            "count": 0,
            "grades": []
        }

        class_performance[result_type] = []

    if not academic_year:
        return academic_performance, class_performance

    grade_scales = (
        GradeScale.query
        .filter_by(is_active=True)
        .order_by(GradeScale.minimum_score.desc())
        .all()
    )

    query = StudentResult.query.filter(
        StudentResult.academic_year_id == academic_year.id,
        StudentResult.is_published.is_(True),
        StudentResult.result_type.in_(result_types)
    )

    if term:
        query = query.filter(StudentResult.term_id == term.id)

    results = query.all()

    for result_type in result_types:
        selected_results = [
            result for result in results
            if result.result_type == result_type
        ]

        if not selected_results:
            continue

        total_marks = [
            float(result.total_mark or 0)
            for result in selected_results
        ]

        overall_average = sum(total_marks) / len(total_marks)

        grade_counts = {
            scale.grade: 0
            for scale in grade_scales
        }

        class_groups = {}

        for result in selected_results:
            grade = result.grade

            if grade in grade_counts:
                grade_counts[grade] += 1

            section = result.class_section

            class_name = (
                section.display_name
                if section else "Unassigned"
            )

            if class_name not in class_groups:
                class_groups[class_name] = []

            class_groups[class_name].append(
                float(result.total_mark or 0)
            )

        academic_performance[result_type] = {
            "average": round(overall_average, 2),
            "count": len(selected_results),
            "grades": [
                {
                    "grade": scale.grade,
                    "remark": scale.remark,
                    "count": grade_counts[scale.grade]
                }
                for scale in grade_scales
            ]
        }

        class_performance[result_type] = [
            {
                "name": class_name,
                "average": round(sum(marks) / len(marks), 2),
                "count": len(marks)
            }
            for class_name, marks in sorted(class_groups.items())
        ]

    return academic_performance, class_performance


@home_bp.route("/")
@login_required
def index():

    role_name = (
        current_user.role.name.lower().strip()
        if current_user.role else ""
    )

    is_admin = role_name in ("administrator", "headmaster")
    has_bece_access = is_admin

    dashboard_data = None

    if role_name == "teacher":

        teacher = Teacher.query.filter_by(
            user_id=current_user.id,
            status="active"
        ).first()

        if teacher:
            jhs3_assignment = (
                TeacherClassAssignment.query
                .join(
                    ClassSection,
                    TeacherClassAssignment.class_section_id == ClassSection.id
                )
                .join(
                    SchoolClass,
                    ClassSection.class_id == SchoolClass.id
                )
                .join(
                    AcademicYear,
                    TeacherClassAssignment.academic_year_id == AcademicYear.id
                )
                .filter(
                    TeacherClassAssignment.teacher_id == teacher.id,
                    AcademicYear.is_active.is_(True),
                    SchoolClass.name.ilike("JHS 3"),
                    ClassSection.is_active.is_(True)
                )
                .first()
            )

            has_bece_access = jhs3_assignment is not None

    if is_admin:

        selected_year, academic_years = (
            get_selected_academic_year()
        )

        selected_term, terms = get_selected_term(selected_year)

        population, class_population = (
            get_dashboard_population(
                selected_year,
                selected_term
            )
        )

        fee_summary, fee_category_summary = (
            get_dashboard_fee_statistics(
                selected_year,
                selected_term
            )
        )

        academic_performance, class_performance = (
            get_dashboard_academic_statistics(
                selected_year,
                selected_term
            )
        )

        dashboard_data = {
            "academic_years": academic_years,
            "terms": terms,
            "selected_year": selected_year,
            "selected_term": selected_term,

            "population": population,
            "class_population": class_population,

            "total_teachers": Teacher.query.filter_by(
                status="active"
            ).count(),

            "total_classes": SchoolClass.query.filter_by(
                is_active=True
            ).count(),

            "total_sections": ClassSection.query.filter_by(
                is_active=True
            ).count(),

            "fee_summary": fee_summary,
            "fee_category_summary": fee_category_summary,

            "academic_performance": academic_performance,
            "class_performance": class_performance
        }

    return render_template(
        "dashboard/index.html",
        user=current_user,
        has_bece_access=has_bece_access,
        dashboard_data=dashboard_data
    )
