-- <query customer_lifetime_value>
-- <description>Total spend, transaction count, and average order value per customer for a year, segmented by preferred customer flag. Aggregate store sales by customer first, then join to CUSTOMER dimension for segment labels. Shows which customer tier drives disproportionate value.</description>
-- <best_practice>Aggregate the fact table by customer surrogate key first (creates a small result set), then join to dimension tables. Filtering SS_CUSTOMER_SK IS NOT NULL before aggregation excludes anonymous transactions.</best_practice>
-- <query>
WITH date_filter AS (
    SELECT D_DATE_SK
    FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.DATE_DIM
    WHERE D_YEAR = 2001
),
customer_spend AS (
    SELECT
        ss.SS_CUSTOMER_SK,
        SUM(ss.SS_EXT_SALES_PRICE)      AS total_spend,
        SUM(ss.SS_NET_PROFIT)           AS total_profit,
        COUNT(DISTINCT ss.SS_TICKET_NUMBER) AS transaction_count,
        COUNT(*)                        AS line_items
    FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.STORE_SALES ss
    INNER JOIN date_filter d ON ss.SS_SOLD_DATE_SK = d.D_DATE_SK
    WHERE ss.SS_CUSTOMER_SK IS NOT NULL
    GROUP BY ss.SS_CUSTOMER_SK
)
SELECT
    c.C_PREFERRED_CUST_FLAG                            AS preferred_customer,
    COUNT(*)                                           AS customer_count,
    SUM(cs.total_spend)                                AS total_revenue,
    AVG(cs.total_spend)                                AS avg_lifetime_value,
    AVG(cs.transaction_count)                          AS avg_transactions,
    AVG(cs.total_spend / NULLIF(cs.transaction_count, 0)) AS avg_order_value
FROM customer_spend cs
INNER JOIN SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.CUSTOMER c
    ON cs.SS_CUSTOMER_SK = c.C_CUSTOMER_SK
GROUP BY c.C_PREFERRED_CUST_FLAG
ORDER BY avg_lifetime_value DESC NULLS LAST
LIMIT 10;
-- </query>
