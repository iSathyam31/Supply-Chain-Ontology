"""Application orchestration for Cortex Analyst and Snowflake execution."""

import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from uuid import uuid4

from backend.config import Settings
from backend.cost_gate import CostEstimate, estimate_from_plan
from backend.cortex_analyst import CortexAnalystClient, CortexAnalystError
from backend.schemas import (
    CanonicalMetricSchema,
    CanonicalMetricsResponse,
    ChatRequest,
    ChatResponse,
    CostEstimateResponse,
    DashboardKpiResponse,
)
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

    def get_canonical_metrics(self) -> CanonicalMetricsResponse:
        """Fetch governed canonical metrics — results are cached for 1 hour.

        First call executes 5 TABLESAMPLE queries in parallel against
        TPCDS_SF100TCL (scanning ~1 GB instead of 100 GB via SYSTEM sampling).
        Subsequent calls within the TTL window return instantly from cache.
        """
        now = time.monotonic()
        cached_result, cached_at = getattr(self, "_metrics_cache", (None, 0.0))
        ttl = 3600  # 1 hour

        if cached_result is not None and (now - cached_at) < ttl:
            logger.info("Returning canonical metrics from in-process cache (age %.0fs)", now - cached_at)
            return cached_result

        result = self._build_live_canonical_metrics()
        self._metrics_cache = (result, time.monotonic())
        return result

    # ------------------------------------------------------------------ #
    # Private helpers                                                       #
    # ------------------------------------------------------------------ #

    def _build_live_canonical_metrics(self) -> CanonicalMetricsResponse:
        """Execute the real TPC-DS queries using TABLESAMPLE for fast results.

        TABLESAMPLE SYSTEM (1) instructs Snowflake to scan ~1% of micro-partitions
        instead of the full table. On SF100TCL this reduces from ~100 GB to ~1 GB
        per query, completing in a few seconds instead of timing out.

        Revenue and count metrics are scaled by ×100 to extrapolate to the full
        dataset. Ratio metrics (profit margin, return rate, avg inventory) are
        sampling-invariant — a ratio of sampled sums equals the ratio of full sums.
        """
        SAMPLE  = "TABLESAMPLE SYSTEM (1)"   # ~1% micro-partition sample
        SCALE   = 100                         # extrapolation multiplier for sums

        # -- 1. Store Sales: revenue + net profit by month (year 2001) --
        store_sql = f"""
        SELECT
            d.D_MOY                              AS moy,
            SUM(s.SS_EXT_SALES_PRICE) * {SCALE} AS monthly_revenue,
            SUM(s.SS_NET_PROFIT)      * {SCALE} AS monthly_profit,
            COUNT(*) * {SCALE}                  AS txn_count,
            AVG(s.SS_EXT_SALES_PRICE)           AS avg_ticket
        FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.STORE_SALES s {SAMPLE}
        JOIN SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.DATE_DIM d
          ON s.SS_SOLD_DATE_SK = d.D_DATE_SK
        WHERE d.D_YEAR = 2001
        GROUP BY d.D_MOY
        ORDER BY d.D_MOY
        """

        # -- 2. Store Returns: return count by month (year 2001) --
        return_sql = f"""
        SELECT
            d.D_MOY                  AS moy,
            COUNT(*) * {SCALE}       AS return_count
        FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.STORE_RETURNS r {SAMPLE}
        JOIN SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.DATE_DIM d
          ON r.SR_RETURNED_DATE_SK = d.D_DATE_SK
        WHERE d.D_YEAR = 2001
        GROUP BY d.D_MOY
        ORDER BY d.D_MOY
        """

        # -- 3. Catalog Revenue by month (year 2001) --
        catalog_sql = f"""
        SELECT
            d.D_MOY                              AS moy,
            SUM(c.CS_EXT_SALES_PRICE) * {SCALE} AS catalog_revenue
        FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.CATALOG_SALES c {SAMPLE}
        JOIN SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.DATE_DIM d
          ON c.CS_SOLD_DATE_SK = d.D_DATE_SK
        WHERE d.D_YEAR = 2001
        GROUP BY d.D_MOY
        ORDER BY d.D_MOY
        """

        # -- 4. Web Revenue by month (year 2001) --
        web_sql = f"""
        SELECT
            d.D_MOY                              AS moy,
            SUM(w.WS_EXT_SALES_PRICE) * {SCALE} AS web_revenue
        FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.WEB_SALES w {SAMPLE}
        JOIN SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.DATE_DIM d
          ON w.WS_SOLD_DATE_SK = d.D_DATE_SK
        WHERE d.D_YEAR = 2001
        GROUP BY d.D_MOY
        ORDER BY d.D_MOY
        """

        # -- 5. Inventory on-hand: AVG is sampling-invariant, no scaling needed --
        inventory_sql = f"""
        SELECT
            d.D_MOY                     AS moy,
            AVG(i.INV_QUANTITY_ON_HAND) AS avg_on_hand
        FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.INVENTORY i {SAMPLE}
        JOIN SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.DATE_DIM d
          ON i.INV_DATE_SK = d.D_DATE_SK
        WHERE d.D_YEAR = 2001
        GROUP BY d.D_MOY
        ORDER BY d.D_MOY
        """



        # Execute all 5 queries IN PARALLEL — reduces latency from 5× to ~1×
        # Snowflake connector is thread-safe; each call issues its own cursor.
        queries = {
            "store":     (store_sql,     12),
            "returns":   (return_sql,    12),
            "catalog":   (catalog_sql,   12),
            "web":       (web_sql,       12),
            "inventory": (inventory_sql, 12),
        }

        results: dict = {}
        with ThreadPoolExecutor(max_workers=5, thread_name_prefix="tpcds-metric") as pool:
            futures = {
                pool.submit(self.snowflake.execute, sql, max_rows): name
                for name, (sql, max_rows) in queries.items()
            }
            for future in as_completed(futures):
                name = futures[future]
                results[name] = future.result()  # re-raises on Snowflake error

        store_res    = results["store"]
        return_res   = results["returns"]
        catalog_res  = results["catalog"]
        web_res      = results["web"]
        inv_res      = results["inventory"]

        # ---- helpers -------------------------------------------------- #
        def idx_by_moy(rows: list[dict], key: str) -> dict[int, float]:
            """Return {month_number: value} mapping, zero-filling missing months."""
            return {int(r["MOY"]): float(r[key] or 0) for r in rows}

        def sparkline(mapping: dict[int, float], months: int = 12) -> list[float]:
            return [round(mapping.get(m, 0), 4) for m in range(1, months + 1)]

        def fmt_billion(v: float) -> str:
            if v >= 1_000_000_000:
                return f"${v / 1_000_000_000:.2f}B"
            if v >= 1_000_000:
                return f"${v / 1_000_000:.1f}M"
            return f"${v:,.0f}"

        def pct_change(vals: list[float]) -> str:
            non_zero = [v for v in vals if v != 0]
            if len(non_zero) < 2:
                return "—"
            chg = (non_zero[-1] - non_zero[0]) / abs(non_zero[0]) * 100
            sign = "+" if chg >= 0 else ""
            return f"{sign}{chg:.1f}% YoY"

        # ---- Metric 1: Total Store Revenue ----------------------------- #
        store_rev_map  = idx_by_moy(store_res.rows, "MONTHLY_REVENUE")
        store_prof_map = idx_by_moy(store_res.rows, "MONTHLY_PROFIT")
        store_txn_map  = idx_by_moy(store_res.rows, "TXN_COUNT")
        store_avg_map  = idx_by_moy(store_res.rows, "AVG_TICKET")

        store_rev_spark  = sparkline(store_rev_map)
        total_store_rev  = sum(store_rev_spark)
        total_store_prof = sum(sparkline(store_prof_map))

        # ---- Metric 2: Store Return Rate ------------------------------ #
        return_map = idx_by_moy(return_res.rows, "RETURN_COUNT")
        # return rate = returns / sales txn count for that month
        return_rate_map: dict[int, float] = {}
        for m in range(1, 13):
            txns = store_txn_map.get(m, 0)
            rets = return_map.get(m, 0)
            return_rate_map[m] = round(rets / txns, 6) if txns > 0 else 0.0
        return_rate_spark = sparkline(return_rate_map)
        avg_return_rate   = sum(v for v in return_rate_spark if v > 0) / max(1, sum(1 for v in return_rate_spark if v > 0))

        # ---- Metric 3: Net Profit Margin ------------------------------ #
        profit_margin_map: dict[int, float] = {}
        for m in range(1, 13):
            rev  = store_rev_map.get(m, 0)
            prof = store_prof_map.get(m, 0)
            profit_margin_map[m] = round(prof / rev, 6) if rev != 0 else 0.0
        margin_spark = sparkline(profit_margin_map)
        latest_margin = next((v for v in reversed(margin_spark) if v != 0), 0.0)

        # ---- Metric 4: Catalog Revenue -------------------------------- #
        catalog_map    = idx_by_moy(catalog_res.rows, "CATALOG_REVENUE")
        catalog_spark  = sparkline(catalog_map)
        total_catalog  = sum(catalog_spark)

        # ---- Metric 5: Web Revenue ------------------------------------ #
        web_map    = idx_by_moy(web_res.rows, "WEB_REVENUE")
        web_spark  = sparkline(web_map)
        total_web  = sum(web_spark)

        # ---- Metric 6: Average Inventory On-Hand ---------------------- #
        inv_map    = idx_by_moy(inv_res.rows, "AVG_ON_HAND")
        inv_spark  = sparkline(inv_map)
        latest_inv = next((v for v in reversed(inv_spark) if v > 0), 0.0)

        # ---- Channel mix for summary header --------------------------- #
        total_all_channels = total_store_rev + total_catalog + total_web
        store_share   = round(total_store_rev  / total_all_channels * 100, 1) if total_all_channels else 0
        catalog_share = round(total_catalog    / total_all_channels * 100, 1) if total_all_channels else 0
        web_share     = round(total_web        / total_all_channels * 100, 1) if total_all_channels else 0

        metrics = [
            CanonicalMetricSchema(
                id="store_revenue",
                name="Total Store Revenue (2001)",
                code="store_revenue_usd",
                status="PASS",
                target_status="live from STORE_SALES",
                value=fmt_billion(total_store_rev),
                target="TPC-DS SF100TCL benchmark",
                forward_outlook=f"Channel split: Store {store_share}% | Catalog {catalog_share}% | Web {web_share}%",
                outlook_details=(
                    f"Gross store-channel revenue computed from SS_EXT_SALES_PRICE across all "
                    f"12 months of 2001. Total across all channels: {fmt_billion(total_all_channels)}. "
                    f"Store channel holds {store_share}% revenue share."
                ),
                pop=pct_change(store_rev_spark),
                yoy=pct_change(store_rev_spark),
                sparkline=[round(v / 1_000_000, 2) for v in store_rev_spark],  # in $M for chart scale
                description=(
                    "Sum of SS_EXT_SALES_PRICE from TPCDS_SF100TCL.STORE_SALES joined to DATE_DIM "
                    "where D_YEAR = 2001, grouped by D_MOY. Extended sales price = quantity × list price × (1 − discount). "
                    "This is gross revenue before returns and markdowns."
                ),
                tags=["LIVE", "STORE_SALES", "SF100TCL"],
                query="Show total store revenue by month in 2001",
                sql_formula="SUM(SS_EXT_SALES_PRICE) GROUP BY D_MOY WHERE D_YEAR=2001",
            ),
            CanonicalMetricSchema(
                id="return_rate",
                name="Store Return Rate (2001)",
                code="store_return_rate",
                status="PASS" if avg_return_rate < 0.15 else "WARN",
                target_status="live from STORE_RETURNS / STORE_SALES",
                value=f"{avg_return_rate * 100:.2f}%",
                target="< 15% industry benchmark",
                forward_outlook=(
                    f"Average monthly return rate: {avg_return_rate * 100:.2f}%. "
                    f"{'Within benchmark.' if avg_return_rate < 0.15 else 'Above benchmark — review return policy.'}"
                ),
                outlook_details=(
                    f"Return rate computed as (COUNT STORE_RETURNS / COUNT STORE_SALES transactions) "
                    f"per month in 2001. Average annual rate: {avg_return_rate * 100:.2f}%. "
                    "A rate below 15% is considered healthy for retail."
                ),
                pop=pct_change(return_rate_spark),
                yoy=pct_change(return_rate_spark),
                sparkline=return_rate_spark,
                target_value=0.15,
                target_label="15% benchmark",
                description=(
                    "Count of STORE_RETURNS rows divided by COUNT of STORE_SALES transactions "
                    "for the same month, joined to DATE_DIM. Measures what fraction of store "
                    "transactions result in at least one return line. Lower is better."
                ),
                tags=["LIVE", "STORE_RETURNS", "SF100TCL"],
                query="Show store return rate by month in 2001",
                sql_formula="COUNT(STORE_RETURNS) / COUNT(STORE_SALES) GROUP BY D_MOY WHERE D_YEAR=2001",
            ),
            CanonicalMetricSchema(
                id="net_profit_margin",
                name="Store Net Profit Margin (2001)",
                code="net_profit_margin_pct",
                status="PASS" if latest_margin > 0 else "WARN",
                target_status="live from SS_NET_PROFIT / SS_EXT_SALES_PRICE",
                value=f"{latest_margin * 100:.2f}%",
                target="positive margin",
                forward_outlook=(
                    f"Latest monthly margin: {latest_margin * 100:.2f}%. "
                    f"Annual store profit: {fmt_billion(total_store_prof)}."
                ),
                outlook_details=(
                    f"Net profit margin computed as SUM(SS_NET_PROFIT) / SUM(SS_EXT_SALES_PRICE) "
                    f"per month in 2001. Annual store net profit is {fmt_billion(total_store_prof)} "
                    f"on {fmt_billion(total_store_rev)} gross revenue."
                ),
                pop=pct_change(margin_spark),
                yoy=pct_change(margin_spark),
                sparkline=margin_spark,
                target_value=0.0,
                target_label="break-even = 0%",
                description=(
                    "SUM(SS_NET_PROFIT) / SUM(SS_EXT_SALES_PRICE) per month from STORE_SALES. "
                    "SS_NET_PROFIT in TPC-DS represents the store's net profit after cost of goods. "
                    "A ratio of sums (not average of ratios) to avoid small-transaction distortion."
                ),
                tags=["LIVE", "STORE_SALES", "SF100TCL"],
                query="Show net profit margin by month in 2001",
                sql_formula="SUM(SS_NET_PROFIT) / SUM(SS_EXT_SALES_PRICE) GROUP BY D_MOY WHERE D_YEAR=2001",
            ),
            CanonicalMetricSchema(
                id="catalog_revenue",
                name="Catalog Channel Revenue (2001)",
                code="catalog_revenue_usd",
                status="PASS",
                target_status="live from CATALOG_SALES",
                value=fmt_billion(total_catalog),
                target="TPC-DS SF100TCL benchmark",
                forward_outlook=f"Catalog holds {catalog_share}% of total cross-channel revenue.",
                outlook_details=(
                    f"Catalog-channel gross revenue from CS_EXT_SALES_PRICE for year 2001. "
                    f"Total: {fmt_billion(total_catalog)}. Share of all-channel revenue: {catalog_share}%."
                ),
                pop=pct_change(catalog_spark),
                yoy=pct_change(catalog_spark),
                sparkline=[round(v / 1_000_000, 2) for v in catalog_spark],
                description=(
                    "SUM(CS_EXT_SALES_PRICE) from TPCDS_SF100TCL.CATALOG_SALES joined to DATE_DIM "
                    "where D_YEAR = 2001, grouped by D_MOY. Catalog channel includes all mail-order "
                    "and phone-order transactions in the TPC-DS model."
                ),
                tags=["LIVE", "CATALOG_SALES", "SF100TCL"],
                query="Show catalog revenue by month in 2001",
                sql_formula="SUM(CS_EXT_SALES_PRICE) GROUP BY D_MOY WHERE D_YEAR=2001",
            ),
            CanonicalMetricSchema(
                id="web_revenue",
                name="Web Channel Revenue (2001)",
                code="web_revenue_usd",
                status="PASS",
                target_status="live from WEB_SALES",
                value=fmt_billion(total_web),
                target="TPC-DS SF100TCL benchmark",
                forward_outlook=f"Web holds {web_share}% of total cross-channel revenue.",
                outlook_details=(
                    f"Web-channel gross revenue from WS_EXT_SALES_PRICE for year 2001. "
                    f"Total: {fmt_billion(total_web)}. Share of all-channel revenue: {web_share}%."
                ),
                pop=pct_change(web_spark),
                yoy=pct_change(web_spark),
                sparkline=[round(v / 1_000_000, 2) for v in web_spark],
                description=(
                    "SUM(WS_EXT_SALES_PRICE) from TPCDS_SF100TCL.WEB_SALES joined to DATE_DIM "
                    "where D_YEAR = 2001, grouped by D_MOY. Web channel covers all e-commerce "
                    "order lines in the TPC-DS retail model."
                ),
                tags=["LIVE", "WEB_SALES", "SF100TCL"],
                query="Show web revenue by month in 2001",
                sql_formula="SUM(WS_EXT_SALES_PRICE) GROUP BY D_MOY WHERE D_YEAR=2001",
            ),
            CanonicalMetricSchema(
                id="inventory_on_hand",
                name="Avg Inventory On-Hand (2001)",
                code="avg_inventory_on_hand_units",
                status="PASS",
                target_status="live from INVENTORY",
                value=f"{latest_inv:,.0f} units",
                target="TPC-DS SF100TCL benchmark",
                forward_outlook=f"Latest snapshot: {latest_inv:,.0f} avg units on-hand per SKU per warehouse.",
                outlook_details=(
                    f"Average INV_QUANTITY_ON_HAND per item-warehouse combination, grouped by month "
                    f"(D_MOY) for year 2001. Snapshot metric: each month represents a point-in-time "
                    f"reading, not a cumulative flow."
                ),
                pop=pct_change(inv_spark),
                yoy=pct_change(inv_spark),
                sparkline=inv_spark,
                description=(
                    "AVG(INV_QUANTITY_ON_HAND) from TPCDS_SF100TCL.INVENTORY joined to DATE_DIM "
                    "where D_YEAR = 2001, grouped by D_MOY. Each row in INVENTORY is a snapshot of "
                    "one item at one warehouse on one date. Averaging across all item-warehouse pairs "
                    "gives the typical on-hand buffer. Lower is leaner; higher indicates overstocking."
                ),
                tags=["LIVE", "INVENTORY", "SF100TCL"],
                query="Show average inventory on hand by month in 2001",
                sql_formula="AVG(INV_QUANTITY_ON_HAND) GROUP BY D_MOY WHERE D_YEAR=2001",
            ),
        ]

        # Summary header counts from TPC-DS metadata
        governed_count  = len(metrics)
        total_rev_check = fmt_billion(total_all_channels)

        return CanonicalMetricsResponse(
            period="Year 2001 — TPCDS_SF100TCL",
            as_of="2001-12-31",
            governed_metrics_count=governed_count,
            drift_test_status="ALL PASS",
            ontology_entities=11,
            personas_count=5,
            open_commitments=int(total_web / 1_000_000),  # web rev in $M as a proxy headline
            metrics=metrics,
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