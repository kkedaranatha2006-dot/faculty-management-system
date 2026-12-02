import threading
import time
from functools import wraps
from pathlib import Path

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from database import get_db


auth_bp = Blueprint("auth", __name__, url_prefix="/auth")

_attempts = {}
_attempts_lock = threading.Lock()
_ATTEMPT_LIMIT = 5
_ATTEMPT_WINDOW_SECONDS = 15 * 60


def _client_is_limited():
    now = time.monotonic()
    address = request.remote_addr or "unknown"
    with _attempts_lock:
        recent = [
            timestamp
            for timestamp in _attempts.get(address, [])
            if now - timestamp < _ATTEMPT_WINDOW_SECONDS
        ]
        _attempts[address] = recent
        return len(recent) >= _ATTEMPT_LIMIT


def _record_failed_login():
    address = request.remote_addr or "unknown"
    now = time.monotonic()
    with _attempts_lock:
        recent = [
            timestamp
            for timestamp in _attempts.get(address, [])
            if now - timestamp < _ATTEMPT_WINDOW_SECONDS
        ]
        recent.append(now)
        _attempts[address] = recent


def _clear_failed_logins():
    address = request.remote_addr or "unknown"
    with _attempts_lock:
        _attempts.pop(address, None)


def current_user():
    if "current_user" in g:
        return g.current_user

    user_id = session.get("user_id")
    if not isinstance(user_id, int):
        g.current_user = None
        return None
    if not Path(current_app.config["DATABASE_PATH"]).is_file():
        session.clear()
        g.current_user = None
        return None

    user = get_db().execute(
        "SELECT id, username, name, department, email, password_hash, role, "
        "owner_hod_id, faculty_id, status, must_change_password "
        "FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    if user is None or user["status"] != "active":
        session.clear()
        g.current_user = None
        return None

    g.current_user = user
    return user


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = current_user()
        if user is None:
            flash("Please sign in to continue.", "error")
            return redirect(url_for("auth.login"))
        if (
            user["must_change_password"]
            and request.endpoint not in {"auth.change_password", "auth.logout"}
        ):
            flash("Change your temporary password to continue.", "warning")
            return redirect(url_for("auth.change_password"))
        return view(*args, **kwargs)

    return wrapped


def role_required(role):
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            user = current_user()
            if user["role"] != role:
                abort(403)
            return view(*args, **kwargs)

        return wrapped

    return decorator


def valid_password(password):
    return len(password) >= 12 and len(password) <= 256


@auth_bp.route("/login", methods=("GET", "POST"))
def login():
    if current_user() is not None:
        user = current_user()
        if user["must_change_password"]:
            return redirect(url_for("auth.change_password"))
        return redirect(
            url_for("hod.dashboard")
            if user["role"] == "HOD"
            else url_for("faculty.dashboard")
        )

    if request.method == "POST":
        if _client_is_limited():
            flash("Too many sign-in attempts. Wait 15 minutes and try again.", "error")
            return render_template("auth/login.html")

        role = request.form.get("role", "").strip().upper()
        identifier = request.form.get("identifier", "").strip()
        password = request.form.get("password", "")
        valid_role = role in {"HOD", "FACULTY"}
        user = None
        if valid_role and identifier and password:
            if role == "HOD":
                user = get_db().execute(
                    "SELECT id, password_hash, role, status, must_change_password "
                    "FROM users WHERE lower(email) = lower(?) AND role = 'HOD'",
                    (identifier,),
                ).fetchone()
            else:
                user = get_db().execute(
                    "SELECT id, password_hash, role, status, must_change_password "
                    "FROM users WHERE lower(username) = lower(?) "
                    "AND role = 'FACULTY'",
                    (identifier,),
                ).fetchone()

        if (
            user is not None
            and user["status"] == "active"
            and check_password_hash(user["password_hash"], password)
        ):
            session.clear()
            session["user_id"] = user["id"]
            _clear_failed_logins()
            if user["must_change_password"]:
                return redirect(url_for("auth.change_password"))
            return redirect(
                url_for("hod.dashboard")
                if user["role"] == "HOD"
                else url_for("faculty.dashboard")
            )

        _record_failed_login()
        flash("The role, sign-in details, or password were not accepted.", "error")

    return render_template("auth/login.html")


@auth_bp.route("/register", methods=("GET", "POST"))
def register_hod():
    if not current_app.config["HOD_REGISTRATION_ENABLED"]:
        abort(404)

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        department = request.form.get("department", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirmation = request.form.get("password_confirm", "")

        if not all((name, department, email, password, confirmation)):
            flash("Complete every required field.", "error")
        elif password != confirmation or not valid_password(password):
            flash("Use the same password in both fields (12–256 characters).", "error")
        else:
            db = get_db()
            existing = db.execute(
                "SELECT id FROM users WHERE lower(email) = lower(?) AND role = 'HOD'",
                (email,),
            ).fetchone()
            if existing is not None:
                flash("An HOD account with that email already exists.", "error")
            else:
                db.execute(
                    "INSERT INTO users "
                    "(name, department, email, password_hash, role) "
                    "VALUES (?, ?, ?, ?, 'HOD')",
                    (name, department, email, generate_password_hash(password)),
                )
                db.commit()
                flash("HOD account created. You can now sign in.", "success")
                return redirect(url_for("auth.login"))

    return render_template("auth/register.html")


@auth_bp.route("/change-password", methods=("GET", "POST"))
@login_required
def change_password():
    user = current_user()
    if request.method == "POST":
        current_password = request.form.get("current_password", "")
        new_password = request.form.get("new_password", "")
        confirmation = request.form.get("password_confirm", "")

        if not check_password_hash(user["password_hash"], current_password):
            flash("The current password is incorrect.", "error")
        elif not valid_password(new_password):
            flash("The new password must be between 12 and 256 characters.", "error")
        elif new_password != confirmation:
            flash("The new passwords do not match.", "error")
        elif check_password_hash(user["password_hash"], new_password):
            flash("Choose a password different from your current password.", "error")
        else:
            get_db().execute(
                "UPDATE users SET password_hash = ?, must_change_password = 0 "
                "WHERE id = ?",
                (generate_password_hash(new_password), user["id"]),
            )
            get_db().commit()
            g.pop("current_user", None)
            flash("Password changed successfully.", "success")
            return redirect(
                url_for("hod.dashboard")
                if user["role"] == "HOD"
                else url_for("faculty.dashboard")
            )

    return render_template("auth/change_password.html")


@auth_bp.post("/logout")
@login_required
def logout():
    session.clear()
    flash("You have been signed out.", "success")
    return redirect(url_for("auth.login"))
