from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from auth import current_user, role_required
from database import get_db


workload_bp = Blueprint("workload", __name__)


def _owned_faculty_id_from_user(user):
    row = get_db().execute(
        "SELECT id FROM faculty WHERE user_id = ? AND owner_hod_id = ?",
        (user["id"], user["owner_hod_id"]),
    ).fetchone()
    if row is None:
        abort(404)
    return row["id"]


@workload_bp.route("/hod/workload", methods=("GET", "POST"))
@role_required("HOD")
def hod_workload():
    user = current_user()
    db = get_db()

    if request.method == "POST":
        try:
            faculty_id = int(request.form.get("faculty_id", ""))
            hours = int(request.form.get("hours", ""))
        except ValueError:
            flash("Select a faculty member and enter valid hours.", "error")
        else:
            subject = request.form.get("subject", "").strip()
            class_name = request.form.get("class_name", "").strip()
            semester = request.form.get("semester", "").strip()
            owned = db.execute(
                "SELECT id FROM faculty WHERE id = ? AND owner_hod_id = ?",
                (faculty_id, user["id"]),
            ).fetchone()
            if not all((subject, class_name, semester)) or not (1 <= hours <= 40):
                flash("Complete all fields with hours between 1 and 40.", "error")
            elif owned is None:
                abort(404)
            else:
                db.execute(
                    "INSERT INTO workload (faculty_id, subject, class_name, semester, hours) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (faculty_id, subject, class_name, semester, hours),
                )
                db.commit()
                flash("Workload assigned successfully.", "success")
                return redirect(url_for("workload.hod_workload"))

    faculty = db.execute(
        "SELECT id, name FROM faculty WHERE owner_hod_id = ? ORDER BY name COLLATE NOCASE",
        (user["id"],),
    ).fetchall()
    assignments = db.execute(
        "SELECT w.id, w.subject, w.class_name, w.semester, w.hours, f.name AS faculty_name "
        "FROM workload AS w JOIN faculty AS f ON f.id = w.faculty_id "
        "WHERE f.owner_hod_id = ? ORDER BY f.name COLLATE NOCASE, w.subject COLLATE NOCASE",
        (user["id"],),
    ).fetchall()
    return render_template("hod/workload.html", faculty=faculty, assignments=assignments)


@workload_bp.post("/hod/workload/<int:workload_id>/delete")
@role_required("HOD")
def delete_workload(workload_id):
    user = current_user()
    cursor = get_db().execute(
        "DELETE FROM workload WHERE id = ? AND faculty_id IN "
        "(SELECT id FROM faculty WHERE owner_hod_id = ?)",
        (workload_id, user["id"]),
    )
    if cursor.rowcount != 1:
        abort(404)
    get_db().commit()
    flash("Workload assignment removed.", "success")
    return redirect(url_for("workload.hod_workload"))


@workload_bp.get("/faculty/workload")
@role_required("FACULTY")
def faculty_workload():
    faculty_id = _owned_faculty_id_from_user(current_user())
    assignments = get_db().execute(
        "SELECT subject, class_name, semester, hours FROM workload WHERE faculty_id = ? "
        "ORDER BY semester, subject COLLATE NOCASE",
        (faculty_id,),
    ).fetchall()
    total_hours = sum(row["hours"] for row in assignments)
    return render_template(
        "faculty/workload.html", assignments=assignments, total_hours=total_hours
    )
