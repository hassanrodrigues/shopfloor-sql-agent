#!/bin/bash
# Create the database and its owner. Runs once, as the Postgres superuser, when the data volume
# is empty. Tables and the read-only role are in init.sql.
set -euo pipefail

psql -v ON_ERROR_STOP=1 -v password="$FACTORY_ADMIN_PASSWORD" -U postgres -d postgres <<'SQL'
-- Not a superuser. CREATEROLE lets it manage agent_ro, and only the roles it created itself.
CREATE ROLE factory_admin LOGIN CREATEROLE PASSWORD :'password';
CREATE DATABASE factory OWNER factory_admin;

-- Other roles have no business in the maintenance databases.
REVOKE CONNECT ON DATABASE postgres, template1 FROM PUBLIC;
SQL
