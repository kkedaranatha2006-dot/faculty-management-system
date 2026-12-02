from flask import Blueprint, abort, render_template

from auth import current_user, role_required
from database import get_db


faculty_bp = Blueprint("faculty", __name__, url_prefix="/faculty")


@faculty_bp.get("/")
@role_required("FACULTY")
def dashboard():
    user = current_user()
    db = get_db()
    profile = db.execute(
        "SELECT f.id, f.name, f.department, f.email, f.designation, "
        "u.username FROM faculty AS f JOIN users AS u ON u.id = f.user_id "
        "WHERE u.id = ? AND u.role = 'FACULTY' AND u.status = 'active' "
        "AND f.owner_hod_id = u.owner_hod_id",
        (user["id"],),
    ).fetchone()
    if profile is None:
        abort(404)

    stats = db.execute(
        "SELECT (SELECT COUNT(*) FROM workload WHERE faculty_id = ?) "
        "AS assignment_count, "
        "(SELECT COALESCE(SUM(hours), 0) FROM workload WHERE faculty_id = ?) "
        "AS weekly_hours, "
        "(SELECT COUNT(*) FROM timetable WHERE faculty_id = ?) "
        "AS timetable_count, "
        "(SELECT COUNT(*) FROM duties WHERE faculty_id = ?) AS duty_count",
        (profile["id"], profile["id"], profile["id"], profile["id"]),
    ).fetchone()
    return render_template(
        "faculty/dashboard.html", profile=profile, stats=stats
    )
