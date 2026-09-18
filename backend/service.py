"""Application orchestration for Cortex Analyst and Snowflake execution."""

import logging
from uuid import uuid4

from backend.config import Settings
from backend.cost_gate import CostEstimate, estimate_from_plan
from backend.cortex_analyst import CortexAnalystClient, CortexAnalystError
from backend.schemas import ChatRequest, ChatResponse, CostEstimateResponse
from backend.snowflake import SnowflakeExecutor, SnowflakeUnavailable
from backend.sql_guard import validate_readonly_sql
from backend.knowledge_retrieval import KnowledgeStore, KnowledgeUnavailable
from backend.chat_store import ChatStore, ChatStoreUnavailable

logger = logging.getLogger("supply_chain_ontology.service")


class ChatService:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.analyst = CortexAnalystClient(settings)
        self.snowflake = SnowflakeExecutor(settings)
        self.knowledge = KnowledgeStore(settings)
        self.chat_store = ChatStore(settings)

    def chat(self, request: ChatRequest) -> ChatResponse:
        session_id = request.session_id or uuid4().hex
        self._persist_turn_start(session_id, request.message)
        response = self._answer(session_id, request)
        self._persist_response(session_id, response)
        return response

    def _answer(self, session_id: str, request: ChatRequest) -> ChatResponse:
        knowledge_context = []
        try:
            knowledge_context = [item["document"] for item in self.knowledge.search_knowledge(request.message)]
        except KnowledgeUnavailable:
            pass
        try:
            analyst_response = self.analyst.ask(request.message, knowledge_context=knowledge_context)
        except (CortexAnalystError, ValueError) as exc:
            return ChatResponse(
                session_id=session_id,
                insight=str(exc),
                validation={"valid": False, "errors": [str(exc)], "warnings": []},
                status="failed",
            )

        generated_sql = analyst_response.sql
        if not generated_sql:
            return ChatResponse(
                session_id=session_id,
                insight=analyst_response.text or "Cortex Analyst did not return SQL.",
                validation={"valid": False, "errors": ["No SQL returned."], "warnings": []},
                status="generated",
            )

        validation = validate_readonly_sql(generated_sql, self.settings.max_result_rows)
        validation_payload = {
            "valid": validation.valid,
            "errors": list(validation.errors),
            "warnings": list(validation.warnings),
        }
        if not validation.valid:
            return ChatResponse(
                session_id=session_id,
                insight="Cortex Analyst returned SQL that failed the read-only safety checks.",
                generated_sql=generated_sql,
                validated_sql=validation.sql,
                validation=validation_payload,
                status="failed",
            )

        cost = self._estimate(validation.sql)
        if cost is not None and not cost.approved:
            return ChatResponse(
                session_id=session_id,
                insight="This query exceeds the configured scan-cost threshold and needs approval.",
                generated_sql=generated_sql,
                validated_sql=validation.sql,
                validation=validation_payload,
                cost_estimate=_cost_response(cost),
                status="approval_required",
            )

        if not request.execute or cost is None:
            return ChatResponse(
                session_id=session_id,
                insight=analyst_response.text or "SQL generated and validated.",
                generated_sql=generated_sql,
                validated_sql=validation.sql,
                validation=validation_payload,
                cost_estimate=_cost_response(cost) if cost else None,
                status="generated",
            )

        try:
            result = self.snowflake.execute(validation.sql, self.settings.max_result_rows)
        except SnowflakeUnavailable as exc:
            return ChatResponse(
                session_id=session_id,
                insight="SQL was validated, but execution is not configured yet: " + str(exc),
                generated_sql=generated_sql,
                validated_sql=validation.sql,
                validation=validation_payload,
                cost_estimate=_cost_response(cost),
                status="generated",
            )
        return ChatResponse(
            session_id=session_id,
            insight=analyst_response.text or "Query completed.",
            generated_sql=generated_sql,
            validated_sql=validation.sql,
            validation=validation_payload,
            cost_estimate=_cost_response(cost),
            result={"columns": result.columns, "rows": result.rows, "row_count": len(result.rows)},
            status="answered",
        )

    def _estimate(self, sql: str) -> CostEstimate | None:
        try:
            return estimate_from_plan(self.snowflake.explain(sql), self.settings.cost_bytes_threshold)
        except SnowflakeUnavailable:
            return None

    def _persist_turn_start(self, session_id: str, message: str) -> None:
        try:
            self.chat_store.ensure_session(session_id)
            self.chat_store.save_message(session_id, role="user", content=message)
        except Exception:
            logger.warning("Failed to persist user message for session %s", session_id, exc_info=True)

    def _persist_response(self, session_id: str, response: ChatResponse) -> None:
        try:
            self.chat_store.save_message(
                session_id,
                role="assistant",
                content=response.insight,
                generated_sql=response.generated_sql,
                validated_sql=response.validated_sql,
                status=response.status,
                cost_gb=response.cost_estimate.gigabytes if response.cost_estimate else None,
                row_count=response.result["row_count"] if response.result else None,
            )
        except Exception:
            logger.warning("Failed to persist assistant message for session %s", session_id, exc_info=True)


def _cost_response(cost: CostEstimate | None) -> CostEstimateResponse | None:
    if cost is None:
        return None
    return CostEstimateResponse(
        estimated=cost.estimated,
        bytes_scanned=cost.bytes_scanned,
        gigabytes=cost.gigabytes,
        approved=cost.approved,
        error=cost.error,
    )