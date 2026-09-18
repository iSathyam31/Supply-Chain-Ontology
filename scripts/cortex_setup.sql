-- Run as ACCOUNTADMIN after the metadata database exists.
-- This script contains no passwords, tokens, or private keys.

USE ROLE ACCOUNTADMIN;

CREATE ROLE IF NOT EXISTS SUPPLY_CHAIN_ONTOLOGY_APP
  COMMENT = 'Backend role for the Supply Chain Ontology application.';

CREATE WAREHOUSE IF NOT EXISTS SUPPLY_CHAIN_ONTOLOGY_WH
  WAREHOUSE_SIZE = 'XSMALL'
  AUTO_SUSPEND = 60
  AUTO_RESUME = TRUE
  INITIALLY_SUSPENDED = TRUE
  COMMENT = 'Small warehouse for controlled ontology query execution.';

GRANT USAGE ON WAREHOUSE SUPPLY_CHAIN_ONTOLOGY_WH
  TO ROLE SUPPLY_CHAIN_ONTOLOGY_APP;

GRANT USAGE ON DATABASE SUPPLY_CHAIN_ONTOLOGY_METADATA
  TO ROLE SUPPLY_CHAIN_ONTOLOGY_APP;
GRANT USAGE ON SCHEMA SUPPLY_CHAIN_ONTOLOGY_METADATA.DASH
  TO ROLE SUPPLY_CHAIN_ONTOLOGY_APP;
GRANT SELECT ON SEMANTIC VIEW
  SUPPLY_CHAIN_ONTOLOGY_METADATA.DASH.RETAIL_SALES_SPIKE
  TO ROLE SUPPLY_CHAIN_ONTOLOGY_APP;

-- The role needs to read the semantic view metadata and query the shared
-- TPC-DS source. Imported privileges are required for the shared database.
GRANT IMPORTED PRIVILEGES ON DATABASE SNOWFLAKE_SAMPLE_DATA
  TO ROLE SUPPLY_CHAIN_ONTOLOGY_APP;

-- Cortex Analyst access is granted through Snowflake's database role.
GRANT DATABASE ROLE SNOWFLAKE.CORTEX_USER
  TO ROLE SUPPLY_CHAIN_ONTOLOGY_APP;

-- Attach this role to a dedicated service user after creating one through
-- your organization's authentication process. Do not grant it to a shared
-- personal user by default.
-- GRANT ROLE SUPPLY_CHAIN_ONTOLOGY_APP TO USER <BACKEND_SERVICE_USER>;

SHOW GRANTS TO ROLE SUPPLY_CHAIN_ONTOLOGY_APP;