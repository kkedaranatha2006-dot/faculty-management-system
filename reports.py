import csv
import io

from flask import Blueprint, Response, render_template

from auth import current_user, role_required
from database import get_db


reports_bp = Blueprint("reports", __name__, url_prefix="/hod/reports")


def _summary_rows(hod_id):
    return get_db().execute(
        "SELECT f.id, f.name, f.department, f.designation, "
        "COUNT(DISTINCT w.id) AS subject_count, "
        "COALESCE(SUM(w.hours), 0) AS total_hours, "
        "COUNT(DISTINCT d.id) AS duty_count "
        "FROM faculty AS f "
        "LEFT JOIN workload AS w ON w.faculty_id = f.id "
        "LEFT JOIN duties AS d ON d.faculty_id = f.id "
        "WHERE f.owner_hod_id = ? "
        "GROUP BY f.id ORDER BY f.name COLLATE NOCASE",
        (hod_id,),
    ).fetchall()


@reports_bp.get("/")
@role_required("HOD")
def hod_reports():
    rows = _summary_rows(current_user()["id"])
    return render_template("hod/reports.html", rows=rows)


@reports_bp.get("/export.csv")
@role_required("HOD")
def export_csv():
    rows = _summary_rows(current_user()["id"])
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Faculty Name", "Department", "Designation", "Subjects Assigned", "Weekly Hours", "Dept Duties"])
    for r in rows:
        writer.writerow([r["name"], r["department"], r["designation"], r["subject_count"], r["total_hours"], r["duty_count"]])
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=faculty_workload_report.csv"},
    )
