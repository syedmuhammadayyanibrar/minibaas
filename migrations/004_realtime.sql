CREATE SCHEMA IF NOT EXISTS realtime;

CREATE OR REPLACE FUNCTION realtime.notify_change() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    pk_col  text := TG_ARGV[0];
    rec     jsonb;
    payload jsonb;
BEGIN
    IF TG_OP = 'DELETE' THEN
        rec := to_jsonb(OLD);
    ELSE
        rec := to_jsonb(NEW);
    END IF;

    payload := jsonb_build_object(
        'table',  TG_TABLE_NAME,
        'type',   TG_OP,
        'pk',     rec -> pk_col,
        'record', rec
    );

    -- pg_notify payloads must be under 8000 bytes. If too big, send the key only.
    IF octet_length(payload::text) > 7500 THEN
        payload := jsonb_build_object(
            'table',     TG_TABLE_NAME,
            'type',      TG_OP,
            'pk',        rec -> pk_col,
            'record',    NULL::jsonb,
            'truncated', true
        );
    END IF;

    PERFORM pg_notify('table_changes', payload::text);
    RETURN NULL;
END;
$$;

CREATE TRIGGER todos_realtime
AFTER INSERT OR UPDATE OR DELETE ON public.todos
FOR EACH ROW EXECUTE FUNCTION realtime.notify_change('id');