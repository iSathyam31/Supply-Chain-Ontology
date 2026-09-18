-- Dash migration Phase 0: TPC-DS source validation.
--
-- The project uses the unchanged shared dataset:
--   SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL
--
-- This database is shared and read-only. Do not create application objects
-- in it. A semantic view must be stored in a writable database and schema,
-- while its source tables can remain in TPCDS_SF100TCL.

-- Run scripts/create_metadata_database.sql first with a role that has
-- CREATE DATABASE permission. The underlying business data remains in the
-- unchanged shared TPC-DS database.
USE DATABASE SUPPLY_CHAIN_ONTOLOGY_METADATA;
CREATE SCHEMA IF NOT EXISTS DASH;

-- Confirm the source database and schema are visible to the current role.
SHOW SCHEMAS IN DATABASE SNOWFLAKE_SAMPLE_DATA;

SELECT TABLE_NAME, TABLE_TYPE, ROW_COUNT, BYTES
FROM SNOWFLAKE_SAMPLE_DATA.INFORMATION_SCHEMA.TABLES
WHERE TABLE_SCHEMA = 'TPCDS_SF100TCL'
  AND TABLE_NAME IN ('DATE_DIM', 'STORE_SALES')
ORDER BY TABLE_NAME;

-- Confirm the columns needed by the minimal sales question.
SELECT TABLE_NAME, COLUMN_NAME, DATA_TYPE, IS_NULLABLE
FROM SNOWFLAKE_SAMPLE_DATA.INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_SCHEMA = 'TPCDS_SF100TCL'
  AND (
      (TABLE_NAME = 'DATE_DIM' AND COLUMN_NAME IN ('D_DATE_SK', 'D_YEAR', 'D_MOY'))
      OR
      (TABLE_NAME = 'STORE_SALES' AND COLUMN_NAME IN (
          'SS_SOLD_DATE_SK', 'SS_EXT_SALES_PRICE', 'SS_NET_PROFIT'
      ))
  )
ORDER BY TABLE_NAME, ORDINAL_POSITION;

-- Read-only source smoke test. This does not scan the full fact table.
SELECT d.D_YEAR,
       SUM(s.SS_EXT_SALES_PRICE) AS TOTAL_STORE_REVENUE
FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.STORE_SALES AS s
JOIN SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.DATE_DIM AS d
  ON s.SS_SOLD_DATE_SK = d.D_DATE_SK
WHERE d.D_YEAR = 2001
GROUP BY d.D_YEAR;

-- Create the minimal semantic view in the writable application database.
-- The source tables remain in the unchanged shared TPC-DS dataset.
CREATE OR REPLACE SEMANTIC VIEW DASH.RETAIL_SALES_SPIKE
  TABLES (
    store_sales AS SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.STORE_SALES
      PRIMARY KEY (SS_ITEM_SK, SS_TICKET_NUMBER)
      WITH SYNONYMS ('store transactions', 'in-store sales')
      COMMENT = 'Store sales line items from TPC-DS SF100TCL.',

    date_dim AS SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.DATE_DIM
      PRIMARY KEY (D_DATE_SK)
      WITH SYNONYMS ('calendar', 'dates')
      COMMENT = 'Calendar dimension for sales filtering and grouping.'
  )

  RELATIONSHIPS (
    sales_to_date AS
      store_sales (SS_SOLD_DATE_SK) REFERENCES date_dim (D_DATE_SK)
  )

  FACTS (
    store_sales.ext_sales_price AS SS_EXT_SALES_PRICE
      COMMENT = 'Extended sales price for a store line item.',
    store_sales.net_profit AS SS_NET_PROFIT
      COMMENT = 'Net profit; negative values are valid.'
  )

  DIMENSIONS (
    date_dim.year AS D_YEAR WITH SYNONYMS ('calendar year'),
    date_dim.month AS D_MOY WITH SYNONYMS ('month of year')
  )

  METRICS (
    store_sales.total_revenue AS SUM(store_sales.ext_sales_price)
      COMMENT = 'Total store revenue.'
  )

  COMMENT = 'Phase 0 semantic-view spike for Dash retail sales.';

SHOW SEMANTIC VIEWS IN SCHEMA SUPPLY_CHAIN_ONTOLOGY_METADATA.DASH;
