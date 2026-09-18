-- <query web_sales_by_category>
-- <description>Top product categories by revenue on the web channel for a given year. Aggregates web sales by item first (surrogate key), then joins to item dimension for category labels. Avoids joining the massive WEB_SALES table to ITEM before aggregation.</description>
-- <best_practice>Aggregate the fact table by surrogate keys first (cheap), then join dimension tables for labels (small result set join). Never join dimensions before GROUP BY on billion-row tables.</best_practice>
-- <query>
WITH date_filter AS (
    SELECT D_DATE_SK
    FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.DATE_DIM
    WHERE D_YEAR = 2001
),
current_items AS (
    SELECT I_ITEM_SK, I_CATEGORY, I_CLASS
    FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.ITEM
    WHERE I_REC_END_DATE IS NULL
),
web_agg AS (
    SELECT
        ws.WS_ITEM_SK,
        SUM(ws.WS_EXT_SALES_PRICE) AS total_revenue,
        SUM(ws.WS_QUANTITY)        AS total_units,
        COUNT(DISTINCT ws.WS_ORDER_NUMBER) AS order_count
    FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.WEB_SALES ws
    INNER JOIN date_filter d ON ws.WS_SOLD_DATE_SK = d.D_DATE_SK
    GROUP BY ws.WS_ITEM_SK
)
SELECT
    ci.I_CATEGORY                               AS category,
    ci.I_CLASS                                  AS class,
    SUM(wa.total_revenue)                       AS total_revenue,
    SUM(wa.total_units)                         AS total_units,
    SUM(wa.order_count)                         AS total_orders
FROM web_agg wa
INNER JOIN current_items ci ON wa.WS_ITEM_SK = ci.I_ITEM_SK
GROUP BY ci.I_CATEGORY, ci.I_CLASS
ORDER BY total_revenue DESC NULLS LAST
LIMIT 20;
-- </query>
