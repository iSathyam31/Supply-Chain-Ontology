"""Snowflake-backed chat session and message persistence."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from backend.config import Settings


class ChatStoreUnavailable(RuntimeError):
    """Raised when Snowflake execution credentials are not configured."""


class ChatStore:
    """Persist chat sessions and messages in the app metadata schema."""

    def __init__(self, settings: Settings):
        self._settings = settings

    def _connect(self):
        try:
            import snowflake.connector
        except ImportError as exc:
            raise ChatStoreUnavailable("snowflake-connector-python is not installed") from exc
        if not self._settings.snowflake_account or not self._settings.snowflake_user:
            raise ChatStoreUnavailable("SNOWFLAKE_ACCOUNT and SNOWFLAKE_USER are required")
        if not self._settings.snowflake_password:
            raise ChatStoreUnavailable("SNOWFLAKE_PASSWORD is required for chat history")
        return snowflake.connector.connect(
            account=self._settings.snowflake_account,
            user=self._settings.snowflake_user,
            password=self._settings.snowflake_password,
            warehouse=self._settings.snowflake_warehouse,
            database="SUPPLY_CHAIN_ONTOLOGY_METADATA",
            schema="APP",
            role=self._settings.snowflake_role,
            session_parameters={"QUERY_TAG": "supply-chain-ontology-chat-store"},
        )

    def ensure_session(self, session_id: str) -> None:
        connection = self._connect()
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    """MERGE INTO SESSIONS AS target
USING (SELECT %s AS SESSION_ID) AS source
ON target.SESSION_ID = source.SESSION_ID
WHEN MATCHED THEN UPDATE SET LAST_ACTIVE_AT = CURRENT_TIMESTAMP()
WHEN NOT MATCHED THEN INSERT (SESSION_ID) VALUES (source.SESSION_ID)""",
                    (session_id,),
                )
            connection.commit()
        finally:
            connection.close()

    def save_message(
        self,
        session_id: str,
        role: str,
        content: str,
        generated_sql: str | None = None,
        validated_sql: str | None = None,
        status: str | None = None,
        cost_gb: float | None = None,
        row_count: int | None = None,
    ) -> None:
        connection = self._connect()
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    """INSERT INTO MESSAGES
(MESSAGE_ID, SESSION_ID, ROLE, CONTENT, GENERATED_SQL, VALIDATED_SQL, STATUS, COST_GB, ROW_COUNT)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                    (
                        uuid4().hex, session_id, role, content,
                        generated_sql, validated_sql, status, cost_gb, row_count,
                    ),
                )
            connection.commit()
        finally:
            connection.close()

    def get_history(self, session_id: str, limit: int = 200) -> list[dict[str, Any]]:
        connection = self._connect()
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    """SELECT ROLE, CONTENT, GENERATED_SQL, VALIDATED_SQL, STATUS, COST_GB, ROW_COUNT, CREATED_AT
FROM MESSAGES
WHERE SESSION_ID = %s
ORDER BY CREATED_AT ASC
LIMIT %s""",
                    (session_id, limit),
                )
                columns = [column[0].lower() for column in cursor.description]
                rows = []
                for row in cursor.fetchall():
                    record = dict(zip(columns, row))
                    # Snowflake returns TIMESTAMP_NTZ as datetime objects;
                    # serialize them to ISO 8601 strings for the Pydantic schema.
                    if record.get("created_at") is not None and hasattr(record["created_at"], "isoformat"):
                        record["created_at"] = record["created_at"].isoformat()
                    rows.append(record)
                return rows
        finally:
            connection.close()

    def delete_session(self, session_id: str) -> None:
        connection = self._connect()
        try:
            with connection.cursor() as cursor:
                cursor.execute("DELETE FROM MESSAGES WHERE SESSION_ID = %s", (session_id,))
                cursor.execute("DELETE FROM SESSIONS WHERE SESSION_ID = %s", (session_id,))
            connection.commit()
        finally:
            connection.close()
