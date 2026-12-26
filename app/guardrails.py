"""Check AI-written SQL before it runs.

The SQL is parsed into a tree instead of searched for bad words. A word search
would block a harmless column called "last_update" and miss read_csv('/etc/passwd').
"""
import sqlglot
from sqlglot import exp

ALLOWED_TABLES = {"videos"}


def check_sql(sql):
    """Return None if the SQL is safe, otherwise the reason it was blocked."""
    try:
        statements = [s for s in sqlglot.parse(sql, read="duckdb") if s is not None]
    except sqlglot.errors.SqlglotError as error:
        return f"SQL could not be parsed: {error}"
    if len(statements) != 1:
        return "Exactly one SQL statement is allowed."
    query = statements[0]
    if not isinstance(query, exp.Query):
        return "Only SELECT queries are allowed."
    if query.find(exp.Insert, exp.Update, exp.Delete, exp.Create, exp.Drop, exp.Into):
        return "Queries that change data are not allowed."

    temporary = {cte.alias.lower() for cte in query.find_all(exp.CTE)}
    for table in query.find_all(exp.Table):
        is_plain_name = isinstance(table.this, exp.Identifier) and not table.db
        if not is_plain_name or table.name.lower() not in ALLOWED_TABLES | temporary:
            return f"Only the videos table can be queried, not {table.sql(dialect='duckdb')}."
    return None
