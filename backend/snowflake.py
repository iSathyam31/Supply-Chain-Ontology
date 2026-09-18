"""Small Snowflake execution boundary with session guardrails."""

from dataclasses import dataclass
import json
from typing import Any

from backend.config import Settings


@dataclass(frozen=True)
class QueryResult:
    columns: list[str]
    rows: list[dict[str, Any]]


class SnowflakeUnavailable(RuntimeError):
    """Raised when execution credentials or the connector are unavailable."""


class SnowflakeExecutor:
    """Execute only SQL already approved by the application guardrails."""

    def __init__(self, settings: Settings):
        self._settings = settings

    def _connect(self):
        try:
            import snowflake.connector
        except ImportError as exc:
            raise SnowflakeUnavailable("snowflake-connector-python is not installed") from exc

        if not self._settings.snowflake_account or not self._settings.snowflake_user:
            raise SnowflakeUnavailable("SNOWFLAKE_ACCOUNT and SNOWFLAKE_USER are required")
        password = self._settings.snowflake_password
        if not password:
            raise SnowflakeUnavailable("SNOWFLAKE_PASSWORD is required for SQL execution")
        return snowflake.connector.connect(
            account=self._settings.snowflake_account,
            user=self._settings.snowflake_user,
            password=password,
            warehouse=self._settings.snowflake_warehouse,
            database="SNOWFLAKE_SAMPLE_DATA",
            schema="TPCDS_SF100TCL",
            role=self._settings.snowflake_role,
            session_parameters={
                "QUERY_TAG": "supply-chain-ontology",
                "STATEMENT_TIMEOUT_IN_SECONDS": 120,
                "USE_CACHED_RESULT": True,
            },
        )

    def explain(self, sql: str) -> dict[str, Any]:
        connection = self._connect()
        try:
            with connection.cursor() as cursor:
                cursor.execute(f"EXPLAIN USING JSON {sql}")
                row = cursor.fetchone()
                if not row:
                    return {}
                return json.loads(row[0]) if isinstance(row[0], str) else row[0]
        finally:
            connection.close()

    def execute(self, sql: str, max_rows: int) -> QueryResult:
        connection = self._connect()
        try:
            with connection.cursor() as cursor:
                cursor.execute(sql)
                columns = [column[0] for column in cursor.description or []]
                rows = [dict(zip(columns, row)) for row in cursor.fetchmany(max_rows)]
                return QueryResult(columns, rows)
        finally:
            connection.close()