
from decimal import Decimal, InvalidOperation

from flask import current_app

from app.models.grade_scale import GradeScale
from sqlalchemy import text
from app.extensions import db


def get_grade_and_remark(mark):
    """
    Return the grade and remark matching a mark
    using the school's active grade scales.
    """
    if mark is None:
        current_app.logger.warning(
            "GRADING DIAGNOSTIC: Received a None mark."
        )
        return None, None

    try:
        score = Decimal(str(mark))

        if not score.is_finite() or score < 0 or score > 100:
            current_app.logger.warning(
                "GRADING DIAGNOSTIC: Invalid score received: %s",
                mark
            )
            return None, None

    except (InvalidOperation, TypeError, ValueError):
        current_app.logger.warning(
            "GRADING DIAGNOSTIC: Could not convert mark: %s",
            mark
        )
        return None, None

    active_scales = GradeScale.query.filter(
        GradeScale.is_active.is_(True)
    ).order_by(
        GradeScale.minimum_score.desc()
    ).all()

    matched_scale = next(
        (
            scale for scale in active_scales
            if scale.minimum_score <= score <= scale.maximum_score
        ),
        None
    )

    current_app.logger.warning(
        "GRADING DIAGNOSTIC: score=%s | active_scales=%s | matched=%s",
        score,
        [
            (
                scale.grade,
                str(scale.minimum_score),
                str(scale.maximum_score)
            )
            for scale in active_scales
        ],
        matched_scale.grade if matched_scale else None
    )

    if matched_scale is None:
        return None, None

    return matched_scale.grade, matched_scale.remark


def get_result_grade_and_remark(result):
    """
    Return the grade and remark for a saved student result.

    Previously saved grades and remarks are preserved so that
    changes to the current grade scales do not alter historical
    report cards.

    Missing values are calculated using the current active
    grade scales as a fallback.
    """
    saved_grade = (result.grade or "").strip()
    saved_remark = (result.remark or "").strip()

    if result.result_type == "examination_only":
        mark = result.examination_mark
    else:
        mark = result.total_mark

    calculated_grade, calculated_remark = get_grade_and_remark(mark)

    grade = saved_grade or calculated_grade
    remark = saved_remark or calculated_remark

    current_app.logger.warning(
        "RESULT GRADING DIAGNOSTIC: result_id=%s | type=%s | "
        "mark=%s | saved_grade=%s | saved_remark=%s | "
        "final_grade=%s | final_remark=%s",
        result.id,
        result.result_type,
        mark,
        bool(saved_grade),
        bool(saved_remark),
        grade,
        remark
    )

    return grade, remark

from decimal import Decimal, InvalidOperation

from flask import current_app
from sqlalchemy import text

from app.extensions import db
from app.models.grade_scale import GradeScale


def get_grade_and_remark(mark):
    """
    Return the grade and remark matching a mark
    using the school's active grade scales.
    """

    if mark is None:
        current_app.logger.warning(
            "GRADING DIAGNOSTIC: Received a None mark."
        )
        return None, None

    try:
        score = Decimal(str(mark))

        if not score.is_finite() or score < 0 or score > 100:
            current_app.logger.warning(
                "GRADING DIAGNOSTIC: Invalid score received: %s",
                mark
            )
            return None, None

    except (InvalidOperation, TypeError, ValueError):
        current_app.logger.warning(
            "GRADING DIAGNOSTIC: Could not convert mark: %s",
            mark
        )
        return None, None

    # Identify the database currently being used by the application.
    database_name = db.session.execute(
        text("SELECT DATABASE()")
    ).scalar_one_or_none()

    # Retrieve all grade scales, including inactive ones.
    all_scales = GradeScale.query.order_by(
        GradeScale.minimum_score.desc()
    ).all()

    # Filter active scales in Python for diagnostic purposes.
    active_scales = [
        scale for scale in all_scales
        if scale.is_active
    ]

    # Log the database name and all available grade scale records.
    current_app.logger.warning(
        "GRADE SCALE DATABASE CHECK: database=%s | total_records=%s | "
        "active_records=%s | all_scales=%s",
        database_name,
        len(all_scales),
        len(active_scales),
        [
            {
                "grade": scale.grade,
                "minimum": str(scale.minimum_score),
                "maximum": str(scale.maximum_score),
                "is_active": scale.is_active
            }
            for scale in all_scales
        ]
    )

    # Find the active grade scale that matches the student's mark.
    matched_scale = next(
        (
            scale for scale in active_scales
            if scale.minimum_score <= score <= scale.maximum_score
        ),
        None
    )

    current_app.logger.warning(
        "GRADING DIAGNOSTIC: score=%s | active_scales=%s | matched=%s",
        score,
        [
            (
                scale.grade,
                str(scale.minimum_score),
                str(scale.maximum_score)
            )
            for scale in active_scales
        ],
        matched_scale.grade if matched_scale else None
    )

    if matched_scale is None:
        return None, None

    return matched_scale.grade, matched_scale.remark


def get_result_grade_and_remark(result):
    """
    Return the grade and remark for a saved student result.

    Previously saved grades and remarks are preserved so that
    changes to the current grade scales do not alter historical
    report cards.

    Missing values are calculated using the current active
    grade scales as a fallback.
    """

    saved_grade = (result.grade or "").strip()
    saved_remark = (result.remark or "").strip()

    if result.result_type == "examination_only":
        mark = result.examination_mark
    else:
        mark = result.total_mark

    calculated_grade, calculated_remark = get_grade_and_remark(mark)

    # Preserve previously saved grades and remarks.
    grade = saved_grade or calculated_grade
    remark = saved_remark or calculated_remark

    current_app.logger.warning(
        "RESULT GRADING DIAGNOSTIC: result_id=%s | type=%s | "
        "mark=%s | saved_grade=%s | saved_remark=%s | "
        "final_grade=%s | final_remark=%s",
        result.id,
        result.result_type,
        mark,
        bool(saved_grade),
        bool(saved_remark),
        grade,
        remark
    )

    return grade, remark
