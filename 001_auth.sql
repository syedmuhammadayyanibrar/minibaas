CREATE SCHEMA IF NOT EXISTS auth;

CREATE TABLE auth.user (
    id    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email text NOT NULL UNIQUE,
    password_hash text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
    );

CRETAE TABLE auth.sessions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES auth.user(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    revoked_at timestamptz
);


CREATE TABLE auth.refresh_tokens (
    id bigserial PRIMARY KEY,
    session_id uuid NOT NULL REFERENCES auth.sessions(id) ON DELETE CASCADE,
    token_hash text NOT NULL UNIQUE,
    used boolean NOT NULl DEFAULT false,
    expires_at timestamptz NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);