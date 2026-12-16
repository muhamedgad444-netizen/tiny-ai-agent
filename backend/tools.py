# tools.py - every tool the agent can use lives in this one file.
#
# Rules for every tool:
#   1. Take simple arguments (str / int).
#   2. Return a plain dict.
#   3. If something goes wrong, return {"error": "..."} instead of crashing,
#      so the model can read the error and explain it to the user.
#
# The docstring and type hints of each function are sent to Gemini, which
# uses them to decide WHEN to call the tool and WHAT arguments to pass.

import ast
import contextlib
import json
import operator
import sqlite3
from datetime import datetime
from zoneinfo import ZoneInfo

DB_FILE = "agent.db"


# =====================================================================
# Database helpers (SQLite)
# =====================================================================

def get_db():
    # Step 1: open the SQLite file (it is created automatically if missing)
    conn = sqlite3.connect(DB_FILE)
    # Step 2: let us read columns by name, e.g. row["label"], instead of row[1]
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    # Step 1: open the database (closing() ensures Windows releases the file handle)
    with contextlib.closing(get_db()) as conn:
        # Step 2: create the alarms table (only if it does not exist yet)
        conn.execute(
            """CREATE TABLE IF NOT EXISTS alarms (
                   id INTEGER PRIMARY KEY AUTOINCREMENT,
                   time_str TEXT NOT NULL,
                   label TEXT NOT NULL,
                   created_at TEXT NOT NULL
               )"""
        )
        # Step 3: create the notes table
        conn.execute(
            """CREATE TABLE IF NOT EXISTS notes (
                   id INTEGER PRIMARY KEY AUTOINCREMENT,
                   title TEXT NOT NULL,
                   content TEXT NOT NULL,
                   created_at TEXT NOT NULL
               )"""
        )
        # Step 4: create the messages table (persistent chat history)
        conn.execute(
            """CREATE TABLE IF NOT EXISTS messages (
                   id INTEGER PRIMARY KEY AUTOINCREMENT,
                   role TEXT NOT NULL,
                   text TEXT NOT NULL,
                   tool_trace TEXT NOT NULL DEFAULT '[]',
                   latency_ms REAL,
                   hit_max_steps INTEGER NOT NULL DEFAULT 0,
                   created_at TEXT NOT NULL
               )"""
        )
        # Step 5: save the changes
        conn.commit()


def now_text():
    # Small helper: current local time as text, used for "created_at" columns
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# =====================================================================
# Tool 1: calculate  (safe math, NO eval())
# =====================================================================

# Step 1: a whitelist. Only these operators are allowed - anything else is rejected.
OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Pow: operator.pow,
    ast.Mod: operator.mod,
    ast.USub: operator.neg,   # unary minus:  -5
    ast.UAdd: operator.pos,   # unary plus:   +5
}


def eval_node(node):
    # A number like 5 or 3.14 -> return it (bool is excluded: True would count as 1)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) \
            and not isinstance(node.value, bool):
        return node.value

    # Two numbers with an operator between them, e.g. 2 + 3
    if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
        left = eval_node(node.left)     # recursion handles nested parentheses
        right = eval_node(node.right)
        # Safety: stop things like 9 ** 9 ** 9 from freezing the server
        if isinstance(node.op, ast.Pow) and abs(right) > 100:
            raise ValueError("Exponent too large (max 100)")
        return OPERATORS[type(node.op)](left, right)

    # A sign in front of one number, e.g. -5
    if isinstance(node, ast.UnaryOp) and type(node.op) in OPERATORS:
        return OPERATORS[type(node.op)](eval_node(node.operand))

    # Anything else (function calls, variable names, strings...) is blocked
    raise ValueError("Only numbers and + - * / // ** % ( ) are allowed")


def calculate(expression: str) -> dict:
    """Safely calculate a math expression such as "(2 + 3) * 4 ** 2".
    Supports + - * / // ** % and parentheses. Note: % is MODULO, not percent,
    so write 15 percent of 200 as 0.15 * 200."""
    try:
        # Step 2: turn the text into a syntax tree (parsing never runs the code)
        tree = ast.parse(expression.strip(), mode="eval")
        # Step 3: walk the tree and compute the answer ourselves
        value = eval_node(tree.body)
        return {"expression": expression, "result": value}
    except ZeroDivisionError:
        return {"error": "Division by zero is not allowed"}
    except (SyntaxError, ValueError, OverflowError) as e:
        return {"error": f"Invalid expression: {e}"}


# =====================================================================
# Tool 2: get_current_time
# =====================================================================

def get_current_time(timezone: str = "Africa/Cairo") -> dict:
    """Get the current date, weekday and time in an IANA timezone,
    for example "Africa/Cairo" or "America/New_York"."""
    try:
        # Step 1: look up the timezone and ask for "now" in it
        now = datetime.now(ZoneInfo(timezone))
    except Exception:
        return {"error": f"Unknown timezone '{timezone}'. Try 'Africa/Cairo' or 'Europe/London'."}

    # Step 2: return easy-to-read pieces the model can reuse for set_alarm
    return {
        "timezone": timezone,
        "date": now.strftime("%Y-%m-%d"),
        "weekday": now.strftime("%A"),
        "time": now.strftime("%H:%M"),
        "full": now.strftime("%Y-%m-%d %H:%M"),
    }


# =====================================================================
# Tools 3-5: alarms (stored in SQLite)
# =====================================================================

def set_alarm(time_str: str, label: str) -> dict:
    """Save an alarm. time_str must be "YYYY-MM-DD HH:MM" (24-hour clock),
    or just "HH:MM" for a daily alarm. label is a short description."""
    # Step 1: check the time format and zero-pad it so we never store garbage
    normalized = None
    cleaned = time_str.strip()
    for fmt in ("%Y-%m-%d %H:%M", "%H:%M"):
        try:
            parsed = datetime.strptime(cleaned, fmt)
            normalized = parsed.strftime(fmt)
            break
        except ValueError:
            pass
    if normalized is None:
        return {"error": "time_str must look like '2026-12-15 14:30' or '14:30'"}

    # Step 2: insert the row
    with contextlib.closing(get_db()) as conn:
        cursor = conn.execute(
            "INSERT INTO alarms (time_str, label, created_at) VALUES (?, ?, ?)",
            (normalized, label, now_text()),
        )
        conn.commit()
        alarm_id = cursor.lastrowid   # the id SQLite just gave the new row

    # Step 3: tell the model what was saved
    return {"status": "saved", "id": alarm_id, "time_str": normalized, "label": label}


def list_alarms() -> dict:
    """List all saved alarms, soonest first."""
    with contextlib.closing(get_db()) as conn:
        rows = conn.execute("SELECT id, time_str, label FROM alarms ORDER BY time_str").fetchall()
    # Convert sqlite3.Row objects into plain dicts so they become JSON
    return {"alarms": [dict(row) for row in rows]}


def delete_alarm(alarm_id: int) -> dict:
    """Delete one alarm by its numeric id (use list_alarms to find ids)."""
    try:
        numeric_id = int(alarm_id)
    except (TypeError, ValueError):
        return {"error": f"Invalid alarm_id '{alarm_id}'. Must be an integer."}

    with contextlib.closing(get_db()) as conn:
        cursor = conn.execute("DELETE FROM alarms WHERE id = ?", (numeric_id,))
        conn.commit()
        deleted = cursor.rowcount   # how many rows were removed: 0 or 1

    if deleted == 0:
        return {"error": f"No alarm with id {numeric_id}"}
    return {"status": "deleted", "id": numeric_id}


# =====================================================================
# Tools 6-9: notes (stored in SQLite)
# =====================================================================

def save_note(title: str, content: str) -> dict:
    """Save a note with a short title and its content."""
    with contextlib.closing(get_db()) as conn:
        cursor = conn.execute(
            "INSERT INTO notes (title, content, created_at) VALUES (?, ?, ?)",
            (title, content, now_text()),
        )
        conn.commit()
        note_id = cursor.lastrowid
    return {"status": "saved", "id": note_id, "title": title}


def list_notes() -> dict:
    """List all saved notes, newest first."""
    with contextlib.closing(get_db()) as conn:
        rows = conn.execute(
            "SELECT id, title, content, created_at FROM notes ORDER BY id DESC"
        ).fetchall()
    return {"notes": [dict(row) for row in rows]}


def search_notes(keyword: str) -> dict:
    """Search saved notes where the title or content contains a keyword (case-insensitive)."""
    cleaned = keyword.strip()
    if not cleaned:
        return {"error": "Keyword cannot be empty"}

    pattern = f"%{cleaned}%"
    with contextlib.closing(get_db()) as conn:
        rows = conn.execute(
            """SELECT id, title, content, created_at
               FROM notes
               WHERE LOWER(title) LIKE LOWER(?) OR LOWER(content) LIKE LOWER(?)
               ORDER BY id DESC""",
            (pattern, pattern),
        ).fetchall()
    return {"keyword": cleaned, "notes": [dict(row) for row in rows]}


def delete_note(note_id: int) -> dict:
    """Delete one note by its numeric id (use list_notes or search_notes to find ids)."""
    try:
        numeric_id = int(note_id)
    except (TypeError, ValueError):
        return {"error": f"Invalid note_id '{note_id}'. Must be an integer."}

    with contextlib.closing(get_db()) as conn:
        cursor = conn.execute("DELETE FROM notes WHERE id = ?", (numeric_id,))
        conn.commit()
        deleted = cursor.rowcount

    if deleted == 0:
        return {"error": f"No note with id {numeric_id}"}
    return {"status": "deleted", "id": numeric_id}


# =====================================================================
# Persistent chat history helpers (used by main.py, not Gemini tools)
# =====================================================================

def save_message(
    role: str,
    text: str,
    tool_trace: list | None = None,
    latency_ms: float | None = None,
    hit_max_steps: bool = False,
) -> dict:
    """Save one chat message (user or model) to SQLite so chat survives reloads."""
    trace_json = json.dumps(tool_trace or [])
    created_at = now_text()
    with contextlib.closing(get_db()) as conn:
        cursor = conn.execute(
            """INSERT INTO messages (role, text, tool_trace, latency_ms, hit_max_steps, created_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (role, text, trace_json, latency_ms, 1 if hit_max_steps else 0, created_at),
        )
        conn.commit()
        msg_id = cursor.lastrowid
    return {"id": msg_id, "role": role, "text": text, "created_at": created_at}


def list_messages(limit: int = 50) -> list[dict]:
    """Return the newest `limit` chat messages in chronological (oldest-first) order."""
    with contextlib.closing(get_db()) as conn:
        rows = conn.execute(
            """SELECT id, role, text, tool_trace, latency_ms, hit_max_steps, created_at
               FROM (
                   SELECT id, role, text, tool_trace, latency_ms, hit_max_steps, created_at
                   FROM messages
                   ORDER BY id DESC
                   LIMIT ?
               )
               ORDER BY id ASC""",
            (limit,),
        ).fetchall()

    messages = []
    for row in rows:
        try:
            trace = json.loads(row["tool_trace"]) if row["tool_trace"] else []
        except ValueError:
            trace = []
        messages.append({
            "id": row["id"],
            "role": row["role"],
            "text": row["text"],
            "tool_trace": trace,
            "latency_ms": row["latency_ms"],
            "hit_max_steps": bool(row["hit_max_steps"]),
            "created_at": row["created_at"],
        })
    return messages


def get_recent_history(max_turns: int = 5) -> list[dict]:
    """Return the last `max_turns` pairs (user + model) formatted for run_agent()."""
    with contextlib.closing(get_db()) as conn:
        rows = conn.execute(
            """SELECT role, text
               FROM (
                   SELECT id, role, text
                   FROM messages
                   ORDER BY id DESC
                   LIMIT ?
               )
               ORDER BY id ASC""",
            (max_turns * 2,),
        ).fetchall()
    return [{"role": row["role"], "text": row["text"]} for row in rows]


def clear_messages() -> dict:
    """Delete all saved chat messages (alarms and notes stay intact)."""
    with contextlib.closing(get_db()) as conn:
        conn.execute("DELETE FROM messages")
        conn.commit()
    return {"status": "memory cleared"}


# =====================================================================
# The tool registry: tool name -> Python function.
# agent.py uses this dict for BOTH jobs:
#   1. telling Gemini which tools exist
#   2. running the tool Gemini picks
# =====================================================================

TOOLS = {
    "calculate": calculate,
    "get_current_time": get_current_time,
    "set_alarm": set_alarm,
    "list_alarms": list_alarms,
    "delete_alarm": delete_alarm,
    "save_note": save_note,
    "list_notes": list_notes,
    "search_notes": search_notes,
    "delete_note": delete_note,
}
