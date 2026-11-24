CREATE TABLE public.todos (
    id       bigserial PRIMARY KEY,
    user_id  uuid NOT NULL DEFAULT auth.uuid(),
    title    text NOT NULL
    done     boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE public.todos ENABLE ROW LEVEL SECURITY;

CREATE POLICY todos_select ON public.todos FOR SELECT TO authenticated
    USING (user_id = auth.uuid());

CREATE POLICY todos_insert ON public.todos FOR INSERT TO authenticated
    WITH CHECK (user_id= auth.uuid())

CREATE POLICY todos_update ON public.todos FOR UPDATE TO authenticated
    USING (user_id = auth.uid())
    WITH CHECK (user_id = auth.uid());

CREATE POLICY todos_delete ON public.todos FOR DELETE TO authenticated
    USING (user_id = auth.uid());