"""Small client for the Snowflake Cortex Analyst REST API."""

from dataclasses import dataclass
import json
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from backend.config import Settings


class CortexAnalystError(RuntimeError):
    """Raised when Cortex Analyst cannot produce a response."""


@dataclass(frozen=True)
class AnalystResponse:
    """Normalized response used by the orchestration layer."""

    text: str
    sql: str | None
    raw: dict[str, Any]


class CortexAnalystClient:
    """Call Cortex Analyst without coupling the graph to HTTP details."""

    def __init__(self, settings: Settings, timeout_seconds: int = 60):
        self._settings = settings
        self._timeout_seconds = timeout_seconds

    def ask(
        self,
        question: str,
        history: list[dict[str, Any]] | None = None,
        knowledge_context: list[str] | None = None,
    ) -> AnalystResponse:
        """Ask a question against the configured semantic view.

        Args:
            question: The natural-language question to answer.
            history: Prior conversation turns in Cortex Analyst message format.
            knowledge_context: Retrieved ontology documents to prepend as
                grounding context before the user question.
        """
        question = question.strip()
        if not question:
            raise ValueError("question must not be empty")
        if not self._settings.cortex_analyst_url:
            raise CortexAnalystError("CORTEX_ANALYST_URL or SNOWFLAKE_ACCOUNT is required")
        if not self._settings.cortex_token:
            raise CortexAnalystError("CORTEX_TOKEN is required")

        # Build the user message text, optionally prefixed with retrieved context.
        user_text = question
        if knowledge_context:
            context_block = "\n\n---\n\n".join(knowledge_context)
            user_text = (
                "Use the following ontology context to inform your answer:\n\n"
                f"{context_block}\n\n---\n\n"
                f"Question: {question}"
            )

        messages = list(history or [])
        messages.append({
            "role": "user",
            "content": [{"type": "text", "text": user_text}],
        })
        payload = {
            "messages": messages,
            "semantic_view": self._settings.semantic_view,
        }
        request = Request(
            self._settings.cortex_analyst_url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self._settings.cortex_token}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )

        try:
            with urlopen(request, timeout=self._timeout_seconds) as response:
                raw = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:500]
            raise CortexAnalystError(f"Cortex Analyst request failed ({exc.code}): {detail}") from exc
        except URLError as exc:
            raise CortexAnalystError(f"Cortex Analyst connection failed: {exc.reason}") from exc
        except json.JSONDecodeError as exc:
            raise CortexAnalystError("Cortex Analyst returned invalid JSON") from exc

        return AnalystResponse(
            text=_find_content_text(raw),
            sql=_find_sql(raw),
            raw=raw,
        )


def _find_content_text(value: Any) -> str:
    """Extract text content from the Analyst response shape."""
    if isinstance(value, dict):
        if value.get("type") == "text" and isinstance(value.get("text"), str):
            return value["text"]
        for child in value.values():
            result = _find_content_text(child)
            if result:
                return result
    elif isinstance(value, list):
        for child in value:
            result = _find_content_text(child)
            if result:
                return result
    return ""


def _find_sql(value: Any) -> str | None:
    """Extract the generated SQL statement from the Analyst response."""
    if isinstance(value, dict):
        if value.get("type") == "sql":
            statement = value.get("statement") or value.get("sql")
            if isinstance(statement, str):
                return statement.strip()
        for child in value.values():
            result = _find_sql(child)
            if result:
                return result
    elif isinstance(value, list):
        for child in value:
            result = _find_sql(child)
            if result:
                return result
    return None
