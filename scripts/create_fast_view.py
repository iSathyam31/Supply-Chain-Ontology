import os
import snowflake.connector
from dotenv import load_dotenv

load_dotenv()

conn = snowflake.connector.connect(
    account=os.getenv("SNOWFLAKE_ACCOUNT"),
    user=os.getenv("SNOWFLAKE_USER"),
    password=os.getenv("SNOWFLAKE_PASSWORD"),
    warehouse=os.getenv("SNOWFLAKE_WAREHOUSE"),
    role="ACCOUNTADMIN",
)

with open("scripts/expand_semantic_view.sql", "r") as f:
    sql = f.read()

# Replace with the 10GB sample database (TPCDS_SF10TCL)
sql_fast = sql.replace("TPCDS_SF100TCL", "TPCDS_SF10TCL")
sql_fast = sql_fast.replace("RETAIL_SALES_SPIKE", "RETAIL_SALES_SPIKE_FAST")

for cur in conn.execute_string(sql_fast):
    for row in cur:
        print(row)

print("Successfully created DASH.RETAIL_SALES_SPIKE_FAST")
