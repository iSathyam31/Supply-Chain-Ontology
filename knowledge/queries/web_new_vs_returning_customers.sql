-- <query web_new_vs_returning_customers>
-- <description>Splits web channel customers in 2001 into new (first ever web order in 2001) vs returning (had a web order before 2001). Shows revenue, order count, and average order value for each cohort. Useful for acquisition vs retention revenue analysis.</description>
-- <best_practice>To determine if a customer is "new", find their first-ever web order date and check whether it falls within the current year. Use WS_BILL_CUSTOMER_SK (not ship) for revenue attribution. Filter out NULL customer keys.</best_practice>
-- <query>
WITH all_web_orders AS (
    SELECT
        ws.WS_BILL_CUSTOMER_SK          AS customer_sk,
        MIN(ws.WS_SOLD_DATE_SK)         AS first_order_date_sk
    FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.WEB_SALES ws
    WHERE ws.WS_BILL_CUSTOMER_SK IS NOT NULL
    GROUP BY ws.WS_BILL_CUSTOMER_SK
),
year_2001_dates AS (
    SELECT D_DATE_SK
    FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.DATE_DIM
    WHERE D_YEAR = 2001
),
customers_2001 AS (
    SELECT
        ws.WS_BILL_CUSTOMER_SK          AS customer_sk,
        SUM(ws.WS_EXT_SALES_PRICE)      AS revenue_2001,
        COUNT(DISTINCT ws.WS_ORDER_NUMBER) AS orders_2001
    FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.WEB_SALES ws
    INNER JOIN year_2001_dates d ON ws.WS_SOLD_DATE_SK = d.D_DATE_SK
    WHERE ws.WS_BILL_CUSTOMER_SK IS NOT NULL
    GROUP BY ws.WS_BILL_CUSTOMER_SK
)
SELECT
    CASE
        WHEN awo.first_order_date_sk IN (SELECT D_DATE_SK FROM year_2001_dates)
        THEN 'New Customer'
        ELSE 'Returning Customer'
    END                                                      AS customer_type,
    COUNT(*)                                                 AS customer_count,
    SUM(c.revenue_2001)                                      AS total_revenue,
    SUM(c.orders_2001)                                       AS total_orders,
    AVG(c.revenue_2001)                                      AS avg_revenue_per_customer,
    AVG(c.revenue_2001 / NULLIF(c.orders_2001, 0))           AS avg_order_value
FROM customers_2001 c
INNER JOIN all_web_orders awo ON c.customer_sk = awo.customer_sk
GROUP BY customer_type
ORDER BY total_revenue DESC NULLS LAST
LIMIT 10;
-- </query>
