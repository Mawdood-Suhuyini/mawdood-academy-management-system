
from datetime import datetime
from sqlalchemy import func, or_

from flask import (
    Blueprint,
    render_template,
    redirect,
    url_for,
    flash,
    request,
    abort
)

from flask_login import current_user

from flask_wtf import FlaskForm
from wtforms import (
    StringField,
    PasswordField,
    SelectField,
    DateField,
    SubmitField
)
from wtforms.validators import (
    DataRequired,
    Email,
    Length,
    Optional,
    EqualTo
)

from werkzeug.security import generate_password_hash

from app.extensions import db
from app.models.user import User
from app.models.role import Role
from app.models.teacher import Teacher
from app.utils.decorators import roles_required


users_bp = Blueprint("users", __name__, url_prefix="/admin/users")


# FORMS

class CreateUserForm(FlaskForm):

    username = StringField(
        "Username",
        validators=[
            DataRequired(),
            Length(min=3, max=50)
        ]
    )

    email = StringField(
        "Email Address",
        validators=[
            DataRequired(),
            Email(),
            Length(max=120)
        ]
    )

    password = PasswordField(
        "Password",
        validators=[
            DataRequired(),
            Length(min=8, max=128)
        ]
    )

    confirm_password = PasswordField(
        "Confirm Password",
        validators=[
            DataRequired(),
            EqualTo("password", message="Passwords must match.")
        ]
    )

    role = SelectField(
        "Account Type",
        choices=[
            ("Teacher", "Teacher"),
            ("Accountant", "Accountant"),
            ("Administrator", "Administrator")
        ],
        validators=[DataRequired()]
    )

    # Teacher profile fields

    employee_id = StringField(
        "Employee ID",
        validators=[Optional(), Length(max=30)]
    )

    full_name = StringField(
        "Full Name",
        validators=[Optional(), Length(max=150)]
    )

    gender = SelectField(
        "Gender",
        choices=[
            ("", "Select Gender"),
            ("Male", "Male"),
            ("Female", "Female")
        ],
        validators=[Optional()]
    )

    phone = StringField(
        "Phone Number",
        validators=[Optional(), Length(max=25)]
    )

    address = StringField(
        "Residential Address",
        validators=[Optional()]
    )

    employment_date = DateField(
        "Employment Date",
        format="%Y-%m-%d",
        validators=[Optional()]
    )

    submit = SubmitField("Create Account")


class EditUserForm(FlaskForm):

    username = StringField(
        "Username",
        validators=[
            DataRequired(),
            Length(min=3, max=50)
        ]
    )

    email = StringField(
        "Email Address",
        validators=[
            DataRequired(),
            Email(),
            Length(max=120)
        ]
    )

    submit = SubmitField("Save Changes")


class ResetPasswordForm(FlaskForm):

    password = PasswordField(
        "New Password",
        validators=[
            DataRequired(),
            Length(min=8, max=128)
        ]
    )

    confirm_password = PasswordField(
        "Confirm New Password",
        validators=[
            DataRequired(),
            EqualTo("password", message="Passwords must match.")
        ]
    )

    submit = SubmitField("Reset Password")


# HELPER FUNCTIONS

def get_role(role_name):

    role = Role.query.filter(
        func.lower(Role.name) == role_name.lower()
    ).first()

    if not role:
        role = Role(
            name=role_name,
            description=f"{role_name} account."
        )

        db.session.add(role)
        db.session.flush()

    return role


def email_already_exists(email, user_id=None):

    query = User.query.filter(
        func.lower(User.email) == email.strip().lower()
    )

    if user_id is not None:
        query = query.filter(User.id != user_id)

    return query.first() is not None


def username_already_exists(username, user_id=None):

    query = User.query.filter(
        func.lower(User.username) == username.strip().lower()
    )

    if user_id is not None:
        query = query.filter(User.id != user_id)

    return query.first() is not None


def is_administrator(user):

    return (
        user.role is not None
        and user.role.name.strip().casefold() == "administrator"
    )


def active_administrator_count():

    return User.query.join(Role).filter(
        User.is_active.is_(True),
        func.lower(Role.name) == "administrator"
    ).count()


# USER LIST

@users_bp.route("/")
@roles_required("Administrator")
def index():

    search = request.args.get("search", "").strip()
    selected_role = request.args.get("role", "").strip()

    query = User.query.join(Role)

    if search:
        search_term = f"%{search}%"

        query = query.filter(
            or_(
                User.username.ilike(search_term),
                User.email.ilike(search_term)
            )
        )

    if selected_role:
        query = query.filter(
            func.lower(Role.name) == selected_role.lower()
        )

    users = query.order_by(User.created_at.desc()).all()

    return render_template(
        "users/index.html",
        users=users,
        search=search,
        selected_role=selected_role
    )


# CREATE USER

@users_bp.route("/create", methods=["GET", "POST"])
@roles_required("Administrator")
def create():

    form = CreateUserForm()

    if form.validate_on_submit():

        username = form.username.data.strip()
        email = form.email.data.strip().lower()
        role_name = form.role.data

        if username_already_exists(username):
            flash("That username is already in use.", "danger")

            return render_template(
                "users/create.html",
                form=form
            )

        if email_already_exists(email):
            flash("That email address is already in use.", "danger")

            return render_template(
                "users/create.html",
                form=form
            )

        # Validate teacher profile information.

        if role_name == "Teacher":

            required_teacher_fields = [
                form.employee_id.data,
                form.full_name.data,
                form.gender.data,
                form.phone.data,
                form.employment_date.data
            ]

            if not all(required_teacher_fields):

                flash(
                    "All required teacher profile fields must be completed.",
                    "danger"
                )

                return render_template(
                    "users/create.html",
                    form=form
                )

            employee_id = form.employee_id.data.strip()

            existing_teacher = Teacher.query.filter(
                func.lower(Teacher.employee_id) == employee_id.lower()
            ).first()

            if existing_teacher:

                flash(
                    "That employee ID is already in use.",
                    "danger"
                )

                return render_template(
                    "users/create.html",
                    form=form
                )

        try:

            role = get_role(role_name)

            user = User(
                username=username,
                email=email,
                role_id=role.id,
                is_active=True
            )

            user.set_password(form.password.data)

            db.session.add(user)
            db.session.flush()

            # Create the linked teacher profile.

            if role_name == "Teacher":

                teacher = Teacher(
                    employee_id=form.employee_id.data.strip(),
                    full_name=form.full_name.data.strip(),
                    gender=form.gender.data,
                    phone=form.phone.data.strip(),
                    email=email,
                    address=(
                        form.address.data.strip()
                        if form.address.data
                        else None
                    ),
                    employment_date=form.employment_date.data,
                    status="active",
                    user_id=user.id
                )

                db.session.add(teacher)

            db.session.commit()

            flash(
                f"{role_name} account created successfully.",
                "success"
            )

            return redirect(url_for("users.index"))

        except Exception:

            db.session.rollback()

            flash(
                "An error occurred while creating the account. Please try again.",
                "danger"
            )

    return render_template(
        "users/create.html",
        form=form
    )


# EDIT USER

@users_bp.route("/<int:user_id>/edit", methods=["GET", "POST"])
@roles_required("Administrator")
def edit(user_id):

    user = db.session.get(User, user_id)

    if not user:
        abort(404)

    form = EditUserForm(obj=user)

    if form.validate_on_submit():

        username = form.username.data.strip()
        email = form.email.data.strip().lower()

        if username_already_exists(username, user.id):

            flash("That username is already in use.", "danger")

            return render_template(
                "users/edit.html",
                form=form,
                user=user
            )

        if email_already_exists(email, user.id):

            flash("That email address is already in use.", "danger")

            return render_template(
                "users/edit.html",
                form=form,
                user=user
            )

        teacher = Teacher.query.filter_by(user_id=user.id).first()

        if teacher:

            existing_teacher_email = Teacher.query.filter(
                func.lower(Teacher.email) == email,
                Teacher.id != teacher.id
            ).first()

            if existing_teacher_email:

                flash(
                    "That email address is already assigned to another teacher.",
                    "danger"
                )

                return render_template(
                    "users/edit.html",
                    form=form,
                    user=user
                )

            teacher.email = email

        user.username = username
        user.email = email

        db.session.commit()

        flash("User account updated successfully.", "success")

        return redirect(url_for("users.index"))

    return render_template(
        "users/edit.html",
        form=form,
        user=user
    )


# ACTIVATE / DEACTIVATE USER

@users_bp.route("/<int:user_id>/toggle-status", methods=["POST"])
@roles_required("Administrator")
def toggle_status(user_id):

    user = db.session.get(User, user_id)

    if not user:
        abort(404)

    if user.id == current_user.id:

        flash(
            "You cannot deactivate or change the status of your own account.",
            "danger"
        )

        return redirect(url_for("users.index"))

    # Protect the last active administrator.

    if user.is_active and is_administrator(user):

        if active_administrator_count() <= 1:

            flash(
                "The last active administrator cannot be deactivated.",
                "danger"
            )

            return redirect(url_for("users.index"))

    user.is_active = not user.is_active

    teacher = Teacher.query.filter_by(user_id=user.id).first()

    if teacher:
        teacher.status = "active" if user.is_active else "inactive"

    db.session.commit()

    status_message = "activated" if user.is_active else "deactivated"

    flash(
        f"User account {status_message} successfully.",
        "success"
    )

    return redirect(url_for("users.index"))


# RESET USER PASSWORD

@users_bp.route("/<int:user_id>/reset-password", methods=["GET", "POST"])
@roles_required("Administrator")
def reset_password(user_id):

    user = db.session.get(User, user_id)

    if not user:
        abort(404)

    form = ResetPasswordForm()

    if form.validate_on_submit():

        user.set_password(form.password.data)

        db.session.commit()

        flash(
            f"Password reset successfully for {user.username}.",
            "success"
        )

        return redirect(url_for("users.index"))

    return render_template(
        "users/reset_password.html",
        form=form,
        user=user
    )
