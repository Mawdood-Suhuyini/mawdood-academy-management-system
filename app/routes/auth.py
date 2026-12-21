from urllib.parse import urlparse

from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash
)

from flask_login import login_user, logout_user, current_user, login_required
from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, BooleanField, SubmitField
from wtforms.validators import DataRequired

from sqlalchemy import or_, func

from app.models.user import User


auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


class LoginForm(FlaskForm):
    identifier = StringField(
        "Username or Email",
        validators=[DataRequired()]
    )

    password = PasswordField(
        "Password",
        validators=[DataRequired()]
    )

    remember_me = BooleanField("Remember me")

    submit = SubmitField("Sign In")


def is_safe_redirect_url(target):
    if not target:
        return False

    parsed_url = urlparse(target)

    return (
        not parsed_url.scheme
        and not parsed_url.netloc
        and target.startswith("/")
        and not target.startswith("//")
    )


@auth_bp.route("/login", methods=["GET", "POST"])
def login():

    if current_user.is_authenticated:
        return redirect(url_for("home.index"))

    form = LoginForm()

    if form.validate_on_submit():

        identifier = form.identifier.data.strip().lower()

        user = User.query.filter(
            or_(
                func.lower(User.username) == identifier,
                func.lower(User.email) == identifier
            )
        ).first()

        if user and user.is_active and user.check_password(form.password.data):

            login_user(user, remember=form.remember_me.data)

            flash("Welcome back. You have logged in successfully.", "success")

            next_page = request.args.get("next")

            if is_safe_redirect_url(next_page):
                return redirect(next_page)

            return redirect(url_for("home.index"))

        flash("Invalid login details or inactive account.", "danger")

    return render_template("auth/login.html", form=form)


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():

    logout_user()

    flash("You have been logged out successfully.", "success")

    return redirect(url_for("auth.login"))