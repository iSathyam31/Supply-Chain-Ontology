-- <query catalog_shipping_delay_analysis>
-- <description>Average days between order date and ship date per warehouse for catalog orders in a given year. Identifies warehouses with fulfillment delays. Joins DATE_DIM twice — once for order date, once for ship date.</description>
-- <best_practice>When joining DATE_DIM twice (order date + ship date), use two separate CTEs or aliases. DATEDIFF is safer than date subtraction for cross-database compatibility.</best_practice>
-- <query>
WITH order_dates AS (
    SELECT D_DATE_SK, D_DATE
    FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.DATE_DIM
    WHERE D_YEAR = 2001
),
all_dates AS (
    SELECT D_DATE_SK, D_DATE
    FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.DATE_DIM
),
catalog_delays AS (
    SELECT
        cs.CS_WAREHOUSE_SK,
        AVG(DATEDIFF(day, od.D_DATE, sd.D_DATE)) AS avg_ship_delay_days,
        MIN(DATEDIFF(day, od.D_DATE, sd.D_DATE)) AS min_delay_days,
        MAX(DATEDIFF(day, od.D_DATE, sd.D_DATE)) AS max_delay_days,
        COUNT(*)                                  AS order_count,
        SUM(cs.CS_EXT_SALES_PRICE)               AS total_revenue
    FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.CATALOG_SALES cs
    INNER JOIN order_dates od ON cs.CS_SOLD_DATE_SK = od.D_DATE_SK
    INNER JOIN all_dates   sd ON cs.CS_SHIP_DATE_SK = sd.D_DATE_SK
    WHERE cs.CS_SHIP_DATE_SK IS NOT NULL
    GROUP BY cs.CS_WAREHOUSE_SK
)
SELECT
    w.W_WAREHOUSE_NAME,
    w.W_STATE,
    w.W_CITY,
    cd.avg_ship_delay_days,
    cd.min_delay_days,
    cd.max_delay_days,
    cd.order_count,
    cd.total_revenue
FROM catalog_delays cd
INNER JOIN SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.WAREHOUSE w
    ON cd.CS_WAREHOUSE_SK = w.W_WAREHOUSE_SK
ORDER BY avg_ship_delay_days DESC NULLS LAST
LIMIT 20;
-- </query>
