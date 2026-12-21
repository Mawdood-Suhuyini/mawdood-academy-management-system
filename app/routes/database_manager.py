
import base64
import json

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from sqlalchemy import MetaData

from flask import (
    Blueprint,
    render_template,
    abort,
    request,
    redirect,
    url_for,
    flash,
    current_app
)
from flask_login import login_required, current_user

from sqlalchemy import (
    inspect,
    select,
    func,
    or_,
    String,
    Text,
    Integer,
    Float,
    Numeric,
    Boolean,
    Date,
    DateTime
)
from sqlalchemy.exc import SQLAlchemyError, IntegrityError

from app.extensions import db


database_manager_bp = Blueprint(
    "database_manager",
    __name__,
    url_prefix="/database-manager"
)


ALLOWED_ROLES = {
    "administrator",
    "adminstrator",
    "headmaster"
}

RECORDS_PER_PAGE = 25

PROTECTED_COLUMN_NAMES = {
    "password",
    "password_hash",
    "secret",
    "secret_key",
    "api_key",
    "access_token",
    "refresh_token",
    "reset_token",
    "verification_token",
    "token",
    "setting_value"
}

PROTECTED_TIMESTAMP_NAMES = {
    "created_at",
    "updated_at",
    "deleted_at"
}


def check_database_manager_access():
    role_name = (
        current_user.role.name.strip().lower()
        if current_user.role and current_user.role.name
        else ""
    )

    if role_name not in {"administrator", "adminstrator"}:
        abort(403)
    if not current_app.config.get("ENABLE_DATABASE_MANAGER", False):
        abort(404)

    role_name = (
        current_user.role.name.strip().lower()
        if current_user.role and current_user.role.name
        else ""
    )

    if role_name not in ALLOWED_ROLES:
        abort(403)


def get_registered_table(table_name):
    table = db.metadata.tables.get(table_name)

    if table is None:
        abort(404)

    return table


def is_protected_column(column):
    name = column.name.lower()

    return (
        name in PROTECTED_COLUMN_NAMES
        or name in PROTECTED_TIMESTAMP_NAMES
        or column.computed is not None
    )


def get_visible_columns(table):
    return [
        column
        for column in table.columns
        if not is_protected_column(column)
    ]


def get_editable_columns(table, include_primary_keys=False):
    primary_keys = set(table.primary_key.columns)

    columns = []

    for column in table.columns:
        if is_protected_column(column):
            continue

        if column in primary_keys and not include_primary_keys:
            continue

        if column in primary_keys and include_primary_keys:
            if column.autoincrement is True:
                continue

            if (
                column.autoincrement == "auto"
                and isinstance(column.type, Integer)
                and len(primary_keys) == 1
            ):
                continue

        columns.append(column)

    return columns


def encode_record_key(table, record):
    primary_keys = list(table.primary_key.columns)

    if not primary_keys:
        return None

    values = {
        column.name: str(record[column.name])
        for column in primary_keys
    }

    encoded = base64.urlsafe_b64encode(
        json.dumps(values).encode("utf-8")
    ).decode("utf-8")

    return encoded.rstrip("=")


def decode_record_key(table, record_key):
    primary_keys = list(table.primary_key.columns)

    if not primary_keys:
        abort(400)

    try:
        padded_key = record_key + (
            "=" * (-len(record_key) % 4)
        )

        decoded = base64.urlsafe_b64decode(
            padded_key.encode("utf-8")
        ).decode("utf-8")

        values = json.loads(decoded)

        if set(values.keys()) != {
            column.name for column in primary_keys
        }:
            abort(400)

        converted = {}

        for column in primary_keys:
            converted[column.name] = convert_value(
                column,
                values[column.name]
            )

        return converted

    except (ValueError, TypeError, KeyError, json.JSONDecodeError):
        abort(400)


def get_record(table, record_key):
    primary_key_values = decode_record_key(
        table,
        record_key
    )

    conditions = [
        column == primary_key_values[column.name]
        for column in table.primary_key.columns
    ]

    statement = select(table).where(*conditions)

    return db.session.execute(
        statement
    ).mappings().first()


def get_column_display_value(row, column_name):
    value = row[column_name]

    if value is None:
        return ""

    return str(value)


def get_foreign_key_options(column):
    foreign_key = next(iter(column.foreign_keys), None)

    if foreign_key is None:
        return []

    target_column = foreign_key.column
    target_table = target_column.table

    label_candidates = [
        "name",
        "full_name",
        "student_id",
        "username",
        "email",
        "title",
        "code",
        "setting_key",
        "category_name"
    ]

    label_column = target_column

    for candidate in label_candidates:
        if candidate in target_table.c:
            label_column = target_table.c[candidate]
            break

    statement = (
        select(target_column, label_column)
        .select_from(target_table)
        .limit(300)
    )

    try:
        rows = db.session.execute(statement).all()

        return [
            {
                "value": str(row[0]),
                "label": (
                    f"{row[1]} (ID: {row[0]})"
                    if row[1] != row[0]
                    else str(row[0])
                )
            }
            for row in rows
        ]

    except SQLAlchemyError:
        db.session.rollback()
        return []


def get_field_type(column):
    if column.foreign_keys:
        return "select"

    if isinstance(column.type, Boolean):
        return "checkbox"

    if isinstance(column.type, DateTime):
        return "datetime-local"

    if isinstance(column.type, Date):
        return "date"

    if isinstance(column.type, (Integer, Float, Numeric)):
        return "number"

    if isinstance(column.type, Text):
        return "textarea"

    if getattr(column.type, "enums", None):
        return "select"

    return "text"


def get_form_fields(table, record=None, include_primary_keys=False):
    fields = []

    for column in get_editable_columns(
        table,
        include_primary_keys=include_primary_keys
    ):
        value = ""

        if record is not None:
            value = record[column.name]

        if isinstance(value, (date, datetime)):
            value = value.isoformat()

            if isinstance(column.type, DateTime):
                value = value[:16]

        elif value is not None:
            value = str(value)

        field_type = get_field_type(column)

        options = []

        if column.foreign_keys:
            options = get_foreign_key_options(column)

        elif getattr(column.type, "enums", None):
            options = [
                {"value": item, "label": item}
                for item in column.type.enums
            ]

        fields.append({
            "name": column.name,
            "label": column.name.replace("_", " ").title(),
            "type": field_type,
            "value": value,
            "required": (
                not column.nullable
                and column.default is None
                and column.server_default is None
            ),
            "nullable": column.nullable,
            "options": options,
            "description": str(column.type),
            "max_length": getattr(column.type, "length", None)
        })

    return fields


def convert_value(column, raw_value):
    if raw_value is None or raw_value == "":
        if column.nullable:
            return None

        raise ValueError(
            f"{column.name.replace('_', ' ').title()} is required."
        )

    column_type = column.type

    try:
        if isinstance(column_type, Boolean):
            return str(raw_value).lower() in {
                "1", "true", "yes", "on"
            }

        if isinstance(column_type, Integer):
            return int(raw_value)

        if isinstance(column_type, Float):
            return float(raw_value)

        if isinstance(column_type, Numeric):
            return Decimal(str(raw_value))

        if isinstance(column_type, DateTime):
            return datetime.fromisoformat(
                str(raw_value)
            )

        if isinstance(column_type, Date):
            return date.fromisoformat(
                str(raw_value)
            )

        if getattr(column_type, "enums", None):
            if raw_value not in column_type.enums:
                raise ValueError(
                    f"Invalid value for {column.name}."
                )

        if isinstance(column_type, String):
            if (
                column_type.length
                and len(str(raw_value)) > column_type.length
            ):
                raise ValueError(
                    f"{column.name} cannot exceed "
                    f"{column_type.length} characters."
                )

        return raw_value

    except (ValueError, TypeError, InvalidOperation):
        raise ValueError(
            f"Please enter a valid value for "
            f"{column.name.replace('_', ' ')}."
        )


def get_form_values(table, include_primary_keys=False):
    values = {}

    for column in get_editable_columns(
        table,
        include_primary_keys=include_primary_keys
    ):
        raw_value = request.form.get(column.name)

        if isinstance(column.type, Boolean):
            raw_value = request.form.get(column.name, "false")

        if (
            raw_value in (None, "")
            and (
                column.default is not None
                or column.server_default is not None
            )
        ):
            continue

        values[column.name] = convert_value(
            column,
            raw_value
        )

    return values


def get_record_conditions(table, record_key):
    primary_key_values = decode_record_key(
        table,
        record_key
    )

    return [
        column == primary_key_values[column.name]
        for column in table.primary_key.columns
    ]


def has_dependent_records(table, record_key):
    primary_key_values = decode_record_key(
        table,
        record_key
    )

    inspector = inspect(db.engine)

    for table_name in inspector.get_table_names():
        if table_name == table.name:
            continue

        foreign_keys = inspector.get_foreign_keys(table_name)

        for foreign_key in foreign_keys:
            if foreign_key.get("referred_table") != table.name:
                continue

            dependent_table = db.metadata.tables.get(table_name)

            if dependent_table is None:
                continue

            constrained_columns = foreign_key.get(
                "constrained_columns", []
            )

            referred_columns = foreign_key.get(
                "referred_columns", []
            )

            conditions = []

            for local_name, remote_name in zip(
                constrained_columns,
                referred_columns
            ):
                if remote_name not in primary_key_values:
                    continue

                conditions.append(
                    dependent_table.c[local_name]
                    == primary_key_values[remote_name]
                )

            if not conditions:
                continue

            count = db.session.execute(
                select(func.count())
                .select_from(dependent_table)
                .where(*conditions)
            ).scalar_one()

            if count:
                return True, table_name

    return False, None


@database_manager_bp.route("/")
@login_required
def index():
    check_database_manager_access()

    database_tables = []

    try:
        inspector = inspect(db.engine)
        existing_tables = set(inspector.get_table_names())

        registered_tables = sorted(
            db.metadata.tables.values(),
            key=lambda table: table.name.lower()
        )

        for table in registered_tables:
            table_name = table.name

            if table_name not in existing_tables:
                database_tables.append({
                    "name": table_name,
                    "count": None,
                    "status": "Table not found"
                })
                continue

            try:
                count = db.session.execute(
                    select(func.count()).select_from(table)
                ).scalar_one()

                database_tables.append({
                    "name": table_name,
                    "count": count,
                    "status": "Available"
                })

            except SQLAlchemyError:
                db.session.rollback()

                database_tables.append({
                    "name": table_name,
                    "count": None,
                    "status": "Could not read"
                })

    except SQLAlchemyError:
        db.session.rollback()
        abort(500)

    total_tables = len(database_tables)

    readable_tables = sum(
        1 for table in database_tables
        if table["status"] == "Available"
    )

    total_records = sum(
        table["count"] or 0
        for table in database_tables
    )

    student_table = db.metadata.tables.get("students")

    student_count = 0
    active_student_count = 0
    inactive_student_count = 0

    if student_table is not None:
        try:
            student_count = db.session.execute(
                select(func.count()).select_from(student_table)
            ).scalar_one()

            active_student_count = db.session.execute(
                select(func.count())
                .select_from(student_table)
                .where(student_table.c.status == "active")
            ).scalar_one()

            inactive_student_count = db.session.execute(
                select(func.count())
                .select_from(student_table)
                .where(student_table.c.status == "inactive")
            ).scalar_one()

        except SQLAlchemyError:
            db.session.rollback()

    return render_template(
        "database_manager/index.html",
        database_tables=database_tables,
        total_tables=total_tables,
        readable_tables=readable_tables,
        total_records=total_records,
        student_count=student_count,
        active_student_count=active_student_count,
        inactive_student_count=inactive_student_count
    )


@database_manager_bp.route("/students")
@login_required
def students():
    check_database_manager_access()

    return redirect(
        url_for(
            "database_manager.table_records",
            table_name="students"
        )
    )


@database_manager_bp.route("/table/<string:table_name>")
@login_required
def table_records(table_name):
    check_database_manager_access()

    table = get_registered_table(table_name)
    visible_columns = get_visible_columns(table)

    if not visible_columns:
        abort(403)

    page = max(request.args.get("page", 1, type=int), 1)
    search = request.args.get("q", "").strip()

    try:
        query = select(table)
        count_query = select(
            func.count()
        ).select_from(table)

        if search:
            conditions = []

            for column in visible_columns:
                if isinstance(column.type, (String, Text)):
                    conditions.append(
                        column.ilike(f"%{search}%")
                    )

            if conditions:
                condition = or_(*conditions)
                query = query.where(condition)
                count_query = count_query.where(condition)

        total_records = db.session.execute(
            count_query
        ).scalar_one()

        primary_keys = list(table.primary_key.columns)

        if primary_keys:
            query = query.order_by(*primary_keys)

        total_pages = max(
            1,
            (total_records + RECORDS_PER_PAGE - 1)
            // RECORDS_PER_PAGE
        )

        page = min(page, total_pages)

        query = query.limit(RECORDS_PER_PAGE).offset(
            (page - 1) * RECORDS_PER_PAGE
        )

        result = db.session.execute(query).mappings().all()

        records = []

        for row in result:
            record = {
                column.name: row[column.name]
                for column in visible_columns
            }

            record["record_key"] = encode_record_key(
                table,
                row
            )

            records.append(record)

    except SQLAlchemyError:
        db.session.rollback()
        abort(500)

    return render_template(
        "database_manager/records.html",
        table=table,
        table_name=table.name,
        columns=visible_columns,
        records=records,
        search=search,
        page=page,
        total_pages=total_pages,
        total_records=total_records,
        records_per_page=RECORDS_PER_PAGE,
        has_primary_key=bool(table.primary_key.columns)
    )


@database_manager_bp.route(
    "/table/<string:table_name>/record/new",
    methods=["GET", "POST"]
)
@login_required
def create_record(table_name):
    check_database_manager_access()

    table = get_registered_table(table_name)
    fields = get_form_fields(
        table,
        include_primary_keys=True
    )

    if not table.primary_key.columns:
        abort(403)

    if request.method == "POST":
        try:
            values = get_form_values(
                table,
                include_primary_keys=True
            )

            db.session.execute(
                table.insert().values(**values)
            )

            db.session.commit()

            flash(
                "Record created successfully.",
                "success"
            )

            return redirect(
                url_for(
                    "database_manager.table_records",
                    table_name=table_name
                )
            )

        except ValueError as error:
            db.session.rollback()
            flash(str(error), "danger")

        except IntegrityError:
            db.session.rollback()
            flash(
                "The record could not be created. "
                "Check unique fields and related records.",
                "danger"
            )

        except SQLAlchemyError:
            db.session.rollback()
            flash(
                "A database error prevented the record from being created.",
                "danger"
            )

    return render_template(
        "database_manager/form.html",
        table_name=table_name,
        fields=fields,
        page_title="Add New Record",
        submit_label="Create Record",
        is_edit=False
    )


@database_manager_bp.route(
    "/table/<string:table_name>/record/<string:record_key>/edit",
    methods=["GET", "POST"]
)
@login_required
def edit_record(table_name, record_key):
    check_database_manager_access()

    table = get_registered_table(table_name)

    if not table.primary_key.columns:
        abort(403)

    record = get_record(table, record_key)

    if record is None:
        abort(404)

    fields = get_form_fields(
        table,
        record=record,
        include_primary_keys=False
    )

    if request.method == "POST":
        try:
            values = get_form_values(
                table,
                include_primary_keys=False
            )

            conditions = get_record_conditions(
                table,
                record_key
            )

            db.session.execute(
                table.update()
                .where(*conditions)
                .values(**values)
            )

            db.session.commit()

            flash(
                "Record updated successfully.",
                "success"
            )

            return redirect(
                url_for(
                    "database_manager.table_records",
                    table_name=table_name
                )
            )

        except ValueError as error:
            db.session.rollback()
            flash(str(error), "danger")

        except IntegrityError:
            db.session.rollback()
            flash(
                "The changes violate a database constraint.",
                "danger"
            )

        except SQLAlchemyError:
            db.session.rollback()
            flash(
                "A database error prevented the record from being updated.",
                "danger"
            )

    return render_template(
        "database_manager/form.html",
        table_name=table_name,
        fields=fields,
        page_title="Edit Record",
        submit_label="Save Changes",
        is_edit=True
    )


@database_manager_bp.route(
    "/table/<string:table_name>/record/<string:record_key>/delete",
    methods=["POST"]
)
@login_required
def delete_record(table_name, record_key):
    check_database_manager_access()

    table = get_registered_table(table_name)

    if not table.primary_key.columns:
        abort(403)

    try:
        record = get_record(table, record_key)

        if record is None:
            abort(404)

        has_dependencies, dependent_table = has_dependent_records(
            table,
            record_key
        )

        if has_dependencies:
            flash(
                f"This record cannot be deleted because it is referenced "
                f"by records in '{dependent_table}'.",
                "danger"
            )

            return redirect(
                url_for(
                    "database_manager.table_records",
                    table_name=table_name
                )
            )

        conditions = get_record_conditions(
            table,
            record_key
        )

        db.session.execute(
            table.delete().where(*conditions)
        )

        db.session.commit()

        flash(
            "Record deleted successfully.",
            "success"
        )

    except SQLAlchemyError:
        db.session.rollback()

        flash(
            "The record could not be deleted. "
            "It may be linked to other records.",
            "danger"
        )

    return redirect(
        url_for(
            "database_manager.table_records",
            table_name=table_name
        )
    )


@database_manager_bp.route("/reset", methods=["POST"])
@login_required
def reset_database():
    check_database_manager_access()

    confirmation = request.form.get("confirmation", "").strip()

    if confirmation != "RESET DATABASE":
        flash(
            "Database reset cancelled. The confirmation text did not match.",
            "warning"
        )
        return redirect(url_for("database_manager.index"))

    users_table = db.metadata.tables.get("users")
    roles_table = db.metadata.tables.get("roles")

    if users_table is None or roles_table is None:
        flash(
            "Reset failed because the users or roles table is unavailable.",
            "danger"
        )
        return redirect(url_for("database_manager.index"))

    admin_id = current_user.id
    admin_role_id = current_user.role_id

    if not admin_id or not admin_role_id:
        flash(
            "Reset cancelled because the current administrator account "
            "could not be verified.",
            "danger"
        )
        return redirect(url_for("database_manager.index"))

    if db.engine.dialect.name != "mysql":
        flash(
            "This reset implementation requires a MySQL database.",
            "danger"
        )
        return redirect(url_for("database_manager.index"))

    connection = None

    try:
        connection = db.engine.connect()

        connection.exec_driver_sql(
            "SET FOREIGN_KEY_CHECKS = 0"
        )

        for table in db.metadata.sorted_tables[::-1]:
            if table.name in {"users", "roles"}:
                continue

            connection.execute(table.delete())

        connection.execute(
            users_table.delete().where(
                users_table.c.id != admin_id
            )
        )

        connection.execute(
            roles_table.delete().where(
                roles_table.c.id != admin_role_id
            )
        )

        connection.commit()

        flash(
            "Database reset completed successfully. "
            "Your administrator account has been preserved.",
            "success"
        )

    except SQLAlchemyError:
        if connection is not None:
            connection.rollback()

        flash(
            "Database reset failed. No successful reset was completed. "
            "Please check the database and try again.",
            "danger"
        )

    finally:
        if connection is not None:
            try:
                connection.exec_driver_sql(
                    "SET FOREIGN_KEY_CHECKS = 1"
                )
                connection.commit()
            except SQLAlchemyError:
                connection.rollback()
            finally:
                connection.close()

        db.session.remove()

    return redirect(url_for("auth.login"))
