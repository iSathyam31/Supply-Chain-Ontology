-- <query inventory_stockout_risk>
-- <description>Items with critically low inventory (5 or fewer units) grouped by warehouse. Flags products at risk of stockout. Uses current item version only (I_REC_END_DATE IS NULL) and sums inventory across date snapshots per item-warehouse pair.</description>
-- <best_practice>INVENTORY has one row per item-warehouse-date snapshot. Sum INV_QUANTITY_ON_HAND across dates to get a running total, or filter to the latest snapshot date for point-in-time views.</best_practice>
-- <query>
WITH inventory_summary AS (
    SELECT
        inv.INV_ITEM_SK,
        inv.INV_WAREHOUSE_SK,
        SUM(inv.INV_QUANTITY_ON_HAND) AS total_qty_on_hand
    FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.INVENTORY inv
    GROUP BY inv.INV_ITEM_SK, inv.INV_WAREHOUSE_SK
),
current_items AS (
    SELECT I_ITEM_SK, I_CATEGORY, I_PRODUCT_NAME, I_BRAND
    FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.ITEM
    WHERE I_REC_END_DATE IS NULL
)
SELECT
    w.W_WAREHOUSE_NAME,
    w.W_STATE,
    ci.I_CATEGORY,
    ci.I_BRAND,
    ci.I_PRODUCT_NAME,
    inv.total_qty_on_hand
FROM inventory_summary inv
INNER JOIN current_items ci     ON inv.INV_ITEM_SK      = ci.I_ITEM_SK
INNER JOIN SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL.WAREHOUSE w
    ON inv.INV_WAREHOUSE_SK = w.W_WAREHOUSE_SK
WHERE inv.total_qty_on_hand <= 5
ORDER BY inv.total_qty_on_hand ASC, w.W_WAREHOUSE_NAME
LIMIT 50;
-- </query>
