from functools import wraps

from flask import abort
from flask_login import current_user, login_required


def roles_required(*allowed_roles):

    def decorator(view_function):

        @wraps(view_function)
        @login_required
        def wrapped_view(*args, **kwargs):

            user_role = (
                current_user.role.name.strip().casefold()
                if current_user.role
                else ""
            )

            permitted_roles = {
                role.strip().casefold()
                for role in allowed_roles
            }

            if user_role not in permitted_roles:
                abort(403)

            return view_function(*args, **kwargs)

        return wrapped_view

    return decorator