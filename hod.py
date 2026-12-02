from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from werkzeug.security import generate_password_hash

from auth import current_user, role_required, valid_password
from database import get_db


hod_bp = Blueprint("hod", __name__, url_prefix="/hod")


@hod_bp.get("/")
@role_required("HOD")
def dashboard():
    user = current_user()
    db = get_db()
    stats = db.execute(
        "SELECT COUNT(*) AS faculty_count, "
        "COALESCE(SUM(workload_count), 0) AS assignment_count, "
        "COALESCE(SUM(weekly_hours), 0) AS weekly_hours, "
        "COALESCE(SUM(CASE WHEN weekly_hours = 0 THEN 1 ELSE 0 END), 0) "
        "AS zero_hour_faculty, "
        "COALESCE(SUM(CASE WHEN weekly_hours > 20 THEN 1 ELSE 0 END), 0) "
        "AS high_workload_faculty "
        "FROM (SELECT f.id, COUNT(w.id) AS workload_count, "
        "COALESCE(SUM(w.hours), 0) AS weekly_hours "
        "FROM faculty AS f LEFT JOIN workload AS w ON w.faculty_id = f.id "
        "WHERE f.owner_hod_id = ? GROUP BY f.id)",
        (user["id"],),
    ).fetchone()
    recent = db.execute(
        "SELECT w.id, w.subject, w.class_name, w.semester, w.hours, "
        "f.name AS faculty_name, w.created_at "
        "FROM workload AS w JOIN faculty AS f ON f.id = w.faculty_id "
        "WHERE f.owner_hod_id = ? ORDER BY w.created_at DESC, w.id DESC LIMIT 8",
        (user["id"],),
    ).fetchall()
    return render_template("hod/dashboard.html", stats=stats, recent=recent)


@hod_bp.route("/faculty", methods=("GET", "POST"))
@role_required("HOD")
def faculty_list():
    user = current_user()
    db = get_db()

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        department = request.form.get("department", "").strip()
        email = request.form.get("email", "").strip().lower()
        designation = request.form.get("designation", "").strip()
        username = request.form.get("username", "").strip()
        temporary_password = request.form.get("temporary_password", "")

        if not all((name, department, email, designation, username)):
            flash("Complete all required faculty fields.", "error")
        elif not valid_password(temporary_password):
            flash("Temporary passwords must be 12–256 characters.", "error")
        else:
            duplicate = db.execute(
                "SELECT id FROM users WHERE lower(username) = lower(?)",
                (username,),
            ).fetchone()
            if duplicate is not None:
                flash("That username is already in use. Choose another.", "error")
            else:
                with db:
                    faculty_cursor = db.execute(
                        "INSERT INTO faculty "
                        "(name, department, email, designation, owner_hod_id) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (name, department, email, designation, user["id"]),
                    )
                    faculty_id = faculty_cursor.lastrowid
                    user_cursor = db.execute(
                        "INSERT INTO users "
                        "(username, name, email, password_hash, role, owner_hod_id, "
                        "faculty_id, must_change_password) "
                        "VALUES (?, ?, ?, ?, 'FACULTY', ?, ?, 1)",
                        (
                            username,
                            name,
                            email,
                            generate_password_hash(temporary_password),
                            user["id"],
                            faculty_id,
                        ),
                    )
                    db.execute(
                        "UPDATE faculty SET user_id = ? WHERE id = ?",
                        (user_cursor.lastrowid, faculty_id),
                    )
                flash(
                    "Faculty account created. Share the temporary password "
                    "directly with the faculty member.",
                    "success",
                )
                return redirect(url_for("hod.faculty_list"))

    search = request.args.get("q", "").strip()
    query = (
        "SELECT f.id, f.name, f.department, f.email, f.designation, "
        "f.created_at, u.username, u.status "
        "FROM faculty AS f LEFT JOIN users AS u ON u.id = f.user_id "
        "WHERE f.owner_hod_id = ?"
    )
    parameters = [user["id"]]
    if search:
        pattern = "%" + search + "%"
        query += (
            " AND (f.name LIKE ? COLLATE NOCASE "
            "OR f.department LIKE ? COLLATE NOCASE "
            "OR u.username LIKE ? COLLATE NOCASE)"
        )
        parameters.extend((pattern, pattern, pattern))
    query += " ORDER BY f.name COLLATE NOCASE, f.id"
    faculty = db.execute(query, parameters).fetchall()
    return render_template("hod/faculty.html", faculty=faculty, search=search)


@hod_bp.get("/faculty/<int:faculty_id>")
@role_required("HOD")
def faculty_detail(faculty_id):
    user = current_user()
    faculty = get_db().execute(
        "SELECT f.*, u.username, u.status "
        "FROM faculty AS f LEFT JOIN users AS u ON u.id = f.user_id "
        "WHERE f.id = ? AND f.owner_hod_id = ?",
        (faculty_id, user["id"]),
    ).fetchone()
    if faculty is None:
        abort(404)
    return render_template("hod/faculty_detail.html", faculty=faculty)


@hod_bp.post("/faculty/<int:faculty_id>/status")
@role_required("HOD")
def faculty_status(faculty_id):
    user = current_user()
    status = request.form.get("status", "")
    if status not in {"active", "disabled"}:
        abort(400)
    cursor = get_db().execute(
        "UPDATE users SET status = ? WHERE id = ("
        "SELECT user_id FROM faculty WHERE id = ? AND owner_hod_id = ?"
        ")",
        (status, faculty_id, user["id"]),
    )
    if cursor.rowcount != 1:
        abort(404)
    get_db().commit()
    flash("Faculty account status updated.", "success")
    return redirect(url_for("hod.faculty_detail", faculty_id=faculty_id))


@hod_bp.post("/faculty/<int:faculty_id>/reset-password")
@role_required("HOD")
def reset_faculty_password(faculty_id):
    user = current_user()
    verified = request.form.get("identity_verified") == "yes"
    temporary_password = request.form.get("temporary_password", "")
    if not verified:
        flash("Confirm that you verified the faculty member's identity.", "error")
    elif not valid_password(temporary_password):
        flash("Temporary passwords must be 12–256 characters.", "error")
    else:
        cursor = get_db().execute(
            "UPDATE users SET password_hash = ?, must_change_password = 1 "
            "WHERE id = (SELECT user_id FROM faculty "
            "WHERE id = ? AND owner_hod_id = ?)",
            (generate_password_hash(temporary_password), faculty_id, user["id"]),
        )
        if cursor.rowcount != 1:
            abort(404)
        get_db().commit()
        flash(
            "Temporary password issued. Share it directly and securely with "
            "the faculty member.",
            "success",
        )
    return redirect(url_for("hod.faculty_detail", faculty_id=faculty_id))


@hod_bp.post("/faculty/<int:faculty_id>/delete")
@role_required("HOD")
def delete_faculty(faculty_id):
    user = current_user()
    cursor = get_db().execute(
        "DELETE FROM faculty WHERE id = ? AND owner_hod_id = ?",
        (faculty_id, user["id"]),
    )
    if cursor.rowcount != 1:
        abort(404)
    get_db().commit()
    flash("Faculty profile and linked records deleted.", "success")
    return redirect(url_for("hod.faculty_list"))
