"""Explicit local dashboard reader for isolated frontend development.

Coordinate this payload with the backend teammate. This module never
performs writes, AI inference or arbitrary user-supplied SQL.
"""
import sqlite3
from pathlib import Path
from contextlib import closing

DB_PATH = Path(__file__).resolve().parent / "data" / "university_intelligence.db"

DASHBOARD_SQL = """
WITH departments AS (
    SELECT department FROM students
    UNION
    SELECT department FROM courses
),
student_counts AS (
    SELECT department, COUNT(*) AS students
    FROM students GROUP BY department
),
faculty_counts AS (
    SELECT department, COUNT(DISTINCT faculty_name) AS faculty
    FROM courses GROUP BY department
),
attendance_totals AS (
    SELECT s.department,
           SUM(a.classes_attended) AS classes_attended,
           SUM(a.total_classes) AS total_classes
    FROM attendance AS a
    JOIN students AS s ON a.student_id = s.student_id
    GROUP BY s.department
)
SELECT d.department,
       COALESCE(s.students, 0) AS students,
       COALESCE(f.faculty, 0) AS faculty,
       COALESCE(a.classes_attended, 0) AS classes_attended,
       COALESCE(a.total_classes, 0) AS total_classes,
       100.0 * a.classes_attended / NULLIF(a.total_classes, 0) AS attendance
FROM departments AS d
LEFT JOIN student_counts AS s USING (department)
LEFT JOIN faculty_counts AS f USING (department)
LEFT JOIN attendance_totals AS a USING (department)
ORDER BY d.department
"""

def get_dashboard_data(db_path=DB_PATH):
    """Return one aggregate row per department from the supplied database."""
    path = Path(db_path).resolve()
    if not path.is_file():
        raise FileNotFoundError("Place university_intelligence.db inside the data folder.")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only = ON")
        rows = conn.execute(DASHBOARD_SQL).fetchall()
        return {"departments": [dict(row) for row in rows]}
