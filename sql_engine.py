
import sqlite3
import time

from database import get_connection


MAX_ROWS = 200
QUERY_TIMEOUT_SECONDS = 5


def execute_readonly_query(sql):
    """
    Safely execute a read-only SQL query.

    Returns a structured dictionary for frontend integration.
    """

    start_time = time.perf_counter()

    result = {
        "success": False,
        "columns": [],
        "rows": [],
        "row_count": 0,
        "execution_time_ms": 0,
        "truncated": False,
        "error": None
    }

    connection = None

    try:
        if not isinstance(sql, str) or not sql.strip():
            raise ValueError("SQL query cannot be empty.")

        connection = get_connection()

        # Enforce read-only operations at SQLite level.
        connection.execute("PRAGMA query_only = ON")

        # Limit query execution time.
        connection.set_progress_handler(
            lambda: int(
                time.perf_counter() - start_time
                > QUERY_TIMEOUT_SECONDS
            ),
            1000
        )

        # Allow only read-related SQLite operations.
        allowed_actions = {
            sqlite3.SQLITE_SELECT,
            sqlite3.SQLITE_READ,
            sqlite3.SQLITE_FUNCTION,
            sqlite3.SQLITE_RECURSIVE
            if hasattr(sqlite3, "SQLITE_RECURSIVE")
            else -1
        }

        def authorizer(action, arg1, arg2, database, trigger):
            if action in allowed_actions:
                return sqlite3.SQLITE_OK

            return sqlite3.SQLITE_DENY

        connection.set_authorizer(authorizer)

        cursor = connection.cursor()

        # Execute exactly one SQL statement.
        cursor.execute(sql)

        if cursor.description is None:
            raise ValueError("Query did not return tabular results.")

        result["columns"] = [
            column[0] for column in cursor.description
        ]

        # Fetch one extra row to detect truncation.
        rows = cursor.fetchmany(MAX_ROWS + 1)

        result["truncated"] = len(rows) > MAX_ROWS
        rows = rows[:MAX_ROWS]

        # Convert SQLite values into JSON-friendly values.
        result["rows"] = [
            [
                value.isoformat()
                if hasattr(value, "isoformat")
                else value
                for value in row
            ]
            for row in rows
        ]

        result["row_count"] = len(result["rows"])
        result["success"] = True

    except sqlite3.Error as error:
        result["error"] = str(error)

    except Exception as error:
        result["error"] = str(error)

    finally:
        if connection is not None:
            connection.close()

        result["execution_time_ms"] = round(
            (time.perf_counter() - start_time) * 1000,
            2
        )

    return result
