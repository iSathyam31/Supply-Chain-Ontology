-- <query year_over_year_store_growth>
-- <description>Year-over-year revenue growth percentage per store between 2000 and 2001. Uses a self-join on the store_year_rev CTE to align current vs prior year. Includes store name, state, city from STORE dimension.</description>
-- <best_practice>For YoY comparisons, build one CTE with both years, then self-join on store_sk with year filter on each side. Use NULLIF to avoid divide-by-zero when prior year revenue is zero.</best_practice>
-- <query>
WITH date_spine AS (
    SELECT D_DATE_SK, D_YEAR
    FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.DATE_DIM
    WHERE D_YEAR IN (2000, 2001)
),
store_year_rev AS (
    SELECT
        ss.SS_STORE_SK,
        d.D_YEAR,
        SUM(ss.SS_EXT_SALES_PRICE) AS revenue
    FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.STORE_SALES ss
    INNER JOIN date_spine d ON ss.SS_SOLD_DATE_SK = d.D_DATE_SK
    GROUP BY ss.SS_STORE_SK, d.D_YEAR
),
yoy AS (
    SELECT
        curr.SS_STORE_SK,
        curr.revenue                                                   AS revenue_2001,
        prev.revenue                                                   AS revenue_2000,
        (curr.revenue - COALESCE(prev.revenue, 0))
            / NULLIF(COALESCE(prev.revenue, 0), 0) * 100              AS yoy_growth_pct
    FROM store_year_rev curr
    LEFT JOIN store_year_rev prev
        ON curr.SS_STORE_SK = prev.SS_STORE_SK AND prev.D_YEAR = 2000
    WHERE curr.D_YEAR = 2001
)
SELECT
    s.S_STORE_NAME,
    s.S_STATE,
    s.S_CITY,
    y.revenue_2001,
    y.revenue_2000,
    y.yoy_growth_pct
FROM yoy y
INNER JOIN SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.STORE s
    ON y.SS_STORE_SK = s.S_STORE_SK
ORDER BY y.yoy_growth_pct DESC NULLS LAST
LIMIT 20;
-- </query>
