"""Read-only SQL validation for SQL returned by Cortex Analyst."""

from dataclasses import dataclass
import re

import sqlparse
from sqlparse.sql import TokenList
from sqlparse.tokens import Comment, DML, Keyword


_FORBIDDEN = {
    "ALTER", "CALL", "CREATE", "DELETE", "DROP", "GRANT", "INSERT",
    "MERGE", "REVOKE", "TRUNCATE", "UPDATE",
}


@dataclass(frozen=True)
class ValidationResult:
    """Result of validating generated SQL."""

    valid: bool
    sql: str
    errors: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()


def validate_readonly_sql(sql: str, max_rows: int = 1000) -> ValidationResult:
    """Validate one read-only statement and add a result cap when needed."""
    # Strip trailing semicolons so a lone ';' appended by Cortex Analyst
    # (e.g. on its own line after a request_id comment) is not parsed as a
    # second empty statement by sqlparse.
    normalized = sql.strip().rstrip(";").strip()
    if not normalized:
        return ValidationResult(False, normalized, ("SQL is empty.",))

    # Filter out statements that are only whitespace or semicolons — these
    # are sqlparse artefacts from trailing punctuation, not real statements.
    statements = [
        statement for statement in sqlparse.parse(normalized)
        if str(statement).strip().rstrip(";").strip()
    ]
    errors: list[str] = []
    warnings: list[str] = []
    if len(statements) != 1:
        errors.append("Exactly one SQL statement is required.")
        return ValidationResult(False, normalized, tuple(errors), tuple(warnings))

    statement = statements[0]
    first_keyword = next(
        (token.normalized.upper() for token in statement.flatten() if token.ttype in (DML, Keyword)),
        "",
    )
    if first_keyword not in {"SELECT", "WITH"}:
        errors.append("Only SELECT or WITH statements are allowed.")

    for token in _meaningful_tokens(statement):
        if token.ttype in (DML, Keyword) and token.normalized.upper() in _FORBIDDEN:
            errors.append(f"Forbidden SQL operation: {token.normalized.upper()}.")

    if re.search(r"\bSELECT\s+\*", normalized, re.IGNORECASE):
        warnings.append("SELECT * may return more columns than required.")

    guarded_sql = normalized
    if not re.search(r"\bLIMIT\b", normalized, re.IGNORECASE):
        guarded_sql = normalized.rstrip("; \t\r\n") + f"\nLIMIT {max_rows};"
        warnings.append(f"Added LIMIT {max_rows} to cap returned rows.")

    return ValidationResult(not errors, guarded_sql, tuple(errors), tuple(warnings))


def _meaningful_tokens(tokens: TokenList):
    """Yield non-comment tokens so keywords in comments cannot block queries."""
    for token in tokens.flatten():
        if token.ttype in Comment:
            continue
        if token.is_whitespace:
            continue
        yield token
