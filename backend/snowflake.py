"""Small Snowflake execution boundary with session guardrails."""

from dataclasses import dataclass
import json
import logging
import threading
from typing import Any

from backend.config import Settings

logger = logging.getLogger("supply_chain_ontology.snowflake")


@dataclass(frozen=True)
class QueryResult:
    columns: list[str]
    rows: list[dict[str, Any]]


class SnowflakeUnavailable(RuntimeError):
    """Raised when execution credentials or the connector are unavailable."""


class SnowflakeExecutor:
    """Execute only SQL already approved by the application guardrails.

    A single Snowflake connection is lazily created and reused across calls.
    Stale or closed connections are transparently replaced, avoiding the
    ~5-8 second TLS + auth overhead of opening a new connection every time.

    Thread-safety: _connect() is protected by a lock so parallel callers
    share the same connection object without racing on creation.  Snowflake's
    Python connector allows multiple concurrent cursors on one connection, so
    execute() itself does not need additional locking.
    """

    def __init__(self, settings: Settings):
        self._settings = settings
        self._conn = None  # persistent, reused connection
        self._lock = threading.Lock()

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

        with self._lock:
            # Re-check after acquiring the lock (another thread may have connected first)
            if self._conn is not None:
                try:
                    if not self._conn.is_closed():
                        return self._conn
                except Exception:
                    pass  # treat any check failure as stale

            logger.debug("Opening new Snowflake connection for executor")
            self._conn = snowflake.connector.connect(
                account=self._settings.snowflake_account,
                user=self._settings.snowflake_user,
                password=password,
                warehouse=self._settings.snowflake_warehouse,
                database="SNOWFLAKE_SAMPLE_DATA",
                schema="TPCDS_SF100TCL",
                role=self._settings.snowflake_role,
                session_parameters={
                    "QUERY_TAG": "supply-chain-ontology-dashboard",
                    "STATEMENT_TIMEOUT_IN_SECONDS": 60,
                    "USE_CACHED_RESULT": True,
                },
            )
            return self._conn

    def explain(self, sql: str) -> dict[str, Any]:
        connection = self._connect()
        with connection.cursor() as cursor:
            cursor.execute(f"EXPLAIN USING JSON {sql}")
            row = cursor.fetchone()
            if not row:
                return {}
            return json.loads(row[0]) if isinstance(row[0], str) else row[0]

    def execute(self, sql: str, max_rows: int) -> QueryResult:
        connection = self._connect()
        # Each cursor is independent; concurrent cursors on the same connection
        # are supported by snowflake-connector-python.
        with connection.cursor() as cursor:
            cursor.execute(sql)
            columns = [column[0] for column in cursor.description or []]
            rows = [dict(zip(columns, row)) for row in cursor.fetchmany(max_rows)]
            return QueryResult(columns, rows)