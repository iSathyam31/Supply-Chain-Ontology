-- <query customer_geographic_revenue>
-- <description>Revenue and customer count by US state, based on customer's current billing address. Identifies geographic revenue concentration. Aggregates store sales by customer SK, then joins through CUSTOMER → CUSTOMER_ADDRESS for state labels.</description>
-- <best_practice>Use C_CURRENT_ADDR_SK (not all address history) to get each customer's current state. Join CUSTOMER_ADDRESS with CA_ADDRESS_SK = C_CURRENT_ADDR_SK. Filter out NULL states for clean grouping.</best_practice>
-- <query>
WITH date_filter AS (
    SELECT D_DATE_SK
    FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.DATE_DIM
    WHERE D_YEAR = 2001
),
customer_spend AS (
    SELECT
        ss.SS_CUSTOMER_SK,
        SUM(ss.SS_EXT_SALES_PRICE)          AS total_spend,
        COUNT(DISTINCT ss.SS_TICKET_NUMBER) AS transaction_count
    FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.STORE_SALES ss
    INNER JOIN date_filter d ON ss.SS_SOLD_DATE_SK = d.D_DATE_SK
    WHERE ss.SS_CUSTOMER_SK IS NOT NULL
    GROUP BY ss.SS_CUSTOMER_SK
)
SELECT
    ca.CA_STATE                                         AS state,
    COUNT(DISTINCT cs.SS_CUSTOMER_SK)                   AS customer_count,
    SUM(cs.total_spend)                                 AS total_revenue,
    AVG(cs.total_spend)                                 AS avg_spend_per_customer,
    SUM(cs.transaction_count)                           AS total_transactions
FROM customer_spend cs
INNER JOIN SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.CUSTOMER c
    ON cs.SS_CUSTOMER_SK = c.C_CUSTOMER_SK
INNER JOIN SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.CUSTOMER_ADDRESS ca
    ON c.C_CURRENT_ADDR_SK = ca.CA_ADDRESS_SK
WHERE ca.CA_STATE IS NOT NULL
GROUP BY ca.CA_STATE
ORDER BY total_revenue DESC NULLS LAST
LIMIT 30;
-- </query>
