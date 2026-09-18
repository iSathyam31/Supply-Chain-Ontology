-- Expand the semantic view to include item and store dimensions.
-- Run as ACCOUNTADMIN in Snowsight after confirming access to TPCDS_SF100TCL.
--
-- This replaces the Phase 0 minimal view (date + store_sales only) with
-- a richer view that supports product/category/store breakdowns.

USE DATABASE SUPPLY_CHAIN_ONTOLOGY_METADATA;
USE SCHEMA DASH;
USE ROLE ACCOUNTADMIN;

CREATE OR REPLACE SEMANTIC VIEW DASH.RETAIL_SALES_SPIKE
  TABLES (
    store_sales AS SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.STORE_SALES
      PRIMARY KEY (SS_ITEM_SK, SS_TICKET_NUMBER)
      WITH SYNONYMS ('store transactions', 'in-store sales')
      COMMENT = 'Store sales line items from TPC-DS SF100TCL.',

    date_dim AS SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.DATE_DIM
      PRIMARY KEY (D_DATE_SK)
      WITH SYNONYMS ('calendar', 'dates')
      COMMENT = 'Calendar dimension for sales filtering and grouping.',

    item AS SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.ITEM
      PRIMARY KEY (I_ITEM_SK)
      WITH SYNONYMS ('product', 'sku', 'items')
      COMMENT = 'Product/item dimension with category and brand.',

    store AS SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.STORE
      PRIMARY KEY (S_STORE_SK)
      WITH SYNONYMS ('location', 'stores')
      COMMENT = 'Store location dimension.'
  )

  RELATIONSHIPS (
    sales_to_date AS
      store_sales (SS_SOLD_DATE_SK) REFERENCES date_dim (D_DATE_SK),

    sales_to_item AS
      store_sales (SS_ITEM_SK) REFERENCES item (I_ITEM_SK),

    sales_to_store AS
      store_sales (SS_STORE_SK) REFERENCES store (S_STORE_SK)
  )

  FACTS (
    store_sales.ext_sales_price AS SS_EXT_SALES_PRICE
      COMMENT = 'Extended sales price for a store line item.',
    store_sales.net_profit AS SS_NET_PROFIT
      COMMENT = 'Net profit; negative values are valid.',
    store_sales.quantity AS SS_QUANTITY
      COMMENT = 'Number of units sold.'
  )

  DIMENSIONS (
    -- Date dimensions
    date_dim.year   AS D_YEAR  WITH SYNONYMS ('calendar year', 'year'),
    date_dim.month  AS D_MOY   WITH SYNONYMS ('month of year', 'month'),

    -- Item / product dimensions
    item.category   AS I_CATEGORY   WITH SYNONYMS ('product category', 'category'),
    item.brand      AS I_BRAND      WITH SYNONYMS ('brand'),
    item.class      AS I_CLASS      WITH SYNONYMS ('product class', 'class'),
    item.product_name AS I_PRODUCT_NAME WITH SYNONYMS ('product name', 'product', 'item name'),

    -- Store dimensions
    store.name      AS S_STORE_NAME WITH SYNONYMS ('store name', 'store'),
    store.state     AS S_STATE      WITH SYNONYMS ('state'),
    store.city      AS S_CITY       WITH SYNONYMS ('city')
  )

  METRICS (
    store_sales.total_revenue AS SUM(store_sales.ext_sales_price)
      COMMENT = 'Total store revenue (sum of extended sales price).',
    store_sales.total_profit AS SUM(store_sales.net_profit)
      COMMENT = 'Total net profit across store sales.',
    store_sales.total_units AS SUM(store_sales.quantity)
      COMMENT = 'Total units sold.'
  )

  COMMENT = 'Retail sales semantic view — store sales with date, item, and store dimensions.';

-- Verify the expanded view
SHOW SEMANTIC VIEWS IN SCHEMA SUPPLY_CHAIN_ONTOLOGY_METADATA.DASH;
