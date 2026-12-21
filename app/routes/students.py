from flask_login import current_user
import os
import uuid
from datetime import date, datetime

from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    current_app,
    abort
)
from flask_wtf import FlaskForm
from sqlalchemy import or_
from werkzeug.utils import secure_filename
from PIL import Image

from app.extensions import db
from app.models.student import Student
from app.models.guardian import Guardian
from app.models.student_guardian import StudentGuardian
from app.models.student_enrollment import StudentEnrollment
from app.models.academic_year import AcademicYear
from app.models.class_section import ClassSection
from app.models.school_class import SchoolClass
from app.models.teacher import Teacher
from app.models.teacher_class_assignment import TeacherClassAssignment
from app.utils.decorators import roles_required


students_bp = Blueprint(
    "students",
    __name__,
    url_prefix="/admin/students"
)

ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}
MAX_PHOTO_SIZE = 5 * 1024 * 1024


class CSRFForm(FlaskForm):
    pass


def parse_date(value):
    if not value:
        return None

    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def generate_student_id():
    year = date.today().year
    prefix = f"MA-{year}-"

    existing_ids = Student.query.filter(
        Student.student_id.like(f"{prefix}%")
    ).with_entities(Student.student_id).all()

    numbers = []

    for (student_id,) in existing_ids:
        try:
            numbers.append(int(student_id.rsplit("-", 1)[1]))
        except (ValueError, IndexError):
            continue

    next_number = max(numbers, default=0) + 1

    return f"{prefix}{next_number:04d}"


def save_student_photo(upload):
    if not upload or not upload.filename:
        return None, None

    filename = secure_filename(upload.filename)

    if "." not in filename:
        return None, "Invalid photograph filename."

    extension = filename.rsplit(".", 1)[1].lower()

    if extension not in ALLOWED_EXTENSIONS:
        return None, "Only JPG, JPEG, PNG and WEBP photographs are allowed."

    upload.stream.seek(0, os.SEEK_END)
    file_size = upload.stream.tell()
    upload.stream.seek(0)

    if file_size > MAX_PHOTO_SIZE:
        return None, "Photograph must not exceed 5 MB."

    try:
        image = Image.open(upload.stream)
        image.verify()
        upload.stream.seek(0)
    except Exception:
        upload.stream.seek(0)
        return None, "The uploaded file is not a valid image."

    upload_folder = os.path.join(
        current_app.static_folder,
        "uploads",
        "students"
    )

    os.makedirs(upload_folder, exist_ok=True)

    new_filename = f"{uuid.uuid4().hex}.{extension}"
    absolute_path = os.path.join(upload_folder, new_filename)

    upload.save(absolute_path)

    return f"uploads/students/{new_filename}", None


def delete_student_photo(photo_path):
    if not photo_path or not photo_path.startswith("uploads/students/"):
        return

    absolute_path = os.path.join(
        current_app.static_folder,
        photo_path
    )

    if os.path.isfile(absolute_path):
        try:
            os.remove(absolute_path)
        except OSError:
            current_app.logger.warning(
                "Could not remove student photograph: %s",
                absolute_path
            )


def get_active_year():
    return AcademicYear.query.filter_by(is_active=True).first()


def get_active_sections():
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


# TEACHER ACCESS HELPERS

def get_current_teacher():
    return Teacher.query.filter_by(
        user_id=current_user.id,
        status="active"
    ).first()


def get_teacher_active_sections(teacher):
    active_year = get_active_year()

    if not teacher or not active_year:
        return []

    return ClassSection.query.join(
        TeacherClassAssignment,
        TeacherClassAssignment.class_section_id == ClassSection.id
    ).join(
        SchoolClass,
        SchoolClass.id == ClassSection.class_id
    ).filter(
        TeacherClassAssignment.teacher_id == teacher.id,
        TeacherClassAssignment.academic_year_id == active_year.id,
        ClassSection.is_active.is_(True),
        SchoolClass.is_active.is_(True)
    ).order_by(
        SchoolClass.name.asc(),
        ClassSection.name.asc()
    ).all()


def get_teacher_section_ids(teacher, active_year):
    if not teacher or not active_year:
        return []

    assignments = TeacherClassAssignment.query.filter_by(
        teacher_id=teacher.id,
        academic_year_id=active_year.id
    ).all()

    return [
        assignment.class_section_id
        for assignment in assignments
    ]


def get_teacher_student_enrollment(student_id, teacher, active_year):
    if not teacher or not active_year:
        return None

    section_ids = get_teacher_section_ids(teacher, active_year)

    if not section_ids:
        return None

    return StudentEnrollment.query.filter(
        StudentEnrollment.student_id == student_id,
        StudentEnrollment.academic_year_id == active_year.id,
        StudentEnrollment.class_section_id.in_(section_ids),
        StudentEnrollment.status == "active"
    ).first()


def get_teacher_student_or_404(student_id, teacher, active_year):
    student = db.get_or_404(Student, student_id)

    enrollment = get_teacher_student_enrollment(
        student.id,
        teacher,
        active_year
    )

    if not enrollment:
        abort(403)

    return student, enrollment


# ADMINISTRATOR: STUDENT LIST

@students_bp.route("/")
@roles_required("Administrator")
def index():
    search = request.args.get("search", "").strip()
    status = request.args.get("status", "").strip().lower()

    query = Student.query

    if search:
        search_term = f"%{search}%"

        query = query.filter(
            or_(
                Student.student_id.ilike(search_term),
                Student.first_name.ilike(search_term),
                Student.middle_name.ilike(search_term),
                Student.last_name.ilike(search_term)
            )
        )

    if status in {"active", "inactive"}:
        query = query.filter(Student.status == status)

    students = query.order_by(
        Student.created_at.desc()
    ).all()

    return render_template(
        "students/index.html",
        students=students,
        search=search,
        selected_status=status
    )


# ADMINISTRATOR: REGISTER STUDENT

@students_bp.route("/create", methods=["GET", "POST"])
@roles_required("Administrator")
def create():
    form = CSRFForm()
    active_year = get_active_year()
    sections = get_active_sections()

    if not active_year:
        flash(
            "Please activate an academic year before registering students.",
            "warning"
        )
        return redirect(url_for("academic.index"))

    if not sections:
        flash(
            "Please create and activate class sections before registering students.",
            "warning"
        )
        return redirect(url_for("classes.index"))

    if form.validate_on_submit():
        first_name = request.form.get("first_name", "").strip()
        middle_name = request.form.get("middle_name", "").strip()
        last_name = request.form.get("last_name", "").strip()
        gender = request.form.get("gender", "").strip().capitalize()

        date_of_birth = parse_date(
            request.form.get("date_of_birth", "").strip()
        )

        admission_date = parse_date(
            request.form.get("admission_date", "").strip()
        )

        address = request.form.get("address", "").strip()
        medical_information = request.form.get(
            "medical_information", ""
        ).strip()

        section_id = request.form.get("class_section_id", type=int)

        guardian_name = request.form.get(
            "guardian_full_name", ""
        ).strip()

        guardian_relationship = request.form.get(
            "guardian_relationship", ""
        ).strip()

        guardian_phone = request.form.get(
            "guardian_phone", ""
        ).strip()

        guardian_alternative_phone = request.form.get(
            "guardian_alternative_phone", ""
        ).strip()

        guardian_email = request.form.get(
            "guardian_email", ""
        ).strip()

        guardian_address = request.form.get(
            "guardian_address", ""
        ).strip()

        is_emergency_contact = (
            request.form.get("is_emergency_contact") == "on"
        )

        if not all([
            first_name,
            last_name,
            gender,
            admission_date,
            guardian_name,
            guardian_relationship,
            guardian_phone,
            section_id
        ]):
            flash(
                "Please complete all required student, guardian and enrollment fields.",
                "danger"
            )

        elif gender not in {"Male", "Female"}:
            flash("Please select a valid gender.", "danger")

        elif date_of_birth and date_of_birth > date.today():
            flash("Date of birth cannot be in the future.", "danger")

        elif admission_date > date.today():
            flash("Admission date cannot be in the future.", "danger")

        else:
            section = db.session.get(ClassSection, section_id)

            if (
                not section
                or not section.is_active
                or not section.school_class.is_active
            ):
                flash("Please select a valid active class section.", "danger")

            else:
                photo_path, photo_error = save_student_photo(
                    request.files.get("photo")
                )

                if photo_error:
                    flash(photo_error, "danger")

                else:
                    student = Student(
                        student_id=generate_student_id(),
                        first_name=first_name,
                        middle_name=middle_name or None,
                        last_name=last_name,
                        date_of_birth=date_of_birth,
                        gender=gender,
                        address=address or None,
                        photo=photo_path,
                        medical_information=medical_information or None,
                        admission_date=admission_date,
                        status="active"
                    )

                    guardian = Guardian(
                        full_name=guardian_name,
                        relationship=guardian_relationship,
                        phone=guardian_phone,
                        alternative_phone=guardian_alternative_phone or None,
                        email=guardian_email or None,
                        address=guardian_address or None
                    )

                    enrollment = StudentEnrollment(
                        student=student,
                        academic_year=active_year,
                        class_section=section,
                        enrollment_date=admission_date,
                        status="active"
                    )

                    guardian_link = StudentGuardian(
                        student=student,
                        guardian=guardian,
                        is_primary=True,
                        is_emergency_contact=is_emergency_contact
                    )

                    try:
                        db.session.add_all([
                            student,
                            guardian,
                            enrollment,
                            guardian_link
                        ])

                        db.session.commit()

                        flash(
                            f"Student registered successfully. Admission number: {student.student_id}",
                            "success"
                        )

                        return redirect(
                            url_for(
                                "students.detail",
                                student_id=student.id
                            )
                        )

                    except Exception:
                        db.session.rollback()

                        if photo_path:
                            delete_student_photo(photo_path)

                        current_app.logger.exception(
                            "Student registration failed."
                        )

                        flash(
                            "Student registration could not be completed. Please try again.",
                            "danger"
                        )

    return render_template(
        "students/create.html",
        form=form,
        active_year=active_year,
        sections=sections,
        today=date.today().isoformat()
    )


# ADMINISTRATOR: STUDENT DETAILS

@students_bp.route("/<int:student_id>")
@roles_required("Administrator")
def detail(student_id):
    student = db.get_or_404(Student, student_id)

    guardians = StudentGuardian.query.filter_by(
        student_id=student.id
    ).all()

    enrollments = StudentEnrollment.query.filter_by(
        student_id=student.id
    ).order_by(
        StudentEnrollment.created_at.desc()
    ).all()

    return render_template(
        "students/detail.html",
        student=student,
        guardians=guardians,
        enrollments=enrollments,
        form=CSRFForm()
    )


# ADMINISTRATOR: EDIT STUDENT

@students_bp.route("/<int:student_id>/edit", methods=["GET", "POST"])
@roles_required("Administrator")
def edit(student_id):
    student = db.get_or_404(Student, student_id)
    form = CSRFForm()

    if form.validate_on_submit():
        first_name = request.form.get("first_name", "").strip()
        middle_name = request.form.get("middle_name", "").strip()
        last_name = request.form.get("last_name", "").strip()
        gender = request.form.get("gender", "").strip().capitalize()

        date_of_birth = parse_date(
            request.form.get("date_of_birth", "").strip()
        )

        address = request.form.get("address", "").strip()
        medical_information = request.form.get(
            "medical_information", ""
        ).strip()

        if not all([first_name, last_name, gender]):
            flash(
                "First name, last name and gender are required.",
                "danger"
            )

        elif gender not in {"Male", "Female"}:
            flash("Please select a valid gender.", "danger")

        elif date_of_birth and date_of_birth > date.today():
            flash("Date of birth cannot be in the future.", "danger")

        else:
            new_photo_path = None
            uploaded_photo = request.files.get("photo")

            if uploaded_photo and uploaded_photo.filename:
                new_photo_path, photo_error = save_student_photo(
                    uploaded_photo
                )

                if photo_error:
                    flash(photo_error, "danger")

                    return render_template(
                        "students/edit.html",
                        student=student,
                        form=form,
                        today=date.today().isoformat()
                    )

            old_photo_path = student.photo

            student.first_name = first_name
            student.middle_name = middle_name or None
            student.last_name = last_name
            student.date_of_birth = date_of_birth
            student.gender = gender
            student.address = address or None
            student.medical_information = medical_information or None

            if new_photo_path:
                student.photo = new_photo_path

            try:
                db.session.commit()

                if new_photo_path:
                    delete_student_photo(old_photo_path)

                flash(
                    "Student information updated successfully.",
                    "success"
                )

                return redirect(
                    url_for("students.detail", student_id=student.id)
                )

            except Exception:
                db.session.rollback()

                if new_photo_path:
                    delete_student_photo(new_photo_path)

                current_app.logger.exception(
                    "Student update failed."
                )

                flash(
                    "Student information could not be updated.",
                    "danger"
                )

    return render_template(
        "students/edit.html",
        student=student,
        form=form,
        today=date.today().isoformat()
    )


# ADMINISTRATOR: ADD ANOTHER GUARDIAN

@students_bp.route(
    "/<int:student_id>/guardians/add",
    methods=["GET", "POST"]
)
@roles_required("Administrator")
def add_guardian(student_id):
    student = db.get_or_404(Student, student_id)
    form = CSRFForm()

    if form.validate_on_submit():
        full_name = request.form.get("full_name", "").strip()
        relationship = request.form.get("relationship", "").strip()
        phone = request.form.get("phone", "").strip()

        alternative_phone = request.form.get(
            "alternative_phone", ""
        ).strip()

        email = request.form.get("email", "").strip()
        address = request.form.get("address", "").strip()

        is_primary = request.form.get("is_primary") == "on"
        is_emergency_contact = (
            request.form.get("is_emergency_contact") == "on"
        )

        if not all([full_name, relationship, phone]):
            flash(
                "Guardian name, relationship and phone are required.",
                "danger"
            )

        else:
            try:
                guardian = Guardian(
                    full_name=full_name,
                    relationship=relationship,
                    phone=phone,
                    alternative_phone=alternative_phone or None,
                    email=email or None,
                    address=address or None
                )

                if is_primary:
                    StudentGuardian.query.filter_by(
                        student_id=student.id,
                        is_primary=True
                    ).update({"is_primary": False})

                link = StudentGuardian(
                    student=student,
                    guardian=guardian,
                    is_primary=is_primary,
                    is_emergency_contact=is_emergency_contact
                )

                db.session.add_all([guardian, link])
                db.session.commit()

                flash("Guardian added successfully.", "success")

                return redirect(
                    url_for("students.detail", student_id=student.id)
                )

            except Exception:
                db.session.rollback()

                current_app.logger.exception(
                    "Adding student guardian failed."
                )

                flash(
                    "Guardian could not be added. Please try again.",
                    "danger"
                )

    return render_template(
        "students/add_guardian.html",
        student=student,
        form=form
    )


# ADMINISTRATOR: CHANGE STUDENT STATUS

@students_bp.route(
    "/<int:student_id>/toggle-status",
    methods=["POST"]
)
@roles_required("Administrator")
def toggle_status(student_id):
    student = db.get_or_404(Student, student_id)
    form = CSRFForm()

    if form.validate_on_submit():
        if student.status == "active":
            student.status = "inactive"
            message = "Student account deactivated."

        elif student.status == "inactive":
            student.status = "active"
            message = "Student account activated."

        else:
            flash(
                "This student's status cannot be changed using this action.",
                "warning"
            )

            return redirect(
                url_for("students.detail", student_id=student.id)
            )

        db.session.commit()
        flash(message, "success")

    else:
        flash("Invalid request. Please try again.", "danger")

    return redirect(
        url_for("students.detail", student_id=student.id)
    )


# TEACHER: STUDENT LIST

@students_bp.route("/teacher")
@roles_required("Teacher")
def teacher_index():
    teacher = get_current_teacher()
    active_year = get_active_year()

    if not teacher:
        abort(403)

    if not active_year:
        flash("There is no active academic year.", "warning")

        return render_template(
            "students/teacher_index.html",
            students=[],
            sections=[],
            selected_section="",
            search="",
            active_year=None
        )

    sections = get_teacher_active_sections(teacher)
    section_ids = [section.id for section in sections]

    search = request.args.get("search", "").strip()
    selected_section = request.args.get("class_section_id", "").strip()

    query = Student.query.join(
        StudentEnrollment,
        StudentEnrollment.student_id == Student.id
    ).filter(
        StudentEnrollment.academic_year_id == active_year.id,
        StudentEnrollment.class_section_id.in_(section_ids)
        if section_ids else StudentEnrollment.id == -1,
        StudentEnrollment.status == "active"
    )

    if search:
        search_term = f"%{search}%"

        query = query.filter(
            or_(
                Student.student_id.ilike(search_term),
                Student.first_name.ilike(search_term),
                Student.middle_name.ilike(search_term),
                Student.last_name.ilike(search_term)
            )
        )

    if selected_section.isdigit():
        selected_section_id = int(selected_section)

        if selected_section_id in section_ids:
            query = query.filter(
                StudentEnrollment.class_section_id == selected_section_id
            )
        else:
            query = query.filter(StudentEnrollment.id == -1)

    students = query.distinct().order_by(
        Student.first_name.asc(),
        Student.last_name.asc()
    ).all()

    return render_template(
        "students/teacher_index.html",
        students=students,
        sections=sections,
        selected_section=selected_section,
        search=search,
        active_year=active_year
    )


# TEACHER: REGISTER STUDENT

@students_bp.route("/teacher/create", methods=["GET", "POST"])
@roles_required("Teacher")
def teacher_create():
    teacher = get_current_teacher()
    active_year = get_active_year()
    form = CSRFForm()

    if not teacher:
        abort(403)

    sections = get_teacher_active_sections(teacher)

    if not active_year:
        flash("Please activate an academic year first.", "warning")
        return redirect(url_for("students.teacher_index"))

    if not sections:
        flash(
            "You do not have an active class assignment for this academic year.",
            "warning"
        )
        return redirect(url_for("students.teacher_index"))

    if form.validate_on_submit():
        first_name = request.form.get("first_name", "").strip()
        middle_name = request.form.get("middle_name", "").strip()
        last_name = request.form.get("last_name", "").strip()
        gender = request.form.get("gender", "").strip().capitalize()

        date_of_birth = parse_date(
            request.form.get("date_of_birth", "").strip()
        )

        admission_date = parse_date(
            request.form.get("admission_date", "").strip()
        )

        address = request.form.get("address", "").strip()
        medical_information = request.form.get(
            "medical_information", ""
        ).strip()

        section_id = request.form.get("class_section_id", type=int)

        guardian_name = request.form.get(
            "guardian_full_name", ""
        ).strip()

        guardian_relationship = request.form.get(
            "guardian_relationship", ""
        ).strip()

        guardian_phone = request.form.get(
            "guardian_phone", ""
        ).strip()

        guardian_alternative_phone = request.form.get(
            "guardian_alternative_phone", ""
        ).strip()

        guardian_email = request.form.get(
            "guardian_email", ""
        ).strip()

        guardian_address = request.form.get(
            "guardian_address", ""
        ).strip()

        is_emergency_contact = (
            request.form.get("is_emergency_contact") == "on"
        )

        allowed_section_ids = [section.id for section in sections]

        if not all([
            first_name,
            last_name,
            gender,
            admission_date,
            guardian_name,
            guardian_relationship,
            guardian_phone,
            section_id
        ]):
            flash(
                "Please complete all required student, guardian and enrollment fields.",
                "danger"
            )

        elif gender not in {"Male", "Female"}:
            flash("Please select a valid gender.", "danger")

        elif date_of_birth and date_of_birth > date.today():
            flash("Date of birth cannot be in the future.", "danger")

        elif admission_date > date.today():
            flash("Admission date cannot be in the future.", "danger")

        elif section_id not in allowed_section_ids:
            flash(
                "You can only register students into your assigned classes.",
                "danger"
            )

        else:
            section = db.session.get(ClassSection, section_id)

            if not section or not section.is_active:
                flash("The selected class section is unavailable.", "danger")

            else:
                photo_path, photo_error = save_student_photo(
                    request.files.get("photo")
                )

                if photo_error:
                    flash(photo_error, "danger")

                else:
                    student = Student(
                        student_id=generate_student_id(),
                        first_name=first_name,
                        middle_name=middle_name or None,
                        last_name=last_name,
                        date_of_birth=date_of_birth,
                        gender=gender,
                        address=address or None,
                        photo=photo_path,
                        medical_information=medical_information or None,
                        admission_date=admission_date,
                        status="active"
                    )

                    guardian = Guardian(
                        full_name=guardian_name,
                        relationship=guardian_relationship,
                        phone=guardian_phone,
                        alternative_phone=guardian_alternative_phone or None,
                        email=guardian_email or None,
                        address=guardian_address or None
                    )

                    enrollment = StudentEnrollment(
                        student=student,
                        academic_year=active_year,
                        class_section=section,
                        enrollment_date=admission_date,
                        status="active"
                    )

                    guardian_link = StudentGuardian(
                        student=student,
                        guardian=guardian,
                        is_primary=True,
                        is_emergency_contact=is_emergency_contact
                    )

                    try:
                        db.session.add_all([
                            student,
                            guardian,
                            enrollment,
                            guardian_link
                        ])

                        db.session.commit()

                        flash(
                            f"Student registered successfully. Admission number: {student.student_id}",
                            "success"
                        )

                        return redirect(
                            url_for(
                                "students.teacher_detail",
                                student_id=student.id
                            )
                        )

                    except Exception:
                        db.session.rollback()

                        if photo_path:
                            delete_student_photo(photo_path)

                        current_app.logger.exception(
                            "Teacher student registration failed."
                        )

                        flash(
                            "Student registration could not be completed. Please try again.",
                            "danger"
                        )

    return render_template(
        "students/teacher_create.html",
        form=form,
        active_year=active_year,
        sections=sections,
        today=date.today().isoformat()
    )


# TEACHER: STUDENT DETAILS

@students_bp.route("/teacher/<int:student_id>")
@roles_required("Teacher")
def teacher_detail(student_id):
    teacher = get_current_teacher()
    active_year = get_active_year()

    if not teacher:
        abort(403)

    student, enrollment = get_teacher_student_or_404(
        student_id,
        teacher,
        active_year
    )

    guardians = StudentGuardian.query.filter_by(
        student_id=student.id
    ).all()

    enrollments = StudentEnrollment.query.filter_by(
        student_id=student.id
    ).order_by(
        StudentEnrollment.created_at.desc()
    ).all()

    return render_template(
        "students/teacher_detail.html",
        student=student,
        enrollment=enrollment,
        guardians=guardians,
        enrollments=enrollments,
        form=CSRFForm()
    )


# TEACHER: EDIT STUDENT

@students_bp.route(
    "/teacher/<int:student_id>/edit",
    methods=["GET", "POST"]
)
@roles_required("Teacher")
def teacher_edit(student_id):
    teacher = get_current_teacher()
    active_year = get_active_year()

    if not teacher:
        abort(403)

    student, enrollment = get_teacher_student_or_404(
        student_id,
        teacher,
        active_year
    )

    form = CSRFForm()

    if form.validate_on_submit():
        first_name = request.form.get("first_name", "").strip()
        middle_name = request.form.get("middle_name", "").strip()
        last_name = request.form.get("last_name", "").strip()
        gender = request.form.get("gender", "").strip().capitalize()

        date_of_birth = parse_date(
            request.form.get("date_of_birth", "").strip()
        )

        address = request.form.get("address", "").strip()
        medical_information = request.form.get(
            "medical_information", ""
        ).strip()

        if not all([first_name, last_name, gender]):
            flash(
                "First name, last name and gender are required.",
                "danger"
            )

        elif gender not in {"Male", "Female"}:
            flash("Please select a valid gender.", "danger")

        elif date_of_birth and date_of_birth > date.today():
            flash("Date of birth cannot be in the future.", "danger")

        else:
            new_photo_path = None
            uploaded_photo = request.files.get("photo")

            if uploaded_photo and uploaded_photo.filename:
                new_photo_path, photo_error = save_student_photo(
                    uploaded_photo
                )

                if photo_error:
                    flash(photo_error, "danger")

                    return render_template(
                        "students/teacher_edit.html",
                        student=student,
                        enrollment=enrollment,
                        form=form,
                        today=date.today().isoformat()
                    )

            old_photo_path = student.photo

            student.first_name = first_name
            student.middle_name = middle_name or None
            student.last_name = last_name
            student.date_of_birth = date_of_birth
            student.gender = gender
            student.address = address or None
            student.medical_information = medical_information or None

            if new_photo_path:
                student.photo = new_photo_path

            try:
                db.session.commit()

                if new_photo_path:
                    delete_student_photo(old_photo_path)

                flash(
                    "Student information updated successfully.",
                    "success"
                )

                return redirect(
                    url_for(
                        "students.teacher_detail",
                        student_id=student.id
                    )
                )

            except Exception:
                db.session.rollback()

                if new_photo_path:
                    delete_student_photo(new_photo_path)

                current_app.logger.exception(
                    "Teacher student update failed."
                )

                flash(
                    "Student information could not be updated.",
                    "danger"
                )

    return render_template(
        "students/teacher_edit.html",
        student=student,
        enrollment=enrollment,
        form=form,
        today=date.today().isoformat()
    )
