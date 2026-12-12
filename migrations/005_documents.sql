CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE public.documents (
    id         bigserial PRIMARY KEY,
    user_id    uuid NOT NULL DEFAULT auth.uid(),
    content    text NOT NULL,
    embedding  vector(384),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX documents_embedding_idx
    ON public.documents USING hnsw (embedding vector_cosine_ops);

ALTER TABLE public.documents ENABLE ROW LEVEL SECURITY;

CREATE POLICY documents_select ON public.documents FOR SELECT TO authenticated
    USING (user_id = auth.uid());
CREATE POLICY documents_insert ON public.documents FOR INSERT TO authenticated
    WITH CHECK (user_id = auth.uid());
CREATE POLICY documents_update ON public.documents FOR UPDATE TO authenticated
    USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());
CREATE POLICY documents_delete ON public.documents FOR DELETE TO authenticated
    USING (user_id = auth.uid());