-- <query promotion_roi_by_channel>
-- <description>Promotion ROI across store and web channels — total revenue driven, total discount cost, and revenue-per-discount-dollar. Identifies which promotions deliver the best return on discount spend. Joins PROMOTION dimension for names and channel flags.</description>
-- <best_practice>Alias promo surrogate keys uniformly (promo_sk) before UNION ALL so both branches share the same schema. Group after UNION ALL to aggregate cross-channel totals per promotion.</best_practice>
-- <query>
WITH date_filter AS (
    SELECT D_DATE_SK
    FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.DATE_DIM
    WHERE D_YEAR = 2001
),
store_promo AS (
    SELECT
        ss.SS_PROMO_SK                                      AS promo_sk,
        'Store'                                             AS channel,
        SUM(ss.SS_EXT_SALES_PRICE)                         AS revenue,
        SUM(ss.SS_EXT_LIST_PRICE - ss.SS_EXT_SALES_PRICE)  AS discount_cost,
        COUNT(DISTINCT ss.SS_TICKET_NUMBER)                 AS transactions
    FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.STORE_SALES ss
    INNER JOIN date_filter d ON ss.SS_SOLD_DATE_SK = d.D_DATE_SK
    WHERE ss.SS_PROMO_SK IS NOT NULL
    GROUP BY ss.SS_PROMO_SK
),
web_promo AS (
    SELECT
        ws.WS_PROMO_SK                                      AS promo_sk,
        'Web'                                               AS channel,
        SUM(ws.WS_EXT_SALES_PRICE)                         AS revenue,
        SUM(ws.WS_EXT_LIST_PRICE - ws.WS_EXT_SALES_PRICE)  AS discount_cost,
        COUNT(DISTINCT ws.WS_ORDER_NUMBER)                  AS transactions
    FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.WEB_SALES ws
    INNER JOIN date_filter d ON ws.WS_SOLD_DATE_SK = d.D_DATE_SK
    WHERE ws.WS_PROMO_SK IS NOT NULL
    GROUP BY ws.WS_PROMO_SK
),
all_promo AS (
    SELECT * FROM store_promo
    UNION ALL
    SELECT * FROM web_promo
)
SELECT
    p.P_PROMO_NAME,
    ap.channel,
    SUM(ap.revenue)                                            AS total_revenue,
    SUM(ap.discount_cost)                                      AS total_discount_cost,
    SUM(ap.transactions)                                       AS total_transactions,
    SUM(ap.revenue) / NULLIF(SUM(ap.discount_cost), 0)        AS revenue_per_discount_dollar
FROM all_promo ap
INNER JOIN SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.PROMOTION p ON ap.promo_sk = p.P_PROMO_SK
GROUP BY p.P_PROMO_NAME, ap.channel
ORDER BY total_revenue DESC NULLS LAST
LIMIT 25;
-- </query>
