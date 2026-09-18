-- Run this script once with a role that has CREATE DATABASE permission,
-- normally ACCOUNTADMIN or a delegated security/admin role.
-- The TPC-DS source database remains unchanged and read-only.

CREATE DATABASE IF NOT EXISTS SUPPLY_CHAIN_ONTOLOGY_METADATA
  COMMENT = 'Metadata and Cortex objects for the Supply Chain Ontology project.';

SHOW DATABASES LIKE 'SUPPLY_CHAIN_ONTOLOGY_METADATA';
