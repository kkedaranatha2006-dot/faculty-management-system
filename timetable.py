from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from auth import current_user, role_required
from database import get_db
from workload import _owned_faculty_id_from_user


timetable_bp = Blueprint("timetable", __name__)

DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")


@timetable_bp.route("/hod/timetable", methods=("GET", "POST"))
@role_required("HOD")
def hod_timetable():
    user = current_user()
    db = get_db()

    if request.method == "POST":
        try:
            faculty_id = int(request.form.get("faculty_id", ""))
            period = int(request.form.get("period", ""))
        except ValueError:
            flash("Choose a faculty member and valid period number.", "error")
        else:
            subject = request.form.get("subject", "").strip()
            class_name = request.form.get("class_name", "").strip()
            semester = request.form.get("semester", "").strip()
            day = request.form.get("day", "").strip()
            start_time = request.form.get("start_time", "").strip()
            end_time = request.form.get("end_time", "").strip()
            room = request.form.get("room", "").strip() or None

            owned = db.execute(
                "SELECT id FROM faculty WHERE id = ? AND owner_hod_id = ?",
                (faculty_id, user["id"]),
            ).fetchone()
            if not all((subject, class_name, semester, start_time, end_time)) or day not in DAYS or period < 1:
                flash("Complete all timetable fields accurately.", "error")
            elif end_time <= start_time:
                flash("End time must be after start time.", "error")
            elif owned is None:
                abort(404)
            else:
                db.execute(
                    "INSERT INTO timetable "
                    "(faculty_id, subject, class_name, semester, day, period, start_time, end_time, room) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (faculty_id, subject, class_name, semester, day, period, start_time, end_time, room),
                )
                db.commit()
                flash("Timetable slot scheduled.", "success")
                return redirect(url_for("timetable.hod_timetable"))

    faculty = db.execute(
        "SELECT id, name FROM faculty WHERE owner_hod_id = ? ORDER BY name COLLATE NOCASE",
        (user["id"],),
    ).fetchall()
    slots = db.execute(
        "SELECT t.id, t.subject, t.class_name, t.semester, t.day, t.period, "
        "t.start_time, t.end_time, t.room, f.name AS faculty_name "
        "FROM timetable AS t JOIN faculty AS f ON f.id = t.faculty_id "
        "WHERE f.owner_hod_id = ? "
        "ORDER BY CASE t.day WHEN 'Monday' THEN 1 WHEN 'Tuesday' THEN 2 "
        "WHEN 'Wednesday' THEN 3 WHEN 'Thursday' THEN 4 WHEN 'Friday' THEN 5 ELSE 6 END, t.period",
        (user["id"],),
    ).fetchall()
    return render_template("hod/timetable.html", faculty=faculty, slots=slots, days=DAYS)


@timetable_bp.post("/hod/timetable/<int:slot_id>/delete")
@role_required("HOD")
def delete_slot(slot_id):
    user = current_user()
    cursor = get_db().execute(
        "DELETE FROM timetable WHERE id = ? AND faculty_id IN "
        "(SELECT id FROM faculty WHERE owner_hod_id = ?)",
        (slot_id, user["id"]),
    )
    if cursor.rowcount != 1:
        abort(404)
    get_db().commit()
    flash("Timetable slot removed.", "success")
    return redirect(url_for("timetable.hod_timetable"))


@timetable_bp.get("/faculty/timetable")
@role_required("FACULTY")
def faculty_timetable():
    faculty_id = _owned_faculty_id_from_user(current_user())
    slots = get_db().execute(
        "SELECT subject, class_name, semester, day, period, start_time, end_time, room "
        "FROM timetable WHERE faculty_id = ? "
        "ORDER BY CASE day WHEN 'Monday' THEN 1 WHEN 'Tuesday' THEN 2 "
        "WHEN 'Wednesday' THEN 3 WHEN 'Thursday' THEN 4 WHEN 'Friday' THEN 5 ELSE 6 END, period",
        (faculty_id,),
    ).fetchall()
    return render_template("faculty/timetable.html", slots=slots)
