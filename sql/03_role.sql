-- The read-only role the agent connects as. The password is set by `rda init-db`
-- from RDA_AGENT_PASSWORD, never written here.
--
-- What makes it safe is this file, not the prompt:
--   * it can read the `agent` views and nothing else (no grant on `raw`, none on `public`);
--   * every transaction is read-only by default, so writes fail even if a grant slips in;
--   * a statement timeout stops runaway queries.
-- tests/test_role.py checks each of these against a live database.

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'agent_ro') THEN
        CREATE ROLE agent_ro LOGIN;
    END IF;
END $$;

ALTER ROLE agent_ro NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
ALTER ROLE agent_ro SET default_transaction_read_only = on;
ALTER ROLE agent_ro SET statement_timeout = '10s';
ALTER ROLE agent_ro SET search_path = agent;

REVOKE ALL ON SCHEMA raw FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA raw FROM PUBLIC;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;

GRANT USAGE ON SCHEMA agent TO agent_ro;
GRANT SELECT ON ALL TABLES IN SCHEMA agent TO agent_ro;
