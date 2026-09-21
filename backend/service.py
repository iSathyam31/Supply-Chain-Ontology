"""Application orchestration for Cortex Analyst and Snowflake execution."""

import logging
from uuid import uuid4

from backend.config import Settings
from backend.cost_gate import CostEstimate, estimate_from_plan
from backend.cortex_analyst import CortexAnalystClient, CortexAnalystError
from backend.schemas import ChatRequest, ChatResponse, CostEstimateResponse, DashboardKpiResponse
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
        import time
        logger.info(f"--- Starting Chat Request for session {session_id} (Fast Mode: {request.fast_mode}) ---")
        t0 = time.time()
        
        raw_history = []
        try:
            raw_history = self.chat_store.get_history(session_id, limit=10)
        except ChatStoreUnavailable:
            pass
            
        cortex_history = []
        last_user_msg = None
        for msg in raw_history:
            if msg["role"] == "user":
                last_user_msg = msg
            elif msg["role"] == "assistant" and msg["status"] == "success" and msg.get("generated_sql"):
                if last_user_msg:
                    cortex_history.append({
                        "role": "user",
                        "content": [{"type": "text", "text": last_user_msg["content"]}]
                    })
                    cortex_history.append({
                        "role": "assistant",
                        "content": [
                            {"type": "text", "text": msg["content"] or "Here is the SQL query:"},
                            {"type": "sql", "statement": msg["generated_sql"]}
                        ]
                    })
                    last_user_msg = None

        knowledge_context = []
        try:
            knowledge_context = [item["document"] for item in self.knowledge.search_knowledge(request.message)]
        except KnowledgeUnavailable:
            pass
            
        t_knowledge = time.time()
        logger.info(f"[Latency] Knowledge Retrieval took {t_knowledge - t0:.2f} seconds.")

        try:
            analyst_response = self.analyst.ask(
                request.message, 
                history=cortex_history,
                knowledge_context=knowledge_context
            )
        except (CortexAnalystError, ValueError) as exc:
            return ChatResponse(
                session_id=session_id,
                insight=str(exc),
                validation={"valid": False, "errors": [str(exc)], "warnings": []},
                status="failed",
            )

        t_analyst = time.time()
        logger.info(f"[Latency] Cortex Analyst text-to-SQL took {t_analyst - t_knowledge:.2f} seconds.")

        generated_sql = analyst_response.sql
        if not generated_sql:
            return ChatResponse(
                session_id=session_id,
                insight=analyst_response.text or "Cortex Analyst did not return SQL.",
                validation={"valid": False, "errors": ["No SQL returned."], "warnings": []},
                status="generated",
            )

        t_val_start = time.time()
        validation = validate_readonly_sql(generated_sql, self.settings.max_result_rows)
        t_val_end = time.time()
        logger.info(f"[Latency] SQL Validation took {t_val_end - t_val_start:.2f} seconds.")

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

        cost = None
        if not request.fast_mode:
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

        t_est_end = time.time()
        if not request.fast_mode:
            logger.info(f"[Latency] Cost Estimation (EXPLAIN) took {t_est_end - t_val_end:.2f} seconds.")
        else:
            logger.info("[Latency] Cost Estimation skipped (Fast Mode).")

        if not request.execute or (not request.fast_mode and cost is None):
            return ChatResponse(
                session_id=session_id,
                insight=analyst_response.text or "SQL generated and validated.",
                generated_sql=generated_sql,
                validated_sql=validation.sql,
                validation=validation_payload,
                cost_estimate=_cost_response(cost) if cost else None,
                status="generated",
            )
            
        # Fast Mode intercepts the SQL and repoints to the 100GB semantic view
        final_sql = validation.sql
        if request.fast_mode:
            final_sql = final_sql.replace("RETAIL_SALES_SPIKE", "RETAIL_SALES_SPIKE_FAST")

        t_exec_start = time.time()
        try:
            result = self.snowflake.execute(final_sql, self.settings.max_result_rows)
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
        except Exception as exc:
            logger.error("Snowflake execution failed", exc_info=True)
            return ChatResponse(
                session_id=session_id,
                insight="Snowflake execution failed: " + str(exc),
                generated_sql=generated_sql,
                validated_sql=validation.sql,
                validation=validation_payload,
                cost_estimate=_cost_response(cost),
                status="failed",
            )
            
        t_exec_end = time.time()
        logger.info(f"[Latency] Snowflake Execution took {t_exec_end - t_exec_start:.2f} seconds.")
        logger.info(f"--- Completed Chat Request in {t_exec_end - t0:.2f} seconds total ---")
        
        return ChatResponse(
            session_id=session_id,
            insight=analyst_response.text or "Query completed.",
            generated_sql=generated_sql,
            validated_sql=final_sql,
            validation=validation_payload,
            cost_estimate=_cost_response(cost),
            result={"columns": result.columns, "rows": result.rows, "row_count": len(result.rows)},
            status="answered",
        )

    def get_dashboard_kpis(self) -> DashboardKpiResponse:
        """Fetch instantaneous high-level KPIs for the dashboard header.
        
        Queries dimension tables directly for sub-second response times,
        avoiding full scans of 100TB fact tables on page load.
        """
        sql = """
        SELECT
            (SELECT COUNT(*) FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.ITEM) AS total_items,
            (SELECT COUNT(*) FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.STORE) AS total_stores,
            (SELECT COUNT(*) FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.PROMOTION) AS total_promotions,
            (SELECT COUNT(*) FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.CUSTOMER) AS active_customers
        """
        result = self.snowflake.execute(sql, 1)
        row = result.rows[0]
        return DashboardKpiResponse(
            total_items=int(row.get("TOTAL_ITEMS") or 0),
            total_stores=int(row.get("TOTAL_STORES") or 0),
            total_promotions=int(row.get("TOTAL_PROMOTIONS") or 0),
            active_customers=int(row.get("ACTIVE_CUSTOMERS") or 0),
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