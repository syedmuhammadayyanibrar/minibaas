DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolename='anon') THEN
        CREATE ROLE anon NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolename='authenticated') THEN
        CREATE ROLE authenticated NOLOGIN;
    END IF;
END
$$;

GRANT USAGE ON SCHEMA public TO anon, authenticated;
GRANT USAGE ON SCHEMA auth TO anon, authenticated;

CREATE OR REPLACE FUNCTION auth.uuid() RETURNS uuid
LANGUAGE sql STABLE as $$
    SELECT nullif(current_setting('request.jwt.claim.sub', true),'')::uuid
$$;

ALTER DEFAULT PRIVILEGES IN SCHEMA public 
    GRANT SELECT, INSERT , UPDATE, DELETE ON TABLES TO authenticated;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO authenticated