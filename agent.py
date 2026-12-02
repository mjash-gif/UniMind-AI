import json
import os
import re
import time

from dotenv import load_dotenv
from google import genai

from database import get_database_schema
from sql_engine import execute_readonly_query


# ------------------------------------------------------------
# Configuration
# ------------------------------------------------------------

load_dotenv()
API_KEY = os.getenv("GEMINI_API_KEY")
MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

MAX_QUERIES = 3
MAX_RETRIES = 2
DETAIL_LIMIT = 100

if not API_KEY:
    raise ValueError("Gemini API key not found. Check your .env file.")

client = genai.Client(api_key=API_KEY)

VALID_LEVELS = {
    "department", "student", "student_course", "course", "university", "other"
}


# ------------------------------------------------------------
# Helpers
# ------------------------------------------------------------

def clean_json(value):
    """Extract the JSON object from Gemini output, including fenced responses."""
    value = (value or "").strip()
    value = re.sub(r"^```(?:json)?\\s*", "", value, flags=re.IGNORECASE)
    value = re.sub(r"\\s*```$", "", value)
    start = value.find("{")
    end = value.rfind("}")
    if start >= 0 and end > start:
        value = value[start:end + 1]
    return value.strip()


def parse_plan_json(response_text):
    """Parse Gemini's plan and retry once when it returns invalid JSON."""
    raw = clean_json(response_text)
    try:
        return json.loads(raw)
    except json.JSONDecodeError as first_error:
        repair_prompt = f"""
The following response was intended to be JSON but is invalid.
Fix JSON syntax only. Preserve all meaning, SQL, and values.
Return exactly one valid JSON object and no Markdown.

INVALID RESPONSE:
{raw}

PARSER ERROR:
{first_error}
"""
        repaired_response = client.models.generate_content(
            model=MODEL_NAME,
            contents=repair_prompt,
        )
        repaired_raw = clean_json(repaired_response.text)
        try:
            return json.loads(repaired_raw)
        except json.JSONDecodeError as second_error:
            raise ValueError(
                "Gemini returned invalid JSON twice while creating the SQL plan. "
                f"First parse error: {first_error}. Second parse error: {second_error}"
            ) from second_error


def add_step(steps, name, detail, status="completed", duration_ms=None):
    item = {"step": name, "status": status, "detail": detail}
    if duration_ms is not None:
        item["execution_time_ms"] = round(float(duration_ms), 2)
    steps.append(item)


def _history_text(history):
    # Keep conversational context, but cap its size.
    return json.dumps((history or [])[-8:], ensure_ascii=False, default=str)


def _normalise_sql(sql):
    sql = (sql or "").strip()
    sql = re.sub(r"^```(?:sql)?\s*|\s*```$", "", sql, flags=re.IGNORECASE)
    return sql.strip().rstrip(";").strip()


def _level_rules(level):
    return {
        "department": (
            "Department-level: output one row per department. Group by department only "
            "(plus no extra student/course identifiers). Do not select student_id, "
            "full_name, email, or course_id."
        ),
        "student": (
            "Student-level overall: output one row per student. Group by student_id "
            "and student identity fields. Do not group by course_id unless the user "
            "explicitly asks for per-course attendance."
        ),
        "student_course": (
            "Student-course level: output one row per student per course. Group by "
            "student_id and course_id (and display names as needed)."
        ),
        "course": (
            "Course-level: output one row per course. Group by course_id/course_name. "
            "Do not include student identifiers or names."
        ),
        "university": (
            "University-level: output one overall row. Do not GROUP BY department, "
            "student, or course."
        ),
        "other": "Choose the minimum grouping needed to answer the user's exact request."
    }.get(level, "Choose the minimum grouping needed to answer the user's exact request.")


# ------------------------------------------------------------
# SQL planning
# ------------------------------------------------------------

def generate_query_plan(question, conversation_history=None):
    """Ask Gemini for an explicit aggregation-aware investigation plan."""
    schema = get_database_schema()

    prompt = f"""
You are UniMind AI's SQL planning engine. Plan database queries from the supplied
SQLite schema. You must identify every distinct information request in the user's message.
Split compound/numbered requests into separate independent SQL investigations.
Infer the aggregation level separately for EACH query before writing SQL.

SCHEMA:
{json.dumps(schema, indent=2)}

RECENT CONVERSATION:
{_history_text(conversation_history)}

CURRENT QUESTION:
{question}

VALID aggregation_level for EACH query:
- department: one row per department
- student: one row per student, aggregating all their courses/attendance
- student_course: one row per student in each individual course
- course: one row per course
- university: one overall university result
- other: another clearly justified grain

PLANNING REQUIREMENTS:
1. Follow-up questions inherit the prior analysis grain unless the user changes it.
   A follow-up such as "Now show only MCA students" should retain the prior metric
   and grain while applying department='MCA', unless the wording clearly requests
   individual student rows.
2. For attendance always use the weighted formula:
   SUM(classes_attended) * 100.0 / NULLIF(SUM(total_classes), 0)
   Never AVG(row-level percentages).
3. For department analysis, GROUP BY department only; never include student/course IDs.
4. For student overall attendance, aggregate across all courses per student.
5. For student-course analysis, GROUP BY student_id and course_id.
6. For course analysis, GROUP BY course_id (and course_name).
7. For university overall attendance, no GROUP BY.
8. Prevent join fan-out. Attendance is at student-course grain. Do not join raw
   assessments or fee_payments into attendance aggregations. If multiple fact tables
   are needed, aggregate each fact table independently in CTEs before joining.
9. Use only actual tables/columns in schema. Use only SELECT or WITH.
10. Avoid student names, IDs and emails unless explicitly requested or required
    by student-level output. Do not expose emails.
11. Do not add arbitrary LIMIT to aggregate comparisons. For detailed lists use LIMIT
    {DETAIL_LIMIT}; for top/bottom rankings use an appropriate LIMIT.
12. Generate one query for EACH distinct requested task, up to {MAX_QUERIES}.
    Do not answer a task using results from a different task's query.
13. Each query object MUST include its own aggregation_level and purpose.
14. No hardcoded values, answers, or assumed department names.
15. If there are more than {MAX_QUERIES} distinct tasks, prioritize in message order
    and explicitly mention omitted tasks in the analysis_type.
16. If the question is ambiguous or not answerable, return a clarification and no SQL.

Return ONLY valid JSON:
{{
  "clarification": null,
  "analysis_type": "short description of the investigation",
  "queries": [
    {{"purpose": "task 1", "aggregation_level": "department", "sql": "SELECT ..."}},
    {{"purpose": "task 2", "aggregation_level": "course", "sql": "SELECT ..."}}
  ]
}}
For clarification:
{{
  "clarification": "question to ask",
  "aggregation_level": "other",
  "analysis_type": "clarification",
  "queries": []
}}
"""
    response = client.models.generate_content(model=MODEL_NAME, contents=prompt)
    data = parse_plan_json(response.text)

    if not isinstance(data, dict):
        raise ValueError("Gemini returned an invalid query plan.")

    default_level = str(data.get("aggregation_level", "other")).lower().strip()
    if default_level not in VALID_LEVELS:
        default_level = "other"

    queries = data.get("queries", [])
    if not isinstance(queries, list):
        raise ValueError("Gemini returned an invalid queries list.")
    if len(queries) > MAX_QUERIES:
        raise ValueError(f"Plan exceeded the {MAX_QUERIES}-query limit.")

    cleaned = []
    for item in queries:
        if not isinstance(item, dict) or not isinstance(item.get("sql"), str):
            raise ValueError("Each planned query must contain SQL.")
        item_level = str(item.get("aggregation_level", default_level)).lower().strip()
        if item_level not in VALID_LEVELS:
            raise ValueError(f"Unsupported aggregation level for query: {item_level}")
        cleaned.append({
            "purpose": str(item.get("purpose") or "Database investigation"),
            "aggregation_level": item_level,
            "sql": _normalise_sql(item["sql"])
        })

    return {
        "clarification": data.get("clarification"),
        "aggregation_level": cleaned[0]["aggregation_level"] if cleaned else default_level,
        "analysis_type": str(data.get("analysis_type") or "database investigation"),
        "queries": cleaned
    }


def validate_query_for_grain(sql, aggregation_level):
    """
    Deterministic guard against common grain mistakes.
    SQLite authorizer/read-only checks remain enforced by sql_engine.py.
    """
    normalized = re.sub(r"\s+", " ", (sql or "").lower())
    if not re.match(r"^(select|with)\b", normalized):
        return False, "Only SELECT or WITH queries are allowed."

    # Attendance must be weighted from underlying class counts. Allow
    # qualified column names (a.classes_attended) and harmless whitespace.
    reads_attendance = bool(re.search(r"\battendance\b", normalized))
    calculates_attendance = (
        "attendance_percentage" in normalized
        or "attendance_percent" in normalized
        or "classes_attended" in normalized
    )
    if reads_attendance and calculates_attendance:
        attended_sum = re.search(
            r"sum\s*\(\s*(?:[a-z_]\w*\s*\.\s*)?classes_attended\s*\)",
            normalized,
        )
        total_sum = re.search(
            r"sum\s*\(\s*(?:[a-z_]\w*\s*\.\s*)?total_classes\s*\)",
            normalized,
        )
        if not attended_sum or not total_sum:
            return False, (
                "Attendance must use weighted sums of classes_attended "
                "and total_classes, not AVG or a row-level percentage."
            )
        if "avg(" in normalized:
            return False, "Do not average row-level attendance percentages."

    group_match = re.search(r"\bgroup\s+by\b(.*?)(?:\border\s+by\b|\blimit\b|$)", normalized)
    group_clause = group_match.group(1) if group_match else ""
    has_group = bool(group_match)

    if aggregation_level == "university" and has_group:
        return False, "University-level output must be one overall aggregate row without GROUP BY."

    if aggregation_level == "department":
        if not has_group or "department" not in group_clause:
            return False, "Department-level output must GROUP BY department."
        if re.search(r"\b(student_id|full_name|email|course_id|course_name)\b", group_clause):
            return False, "Department-level grouping must not include student or course identifiers."

    if aggregation_level == "course":
        if not has_group or "course_id" not in group_clause:
            return False, "Course-level output must GROUP BY course_id."
        if re.search(r"\b(student_id|full_name|email)\b", group_clause):
            return False, "Course-level grouping must not include student identifiers."

    if aggregation_level == "student_course":
        if not has_group or "student_id" not in group_clause or "course_id" not in group_clause:
            return False, "Student-course output must GROUP BY both student_id and course_id."

    if aggregation_level == "student":
        if not has_group or "student_id" not in group_clause:
            return False, "Student-level output must GROUP BY student_id."
        if "course_id" in group_clause:
            return False, "Overall student attendance must not be split by course."

    return True, None


# ------------------------------------------------------------
# SQL repair
# ------------------------------------------------------------

def repair_sql(question, failed_sql, error, aggregation_level, conversation_history=None):
    schema = get_database_schema()
    prompt = f"""
Repair this failed read-only SQLite SQL query while preserving the question's
aggregation grain.

SCHEMA:
{json.dumps(schema, indent=2)}

QUESTION: {question}
REQUIRED AGGREGATION LEVEL: {aggregation_level}
GRAIN RULE: {_level_rules(aggregation_level)}
FAILED SQL: {failed_sql}
ERROR: {error}
RECENT CONVERSATION: {_history_text(conversation_history)}

Use only real schema columns. SELECT/WITH only. Avoid fact-table join fan-out.
For attendance use SUM(classes_attended)*100.0/NULLIF(SUM(total_classes),0).
Return only one SQL statement, no Markdown.
"""
    response = client.models.generate_content(model=MODEL_NAME, contents=prompt)
    return _normalise_sql(response.text)


# ------------------------------------------------------------
# Result validation and explanation
# ------------------------------------------------------------

def validate_result_shape(question, level, query_record):
    """Check result shape against requested grain before producing an answer."""
    if not query_record.get("success"):
        return False, "The SQL query did not execute successfully."
    cols = [str(c).lower() for c in query_record.get("columns", [])]
    rows = query_record.get("rows", [])

    if level == "department" and not any("department" in c for c in cols):
        return False, "Department-level result is missing its department dimension."
    if level == "course" and not any("course" in c for c in cols):
        return False, "Course-level result is missing its course dimension."
    if level in ("student", "student_course") and not any("student_id" in c for c in cols):
        return False, "Student-level result is missing student_id."
    if level == "student_course" and not any("course_id" in c for c in cols):
        return False, "Student-course result is missing course_id."
    if level == "university" and len(rows) > 1:
        return False, "University-level query returned multiple rows instead of one overall result."

    # Empty results are valid SQL results, not a backend failure.
    return True, None


def explain_results(question, query_results, aggregation_level):
    successful = [q for q in query_results if q.get("success")]
    if not successful:
        return "I could not retrieve matching database records."

    context = [{
        "purpose": q["purpose"],
        "aggregation_level": q.get("aggregation_level", aggregation_level),
        "success": q.get("success", False),
        "sql": q.get("sql"),
        "columns": q.get("columns", []),
        "rows": q.get("rows", []),
        "row_count": q.get("row_count", 0),
        "truncated": q.get("truncated", False),
        "error": q.get("error"),
    } for q in query_results]

    prompt = f"""
You are UniMind AI. Answer EVERY distinct part of the user's question using ONLY
the actual database results below. Each result has its own aggregation grain.
Never use one query's rows to answer a different task.

QUESTION:
{question}

EXECUTED SQL RESULTS:
{json.dumps(context, indent=2, default=str)}

Rules:
- Address each query purpose separately, in the same order as the user's requests.
- If a query has success=false, clearly say that task could not be completed and
  briefly report its error without inventing an answer.
- If a successful query has empty rows, explicitly say no matching records were found.
- Do not invent or infer unreturned records.
- Quote exact numerical values from returned rows only.
- If rows are empty, explicitly say no matching records were found.
- If truncated, say the displayed result is limited.
- Distinguish overall student attendance from student attendance in individual courses.
- Do not claim a returned top/bottom row is globally highest/lowest unless the SQL
  itself ranked the complete relevant population before limiting.
- Keep the response concise and explain the unit/percentage.
"""
    response = client.models.generate_content(model=MODEL_NAME, contents=prompt)
    return (response.text or "").strip()


# ------------------------------------------------------------
# Main agent
# ------------------------------------------------------------

def process_question(question, conversation_history=None):
    start = time.perf_counter()
    steps = []
    query_history = []

    response_data = {
        "success": False,
        "answer": "",
        "sql": None,
        "columns": [],
        "rows": [],
        "row_count": 0,
        "truncated": False,
        "queries": query_history,
        "agent_steps": steps,
        "steps": steps,
        "execution_time_ms": 0,
        "error": None,
        "aggregation_level": None
    }

    try:
        if not isinstance(question, str) or not question.strip():
            response_data.update(answer="Please enter a question.", error="Empty question")
            return response_data

        question = question.strip()
        t0 = time.perf_counter()
        schema = get_database_schema()
        add_step(steps, "Schema inspection",
                 f"Inspected {len(schema)} database tables.",
                 duration_ms=(time.perf_counter() - t0) * 1000)

        add_step(steps, "Question interpretation and SQL planning",
                 "Gemini is identifying the requested analysis grain and planning SQL.",
                 "running")
        t0 = time.perf_counter()
        plan = generate_query_plan(question, conversation_history)
        steps[-1]["status"] = "completed"
        steps[-1]["execution_time_ms"] = round((time.perf_counter() - t0) * 1000, 2)

        level = plan["aggregation_level"]
        response_data["aggregation_level"] = level

        if plan["clarification"]:
            response_data.update(success=True, answer=plan["clarification"])
            add_step(steps, "Clarification",
                     "The planner requested additional information before querying.")
            return response_data

        if not plan["queries"]:
            raise ValueError("Gemini did not generate a database query.")

        for index, item in enumerate(plan["queries"], start=1):
            purpose = item["purpose"]
            sql = item["sql"]
            query_level = item.get("aggregation_level", level)

            add_step(steps, f"SQL validation {index}",
                     f"Checking SQL safety and {query_level}-level aggregation.")
            valid, reason = validate_query_for_grain(sql, query_level)
            validation_attempt = 0
            while not valid and validation_attempt < MAX_RETRIES:
                add_step(
                    steps,
                    f"SQL validation repair {index}",
                    f"Generated SQL did not meet the required grain/formula ({reason}); asking Gemini to repair it.",
                    "running",
                )
                sql = repair_sql(
                    question, sql, reason, query_level, conversation_history
                )
                validation_attempt += 1
                valid, reason = validate_query_for_grain(sql, query_level)
                steps[-1]["status"] = "completed" if valid else "failed"

            if not valid:
                failure = f"SQL aggregation validation failed: {reason}"
                add_step(steps, f"SQL validation {index}",
                         f"Rejected this task after {validation_attempt} repair attempt(s): {reason}",
                         "failed")
                query_history.append({
                    "purpose": purpose,
                    "aggregation_level": query_level,
                    "sql": sql,
                    "success": False,
                    "columns": [],
                    "rows": [],
                    "row_count": 0,
                    "execution_time_ms": 0,
                    "truncated": False,
                    "error": failure,
                })
                continue

            add_step(steps, f"SQL validation {index}",
                     f"SQL passed safety-grain checks for {query_level}-level aggregation.")

            execution = None
            for attempt in range(MAX_RETRIES + 1):
                t0 = time.perf_counter()
                execution = execute_readonly_query(sql)
                duration = execution.get("execution_time_ms",
                                         (time.perf_counter() - t0) * 1000)

                if execution.get("success"):
                    break

                if attempt < MAX_RETRIES:
                    add_step(steps, "SQL error correction",
                             f"Attempting SQL repair {attempt + 1} after database error.",
                             "running")
                    repaired = repair_sql(question, sql, execution.get("error"),
                                          query_level, conversation_history)
                    valid, reason = validate_query_for_grain(repaired, query_level)
                    if not valid:
                        sql = repaired
                        execution = {
                            "success": False, "columns": [], "rows": [],
                            "row_count": 0, "truncated": False,
                            "execution_time_ms": duration,
                            "error": f"Repaired SQL failed validation: {reason}"
                        }
                        break
                    sql = repaired
                    steps[-1]["status"] = "completed"

            record = {
                "purpose": purpose,
                "aggregation_level": query_level,
                "sql": sql,
                "success": bool(execution.get("success")),
                "columns": execution.get("columns", []),
                "rows": execution.get("rows", []),
                "row_count": execution.get("row_count", 0),
                "execution_time_ms": execution.get("execution_time_ms", 0),
                "truncated": execution.get("truncated", False),
                "error": execution.get("error")
            }
            query_history.append(record)

            add_step(steps, f"Database query {index}",
                     (f"{purpose}: retrieved {record['row_count']} rows."
                      if record["success"] else f"{purpose} failed: {record['error']}"),
                     "completed" if record["success"] else "failed",
                     record["execution_time_ms"])

            if record["success"]:
                ok, shape_error = validate_result_shape(question, query_level, record)
                if not ok:
                    record["success"] = False
                    record["error"] = shape_error
                    add_step(steps, f"Result validation {index}", shape_error, "failed")
                else:
                    add_step(steps, f"Result validation {index}",
                             "Returned columns and row count match the planned aggregation grain.")

        successful = [q for q in query_history if q["success"]]
        if not successful:
            raise RuntimeError("No query produced a validated result.")

        # One primary query is the source of the top-level SQL/rows. Multiple
        # query records remain separately available in `queries`.
        primary = successful[0]
        # The top-level fields remain the first successful query for older frontend
        # components; the complete multi-query result set is in `queries`.

        add_step(steps, "Result analysis",
                 "Generating a grounded explanation from the validated query results.",
                 "running")
        t0 = time.perf_counter()
        answer = explain_results(question, query_history, level)
        steps[-1]["status"] = "completed"
        steps[-1]["execution_time_ms"] = round((time.perf_counter() - t0) * 1000, 2)

        response_data.update({
            "success": True,
            "answer": answer,
            "sql": primary["sql"],
            "columns": primary["columns"],
            "rows": primary["rows"],
            "row_count": primary["row_count"],
            "truncated": primary["truncated"],
            "error": None
        })
        add_step(steps, "Response preparation",
                 "Prepared the answer, primary SQL, returned records and query history.")

    except Exception as error:
        response_data["success"] = False
        response_data["answer"] = (
            "UniMind AI could not safely complete this request. "
            "Please rephrase the question or try again."
        )
        response_data["error"] = str(error)
        add_step(steps, "Agent error", str(error), "failed")

    finally:
        response_data["execution_time_ms"] = round(
            (time.perf_counter() - start) * 1000, 2
        )

    return response_data


if __name__ == "__main__":
    print("\\n========== UNIMIND AI ==========")
    history = []
    while True:
        question = input("\\nAsk a university question (type exit to quit): ")
        if question.strip().lower() == "exit":
            break
        result = process_question(question, history)
        print("\\n========== AGENT ACTIVITY ==========")
        for step in result["agent_steps"]:
            print(f"[{step['status'].upper()}] {step['step']}: {step['detail']}")
        print("\\n========== FINAL ANSWER ==========")
        print(result["answer"])
        print("\\n========== PRIMARY SQL ==========")
        print(result["sql"])
        print("\\n========== ACTUAL DATABASE RECORDS ==========")
        for row in result["rows"]:
            print(row)
        print("\\n========== EXECUTION TIME ==========")
        print(result["execution_time_ms"], "ms")
        if result["error"]:
            print("ERROR:", result["error"])
        history.extend([
            {"role": "user", "content": question},
            {"role": "assistant", "content": result["answer"]}
        ])
