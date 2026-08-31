from functools import wraps

from flask import session, redirect, url_for, flash


def login_required(view):

    @wraps(view)
    def wrapped_view(*args, **kwargs):

        if "user_id" not in session:
            flash("Please log in to continue.", "error")
            return redirect(url_for("login"))

        return view(*args, **kwargs)

    return wrapped_view


def role_required(required_role):

    def decorator(view):

        @wraps(view)
        def wrapped_view(*args, **kwargs):

            if "user_id" not in session:
                flash("Please log in to continue.", "error")
                return redirect(url_for("login"))

            if session.get("user_role") != required_role:
                flash(
                    "You do not have permission to access this page.",
                    "error"
                )
                return redirect(url_for("dashboard"))

            return view(*args, **kwargs)

        return wrapped_view

    return decorator