"""QueryTool - runs SQL against the shared CSV context via DuckDB.

Every CSV in DATA_SOURCES is exposed as a same-named DuckDB view, so agents
can compute totals/aggregates in SQL instead of re-parsing text tables and
summing them in generated Python — which is what makes reconciliation
queries (e.g. joining billing events by invoice_id when account_id is
missing on some rows) both correct and auditable.
"""

from __future__ import annotations

import re

from smolagents import Tool

from challenge.tools.csv_reader import DATA_DIR, DATA_SOURCES

MAX_ROWS = 200

# Hygiene guard, not a security boundary: CodeAgent already executes
# arbitrary Python (including arbitrary file I/O) per task, so this only
# exists to catch accidental misuse of the tool, not to sandbox a hostile
# agent.
_LEADING_KEYWORD = re.compile(r"^\s*(select|with)\b", re.IGNORECASE)
_FORBIDDEN_KEYWORDS = re.compile(
    r"\b(attach|copy|pragma|insert|update|delete|create|drop|alter|call|export|import)\b",
    re.IGNORECASE,
)


def _validate_sql(sql: str) -> str | None:
    """Return an error message if `sql` isn't a single read-only SELECT/WITH query."""
    stripped = sql.strip().rstrip(";")
    if not _LEADING_KEYWORD.match(stripped):
        return "Only SELECT/WITH queries are allowed."
    if ";" in stripped:
        return "Only a single statement is allowed."
    if _FORBIDDEN_KEYWORDS.search(stripped):
        return "Query contains a disallowed keyword (only read-only SELECT queries are allowed)."
    return None


def _connect():
    import duckdb

    con = duckdb.connect(":memory:")
    for name, filename in DATA_SOURCES.items():
        # DuckDB can't bind parameters inside CREATE VIEW ... AS SELECT (the view
        # body is stored as SQL text, not a preparable plan), so the path is
        # embedded directly. This is safe: csv_path always comes from the fixed,
        # internal DATA_SOURCES registry, never from agent/user input.
        csv_path = str(DATA_DIR / filename).replace("'", "''")
        con.execute(
            f"CREATE VIEW {name} AS SELECT * FROM read_csv_auto('{csv_path}', ALL_VARCHAR=TRUE)"
        )
    return con


class QueryTool(Tool):
    """Tool for agents to run SQL aggregations/joins over the shared CSV context."""

    name = "query_context"
    description = (
        "Run a read-only SQL query (SELECT/WITH only) against the shared data context.\n"
        "Every data source is available as a table with the same name: accounts, billing, "
        "product_usage, support_tickets, crm_interactions, emails, contracts, purchase_orders.\n"
        "All columns are text; cast numeric columns (e.g. amount) with CAST(amount AS DOUBLE) "
        "or TRY_CAST.\n"
        "Use this tool for any sum/count/aggregate/total — do not sum values by parsing "
        "read_context's text output in Python.\n"
        "It's also the right tool for reconciliation: e.g. finding billing rows that share an "
        "invoice_id with a known account invoice even when account_id is blank on that row."
    )
    inputs = {
        "sql": {
            "type": "string",
            "description": (
                "A single SELECT or WITH query, e.g. "
                '"SELECT event_type, SUM(TRY_CAST(amount AS DOUBLE)) AS total FROM billing '
                "WHERE account_id = 'MERID-001' GROUP BY event_type\"."
            ),
        },
    }
    output_type = "string"

    def forward(self, sql: str) -> str:
        error = _validate_sql(sql)
        if error:
            return f"ERROR: {error}"

        try:
            con = _connect()
            try:
                cursor = con.execute(sql)
                columns = [d[0] for d in cursor.description] if cursor.description else []
                all_rows = cursor.fetchall()
            finally:
                con.close()
        except Exception as exc:
            return f"ERROR: {exc}"

        if not all_rows:
            return "No rows returned."

        rows = all_rows[:MAX_ROWS]

        lines = [" | ".join(columns)]
        lines.append("-+-".join("-" * len(c) for c in columns))
        for row in rows:
            lines.append(" | ".join("" if v is None else str(v) for v in row))

        if len(all_rows) > len(rows):
            header = (
                f"({len(rows)} of {len(all_rows)} matching rows returned "
                "— increase LIMIT or narrow the query to see more)"
            )
        else:
            header = f"({len(rows)} rows)"

        return header + "\n" + "\n".join(lines)
