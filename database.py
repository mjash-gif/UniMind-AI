
import sqlite3
from pathlib import Path


# ==========================================
# DATABASE CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data" / "university_intelligence.db"


# ==========================================
# DATABASE CONNECTION
# ==========================================

def get_connection():
    """Create a read-only SQLite database connection."""

    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"Database not found: {DB_PATH}"
        )

    connection = sqlite3.connect(
        f"{DB_PATH.as_uri()}?mode=ro",
        uri=True,
        timeout=5
    )

    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA query_only = ON")

    return connection


# ==========================================
# DATABASE SCHEMA
# ==========================================

def get_database_schema():
    """Retrieve all database tables, columns and relationships."""

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
            AND name NOT LIKE 'sqlite_%'
            ORDER BY name
        """)

        tables = cursor.fetchall()
        schema = {}

        for table in tables:
            table_name = table["name"]

            cursor.execute(
                f'PRAGMA table_info("{table_name}")'
            )

            columns = cursor.fetchall()

            cursor.execute(
                f'PRAGMA foreign_key_list("{table_name}")'
            )

            foreign_keys = cursor.fetchall()

            schema[table_name] = {
                "columns": [
                    {
                        "column": column["name"],
                        "type": column["type"],
                        "primary_key": bool(column["pk"])
                    }
                    for column in columns
                ],
                "relationships": [
                    {
                        "column": fk["from"],
                        "references_table": fk["table"],
                        "references_column": fk["to"]
                    }
                    for fk in foreign_keys
                ]
            }

        return schema

    finally:
        connection.close()


# ==========================================
# TABLE RECORD COUNTS
# ==========================================

def get_table_counts():
    """Return the number of records in every table."""

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
            AND name NOT LIKE 'sqlite_%'
        """)

        tables = cursor.fetchall()
        counts = {}

        for table in tables:
            name = table["name"]

            cursor.execute(
                f'SELECT COUNT(*) FROM "{name}"'
            )

            counts[name] = cursor.fetchone()[0]

        return counts

    finally:
        connection.close()


# ==========================================
# DASHBOARD DATA
# ==========================================

def get_dashboard_data():
    """
    Return department-wise dashboard statistics.

    Student counts, faculty counts and attendance
    are calculated independently to avoid duplicate
    counts caused by database joins.
    """

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            WITH student_stats AS (
                SELECT
                    department,
                    COUNT(DISTINCT student_id) AS students
                FROM students
                GROUP BY department
            ),

            attendance_stats AS (
                SELECT
                    s.department,
                    COALESCE(SUM(a.classes_attended), 0)
                        AS classes_attended,
                    COALESCE(SUM(a.total_classes), 0)
                        AS total_classes
                FROM students s
                LEFT JOIN attendance a
                    ON s.student_id = a.student_id
                GROUP BY s.department
            ),

            faculty_stats AS (
                SELECT
                    department,
                    COUNT(DISTINCT faculty_name) AS faculty
                FROM courses
                GROUP BY department
            )

            SELECT
                st.department,
                st.students,
                COALESCE(f.faculty, 0) AS faculty,
                COALESCE(a.classes_attended, 0)
                    AS classes_attended,
                COALESCE(a.total_classes, 0)
                    AS total_classes

            FROM student_stats st

            LEFT JOIN attendance_stats a
                ON st.department = a.department

            LEFT JOIN faculty_stats f
                ON st.department = f.department

            ORDER BY st.department
        """)

        departments = []

        for row in cursor.fetchall():

            attended = row["classes_attended"]
            total = row["total_classes"]

            attendance = (
                round((attended / total) * 100, 2)
                if total > 0 else None
            )

            departments.append({
                "department": row["department"],
                "students": row["students"],
                "faculty": row["faculty"],
                "classes_attended": attended,
                "total_classes": total,
                "attendance": attendance
            })

        return {
            "departments": departments
        }

    finally:
        connection.close()


# ==========================================
# DATABASE TEST
# ==========================================

if __name__ == "__main__":

    print("\n========== UNIMIND AI ==========")
    print("University Database Connection Test")

    print("\nDATABASE SCHEMA:")

    schema = get_database_schema()

    for table, details in schema.items():

        print(f"\nTable: {table}")

        for column in details["columns"]:
            print(
                f"  - {column['column']} "
                f"({column['type']})"
            )

        for relationship in details["relationships"]:
            print(
                f"  - Relationship: "
                f"{relationship['column']} -> "
                f"{relationship['references_table']}."
                f"{relationship['references_column']}"
            )

    print("\n========== RECORD COUNTS ==========")

    counts = get_table_counts()

    for table, count in counts.items():
        print(f"{table}: {count} records")

    print("\n========== DASHBOARD DATA ==========")

    dashboard = get_dashboard_data()

    for department in dashboard["departments"]:
        print(department)

    print("\nDatabase connection successful!")
