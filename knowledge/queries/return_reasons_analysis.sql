-- <query return_reasons_analysis>
-- <description>Store return counts and total return amounts grouped by reason description for a given year. Uses REASON dimension to decode reason codes into human-readable labels.</description>
-- <best_practice>STORE_RETURNS uses SR_RETURNED_DATE_SK (not SR_SOLD_DATE_SK) for the return date. Always filter on the returned date to measure when returns happen, not when original sale occurred.</best_practice>
-- <query>
WITH date_filter AS (
    SELECT D_DATE_SK
    FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.DATE_DIM
    WHERE D_YEAR = 2001
),
returns_agg AS (
    SELECT
        sr.SR_REASON_SK                      AS reason_sk,
        COUNT(*)                             AS return_count,
        SUM(sr.SR_RETURN_AMT)               AS total_return_amt,
        SUM(sr.SR_RETURN_QUANTITY)          AS total_units_returned,
        AVG(sr.SR_RETURN_AMT)               AS avg_return_amt
    FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.STORE_RETURNS sr
    INNER JOIN date_filter d ON sr.SR_RETURNED_DATE_SK = d.D_DATE_SK
    WHERE sr.SR_REASON_SK IS NOT NULL
    GROUP BY sr.SR_REASON_SK
)
SELECT
    r.R_REASON_DESC                   AS return_reason,
    ra.return_count,
    ra.total_return_amt,
    ra.total_units_returned,
    ra.avg_return_amt
FROM returns_agg ra
INNER JOIN SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.REASON r
    ON ra.reason_sk = r.R_REASON_SK
ORDER BY ra.total_return_amt DESC NULLS LAST
LIMIT 20;
-- </query>
