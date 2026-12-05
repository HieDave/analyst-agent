"""
Tools the agent can call. Each tool is a plain Python function plus a spec
(name, description, input schema) that tells the model when and how to use it.

Good tool descriptions matter more than clever prompts: the model decides
which tool to call purely from these descriptions.
"""
import os
import sqlite3
import subprocess
import sys
import tempfile

DB_PATH = os.path.abspath("fintech.db")
OUTPUT_DIR = os.path.abspath("outputs")
MAX_ROWS = 200
os.makedirs(OUTPUT_DIR, exist_ok=True)


def get_schema() -> str:
    """Return every table's CREATE statement so the model can write valid SQL."""
    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    rows = con.execute(
        "SELECT sql FROM sqlite_master WHERE type='table'").fetchall()
    sample = con.execute(
        "SELECT MIN(txn_date), MAX(txn_date) FROM daily_transactions").fetchone()
    con.close()
    schema = "\n\n".join(r[0] for r in rows)
    return f"{schema}\n\n-- daily_transactions covers {sample[0]} to {sample[1]}"


def run_sql(query: str) -> str:
    """Run a read-only SQL query. The DB is opened in read-only mode, so
    even if the model writes DELETE or DROP it cannot change anything."""
    try:
        con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
        cur = con.execute(query)
        cols = [c[0] for c in cur.description] if cur.description else []
        rows = cur.fetchmany(MAX_ROWS + 1)
        con.close()
    except Exception as e:
        return f"SQL error: {e}"

    truncated = len(rows) > MAX_ROWS
    rows = rows[:MAX_ROWS]
    lines = [" | ".join(cols)]
    lines += [" | ".join(str(v) for v in r) for r in rows]
    if truncated:
        lines.append(f"... truncated to {MAX_ROWS} rows. Aggregate more in SQL.")
    return "\n".join(lines)


def run_python(code: str) -> str:
    """Run Python in a separate process with a timeout. DB_PATH and
    OUTPUT_DIR are pre-defined. Charts should be saved into OUTPUT_DIR.

    NOTE: a subprocess is not a real sandbox. Fine for a local demo on
    fake data. For anything shared, run this in Docker or a hosted sandbox.
    """
    prelude = (
        "import matplotlib\nmatplotlib.use('Agg')\n"
        f"DB_PATH = {DB_PATH!r}\nOUTPUT_DIR = {OUTPUT_DIR!r}\n"
    )
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(prelude + code)
        path = f.name
    try:
        res = subprocess.run([sys.executable, path], capture_output=True,
                             text=True, timeout=60, cwd=OUTPUT_DIR)
        out = (res.stdout + ("\nSTDERR:\n" + res.stderr if res.stderr else ""))
        return out.strip()[:6000] or "(no output - use print() to see results)"
    except subprocess.TimeoutExpired:
        return "Error: code took longer than 60 seconds."
    finally:
        os.remove(path)


# ---- Specs sent to the model ------------------------------------------------
TOOL_SPECS = [
    {
        "name": "get_schema",
        "description": "Get the database schema (tables, columns, date range). "
                       "Call this first before writing any SQL.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "run_sql",
        "description": "Run a read-only SQLite query against the mobile-money "
                       "database and get the rows back as text. Results are "
                       f"capped at {MAX_ROWS} rows, so aggregate (GROUP BY) in "
                       "SQL rather than pulling raw rows.",
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string",
                                     "description": "A single SQLite SELECT query"}},
            "required": ["query"],
        },
    },
    {
        "name": "run_python",
        "description": "Run Python code for calculations, statistics or charts. "
                       "pandas, numpy, matplotlib and sqlite3 are available. "
                       "The variables DB_PATH and OUTPUT_DIR are pre-defined. "
                       "Save any chart with plt.savefig(os.path.join(OUTPUT_DIR, "
                       "'name.png')). Only printed output is returned to you.",
        "input_schema": {
            "type": "object",
            "properties": {"code": {"type": "string"}},
            "required": ["code"],
        },
    },
]

TOOLS = {"get_schema": get_schema, "run_sql": run_sql, "run_python": run_python}
