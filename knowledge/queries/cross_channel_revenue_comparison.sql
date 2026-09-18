-- <query cross_channel_revenue_comparison>
-- <description>Side-by-side store vs catalog vs web channel revenue for one or two years. Uses a UNION ALL of three channel aggregations, each pre-filtered by date. Essential for executive channel-mix reporting.</description>
-- <best_practice>For multi-channel UNION queries, push the date filter into each branch CTE to avoid materializing full fact tables. Name all output columns identically across branches before UNION ALL.</best_practice>
-- <query>
WITH date_spine AS (
    SELECT D_DATE_SK, D_YEAR
    FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.DATE_DIM
    WHERE D_YEAR IN (2001, 2002)
),
store_rev AS (
    SELECT
        d.D_YEAR            AS year,
        'Store'             AS channel,
        SUM(ss.SS_EXT_SALES_PRICE) AS revenue,
        SUM(ss.SS_NET_PROFIT)      AS net_profit,
        COUNT(DISTINCT ss.SS_TICKET_NUMBER) AS transactions
    FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.STORE_SALES ss
    INNER JOIN date_spine d ON ss.SS_SOLD_DATE_SK = d.D_DATE_SK
    GROUP BY d.D_YEAR
),
catalog_rev AS (
    SELECT
        d.D_YEAR            AS year,
        'Catalog'           AS channel,
        SUM(cs.CS_EXT_SALES_PRICE) AS revenue,
        SUM(cs.CS_NET_PROFIT)      AS net_profit,
        COUNT(DISTINCT cs.CS_ORDER_NUMBER) AS transactions
    FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.CATALOG_SALES cs
    INNER JOIN date_spine d ON cs.CS_SOLD_DATE_SK = d.D_DATE_SK
    GROUP BY d.D_YEAR
),
web_rev AS (
    SELECT
        d.D_YEAR            AS year,
        'Web'               AS channel,
        SUM(ws.WS_EXT_SALES_PRICE) AS revenue,
        SUM(ws.WS_NET_PROFIT)      AS net_profit,
        COUNT(DISTINCT ws.WS_ORDER_NUMBER) AS transactions
    FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.WEB_SALES ws
    INNER JOIN date_spine d ON ws.WS_SOLD_DATE_SK = d.D_DATE_SK
    GROUP BY d.D_YEAR
)
SELECT year, channel, revenue, net_profit, transactions
FROM (
    SELECT * FROM store_rev
    UNION ALL
    SELECT * FROM catalog_rev
    UNION ALL
    SELECT * FROM web_rev
)
ORDER BY year, revenue DESC NULLS LAST
LIMIT 30;
-- </query>
