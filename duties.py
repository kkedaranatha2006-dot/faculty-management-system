from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from auth import current_user, role_required
from database import get_db
from workload import _owned_faculty_id_from_user


duties_bp = Blueprint("duties", __name__)


@duties_bp.route("/hod/duties", methods=("GET", "POST"))
@role_required("HOD")
def hod_duties():
    user = current_user()
    db = get_db()

    if request.method == "POST":
        try:
            faculty_id = int(request.form.get("faculty_id", ""))
        except ValueError:
            flash("Choose a faculty member.", "error")
        else:
            duty = request.form.get("duty", "").strip()
            details = request.form.get("details", "").strip() or None
            owned = db.execute(
                "SELECT id FROM faculty WHERE id = ? AND owner_hod_id = ?",
                (faculty_id, user["id"]),
            ).fetchone()
            if not duty:
                flash("Duty name is required.", "error")
            elif owned is None:
                abort(404)
            else:
                db.execute(
                    "INSERT INTO duties (faculty_id, duty, details) "
                    "VALUES (?, ?, ?)",
                    (faculty_id, duty, details),
                )
                db.commit()
                flash("Department duty assigned.", "success")
                return redirect(url_for("duties.hod_duties"))

    faculty = db.execute(
        "SELECT id, name FROM faculty WHERE owner_hod_id = ? "
        "ORDER BY name COLLATE NOCASE",
        (user["id"],),
    ).fetchall()
    assigned_duties = db.execute(
        "SELECT d.id, d.duty, d.details, d.created_at, f.name AS faculty_name "
        "FROM duties AS d JOIN faculty AS f ON f.id = d.faculty_id "
        "WHERE f.owner_hod_id = ? "
        "ORDER BY f.name COLLATE NOCASE, d.duty COLLATE NOCASE",
        (user["id"],),
    ).fetchall()
    return render_template(
        "hod/duties.html", faculty=faculty, duties=assigned_duties
    )


@duties_bp.post("/hod/duties/<int:duty_id>/delete")
@role_required("HOD")
def delete_duty(duty_id):
    user = current_user()
    cursor = get_db().execute(
        "DELETE FROM duties WHERE id = ? AND faculty_id IN "
        "(SELECT id FROM faculty WHERE owner_hod_id = ?)",
        (duty_id, user["id"]),
    )
    if cursor.rowcount != 1:
        abort(404)
    get_db().commit()
    flash("Department duty removed.", "success")
    return redirect(url_for("duties.hod_duties"))


@duties_bp.get("/faculty/duties")
@role_required("FACULTY")
def faculty_duties():
    faculty_id = _owned_faculty_id_from_user(current_user())
    assigned_duties = get_db().execute(
        "SELECT duty, details, created_at FROM duties WHERE faculty_id = ? "
        "ORDER BY duty COLLATE NOCASE",
        (faculty_id,),
    ).fetchall()
    return render_template(
        "faculty/duties.html", duties=assigned_duties
    )
