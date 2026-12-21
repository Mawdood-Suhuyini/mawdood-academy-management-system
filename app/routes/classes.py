
from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_wtf import FlaskForm
from sqlalchemy import func

from app.extensions import db
from app.models.school_class import SchoolClass
from app.models.class_section import (
    ClassSection,
    DEFAULT_SECTION_NAME
)
from app.utils.decorators import roles_required


classes_bp = Blueprint(
    "classes",
    __name__,
    url_prefix="/admin/classes"
)


class CSRFForm(FlaskForm):
    pass


@classes_bp.route("/")
@roles_required("Administrator")
def index():
    school_classes = SchoolClass.query.order_by(
        SchoolClass.name.asc()
    ).all()

    return render_template(
        "classes/index.html",
        school_classes=school_classes,
        form=CSRFForm(),
        default_section_name=DEFAULT_SECTION_NAME
    )


@classes_bp.route("/create", methods=["GET", "POST"])
@roles_required("Administrator")
def create():
    form = CSRFForm()

    if form.validate_on_submit():
        name = request.form.get("name", "").strip()
        description = request.form.get("description", "").strip()
        organisation_type = request.form.get(
            "organisation_type",
            "multiple"
        ).strip().lower()

        if not name:
            flash("Please enter a class name.", "danger")
            return render_template("classes/create.html", form=form)

        if len(name) > 50:
            flash("The class name cannot exceed 50 characters.", "danger")
            return render_template("classes/create.html", form=form)

        if organisation_type not in ("single", "multiple"):
            flash("Please select a valid class organisation type.", "danger")
            return render_template("classes/create.html", form=form)

        existing_class = SchoolClass.query.filter(
            func.lower(SchoolClass.name) == name.lower()
        ).first()

        if existing_class:
            flash("A class with this name already exists.", "danger")
            return render_template("classes/create.html", form=form)

        has_sections = organisation_type == "multiple"

        school_class = SchoolClass(
            name=name,
            description=description or None,
            has_sections=has_sections
        )

        db.session.add(school_class)
        db.session.flush()

        if not has_sections:
            default_section = ClassSection(
                name=DEFAULT_SECTION_NAME,
                class_id=school_class.id,
                is_active=True
            )
            db.session.add(default_section)

        db.session.commit()

        if has_sections:
            flash(
                "Class created successfully. You can now add sections.",
                "success"
            )
        else:
            flash("Single-group class created successfully.", "success")

        return redirect(url_for("classes.index"))

    return render_template("classes/create.html", form=form)


@classes_bp.route("/<int:class_id>/edit", methods=["GET", "POST"])
@roles_required("Administrator")
def edit(class_id):
    school_class = db.get_or_404(SchoolClass, class_id)
    form = CSRFForm()

    if form.validate_on_submit():
        name = request.form.get("name", "").strip()
        description = request.form.get("description", "").strip()

        if not name:
            flash("Please enter a class name.", "danger")
            return render_template(
                "classes/edit.html",
                school_class=school_class,
                form=form
            )

        if len(name) > 50:
            flash("The class name cannot exceed 50 characters.", "danger")
            return render_template(
                "classes/edit.html",
                school_class=school_class,
                form=form
            )

        existing_class = SchoolClass.query.filter(
            func.lower(SchoolClass.name) == name.lower(),
            SchoolClass.id != school_class.id
        ).first()

        if existing_class:
            flash("Another class already uses this name.", "danger")
            return render_template(
                "classes/edit.html",
                school_class=school_class,
                form=form
            )

        school_class.name = name
        school_class.description = description or None

        db.session.commit()

        flash("Class updated successfully.", "success")
        return redirect(url_for("classes.index"))

    return render_template(
        "classes/edit.html",
        school_class=school_class,
        form=form
    )


@classes_bp.route("/<int:class_id>/toggle", methods=["POST"])
@roles_required("Administrator")
def toggle_status(class_id):
    school_class = db.get_or_404(SchoolClass, class_id)
    form = CSRFForm()

    if form.validate_on_submit():
        school_class.is_active = not school_class.is_active
        db.session.commit()

        status = "activated" if school_class.is_active else "deactivated"

        flash(
            f"{school_class.name} has been {status}.",
            "success"
        )
    else:
        flash("Invalid request. Please try again.", "danger")

    return redirect(url_for("classes.index"))


@classes_bp.route("/<int:class_id>/sections")
@roles_required("Administrator")
def sections(class_id):
    school_class = db.get_or_404(SchoolClass, class_id)

    if not school_class.has_sections:
        flash(
            "This class uses a single grouping and does not require separate sections.",
            "info"
        )
        return redirect(url_for("classes.index"))

    class_sections = ClassSection.query.filter(
        ClassSection.class_id == school_class.id,
        ClassSection.name != DEFAULT_SECTION_NAME
    ).order_by(
        ClassSection.name.asc()
    ).all()

    return render_template(
        "classes/sections.html",
        school_class=school_class,
        class_sections=class_sections,
        form=CSRFForm()
    )


@classes_bp.route(
    "/<int:class_id>/sections/create",
    methods=["GET", "POST"]
)
@roles_required("Administrator")
def create_section(class_id):
    school_class = db.get_or_404(SchoolClass, class_id)
    form = CSRFForm()

    if not school_class.is_active:
        flash("Activate this class before adding sections.", "warning")
        return redirect(url_for("classes.index"))

    if not school_class.has_sections:
        flash(
            "Separate sections cannot be added to a single-group class.",
            "warning"
        )
        return redirect(url_for("classes.index"))

    if form.validate_on_submit():
        name = request.form.get("name", "").strip()

        if not name:
            flash("Please enter a section name.", "danger")
            return render_template(
                "classes/create_section.html",
                school_class=school_class,
                form=form
            )

        if len(name) > 10:
            flash(
                "The section name cannot exceed 10 characters.",
                "danger"
            )
            return render_template(
                "classes/create_section.html",
                school_class=school_class,
                form=form
            )

        if name.upper() == DEFAULT_SECTION_NAME:
            flash("This section name is reserved.", "danger")
            return render_template(
                "classes/create_section.html",
                school_class=school_class,
                form=form
            )

        existing_section = ClassSection.query.filter(
            ClassSection.class_id == school_class.id,
            func.lower(ClassSection.name) == name.lower()
        ).first()

        if existing_section:
            flash(
                "This section already exists in the selected class.",
                "danger"
            )
            return render_template(
                "classes/create_section.html",
                school_class=school_class,
                form=form
            )

        section = ClassSection(
            name=name,
            class_id=school_class.id
        )

        db.session.add(section)
        db.session.commit()

        flash(
            f"Section {school_class.name} {name} created successfully.",
            "success"
        )

        return redirect(
            url_for("classes.sections", class_id=school_class.id)
        )

    return render_template(
        "classes/create_section.html",
        school_class=school_class,
        form=form
    )


@classes_bp.route(
    "/sections/<int:section_id>/edit",
    methods=["GET", "POST"]
)
@roles_required("Administrator")
def edit_section(section_id):
    section = db.get_or_404(ClassSection, section_id)
    school_class = section.school_class
    form = CSRFForm()

    if (
        not school_class.has_sections
        or section.name == DEFAULT_SECTION_NAME
    ):
        flash("This internal section cannot be edited.", "warning")
        return redirect(url_for("classes.index"))

    if form.validate_on_submit():
        name = request.form.get("name", "").strip()

        if not name:
            flash("Please enter a section name.", "danger")
            return render_template(
                "classes/edit_section.html",
                section=section,
                school_class=school_class,
                form=form
            )

        if len(name) > 10:
            flash(
                "The section name cannot exceed 10 characters.",
                "danger"
            )
            return render_template(
                "classes/edit_section.html",
                section=section,
                school_class=school_class,
                form=form
            )

        if name.upper() == DEFAULT_SECTION_NAME:
            flash("This section name is reserved.", "danger")
            return render_template(
                "classes/edit_section.html",
                section=section,
                school_class=school_class,
                form=form
            )

        existing_section = ClassSection.query.filter(
            ClassSection.class_id == school_class.id,
            func.lower(ClassSection.name) == name.lower(),
            ClassSection.id != section.id
        ).first()

        if existing_section:
            flash("Another section already uses this name.", "danger")
            return render_template(
                "classes/edit_section.html",
                section=section,
                school_class=school_class,
                form=form
            )

        section.name = name
        db.session.commit()

        flash("Section updated successfully.", "success")

        return redirect(
            url_for("classes.sections", class_id=school_class.id)
        )

    return render_template(
        "classes/edit_section.html",
        section=section,
        school_class=school_class,
        form=form
    )


@classes_bp.route(
    "/sections/<int:section_id>/toggle",
    methods=["POST"]
)
@roles_required("Administrator")
def toggle_section_status(section_id):
    section = db.get_or_404(ClassSection, section_id)
    form = CSRFForm()

    if (
        not section.school_class.has_sections
        or section.name == DEFAULT_SECTION_NAME
    ):
        flash(
            "This internal section cannot be changed separately.",
            "warning"
        )
        return redirect(url_for("classes.index"))

    if form.validate_on_submit():
        section.is_active = not section.is_active
        db.session.commit()

        status = "activated" if section.is_active else "deactivated"

        flash(
            f"Section {section.display_name} has been {status}.",
            "success"
        )
    else:
        flash("Invalid request. Please try again.", "danger")

    return redirect(
        url_for("classes.sections", class_id=section.class_id)
    )
