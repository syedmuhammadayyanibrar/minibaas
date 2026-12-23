# minibaas

A small Supabase-style backend built from scratch in Python. Point it at a Postgres database and it gives you authentication, an auto-generated REST API for your tables, per-user data isolation enforced by Postgres itself, and (optionally) realtime updates, rate limiting and semantic search.

Built with FastAPI, asyncpg and Postgres. No ORM and no auth library: the interesting parts are written by hand.

## What it demonstrates

- **Auth:** argon2 password hashing, short-lived JWT access tokens, rotating refresh tokens with reuse detection.
- **Auto-generated REST API:** reads the database schema at startup and serves `GET/POST/PATCH/DELETE /rest/v1/{table}` with filtering, ordering and pagination.
- **Row Level Security:** permissions live in Postgres policies, not in Python. Every request runs as the right database role with the user's identity attached.
- **Safe dynamic SQL:** values are always parameters, and table/column names are checked against the real schema before use.

## Architecture

```
client ──HTTP──▶  FastAPI app
                    ├─ /auth/*          signup, login, refresh, logout
                    ├─ /rest/v1/*       schema introspection + query builder
                    ├─ /realtime/v1     WebSocket hub          (optional)
                    ├─ /ai/v1/*         embeddings + pgvector  (optional)
                    └─ rate limiter     Redis token bucket     (optional)
                         │
                         ▼ asyncpg pool
                    Postgres
                      ├─ auth.*        users, sessions, refresh tokens
                      ├─ public.*      your tables, protected by RLS policies
                      └─ roles         anon, authenticated
```

How a protected request works:

1. The client logs in and receives a JWT (valid 15 minutes) and a refresh token.
2. The client calls the REST API with `Authorization: Bearer <JWT>`.
3. FastAPI verifies the JWT signature and expiry. No database lookup is needed for this.
4. FastAPI opens a transaction, switches to the `authenticated` role and stores the user id in a transaction-local setting.
5. Postgres RLS policies compare each row's owner with that user id, so the user only ever sees and changes their own rows.

## Status

Tick these as you finish them.

- [ ] Auth service (signup, login, refresh with reuse detection, logout)
- [ ] Migrations runner
- [ ] Roles and Row Level Security policies
- [ ] Auto-generated REST API
- [ ] Realtime over WebSockets
- [ ] Rate limiting
- [ ] pgvector semantic search
- [ ] Tests
- [ ] Dockerized app and CI

## Quickstart

Requirements: Python 3.11+, Docker.

```bash
git clone <your-repo-url> minibaas
cd minibaas

python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env               # then set JWT_SECRET (see Configuration)

docker compose up -d db redis      # Postgres and Redis
python -m app.migrate              # create tables, roles and policies
uvicorn app.main:app --reload
```

Open http://localhost:8000/docs for the interactive API docs.

To run everything in containers instead:

```bash
docker compose up --build
```

## Try it

```bash
# 1. sign up (returns an access token and a refresh token)
curl -s -X POST localhost:8000/auth/signup \
  -H 'content-type: application/json' \
  -d '{"email":"a@test.com","password":"password123"}'

# 2. create a todo (use the access_token from step 1)
curl -s -X POST localhost:8000/rest/v1/todos \
  -H "authorization: Bearer $TOKEN" \
  -H 'content-type: application/json' \
  -d '{"title":"learn RLS"}'

# 3. query with filters, ordering and a limit
curl -s "localhost:8000/rest/v1/todos?done=eq.false&order=created_at.desc&limit=5" \
  -H "authorization: Bearer $TOKEN"
```

Sign up a second user and fetch `/rest/v1/todos` with their token. The list comes back empty, because the database hides user A's rows from user B.

### Query syntax

| Parameter | Example | Meaning |
|---|---|---|
| filter | `done=eq.false` | `WHERE done = false` |
| operators | `eq neq gt gte lt lte like ilike is in` | `id=in.(1,2,3)`, `title=ilike.*milk*`, `due=is.null` |
| `order` | `order=created_at.desc,title.asc` | sort by one or more columns |
| `select` | `select=id,title` | return only these columns |
| `limit`, `offset` | `limit=20&offset=40` | pagination (max limit 1000) |

`PATCH` and `DELETE` require at least one filter, so a missing filter can never wipe a table.

## Configuration

Settings are read from environment variables or a `.env` file.

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `JWT_SECRET` | yes | none | Secret used to sign tokens. Generate with `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `DATABASE_URL` | no | `postgresql://postgres:postgres@localhost:5432/mini_baas` | Postgres connection string |
| `REDIS_URL` | no | `redis://localhost:6379/0` | Used by the rate limiter |

Never commit `.env`. Only `.env.example` belongs in the repository.

## Project layout

```
app/
  main.py          app setup, routers, startup and shutdown
  config.py        settings from environment
  db.py            connection pool and the RLS-aware connection
  migrate.py       applies SQL files from migrations/ in order
  security.py      password hashing, JWT creation and verification
  auth.py          signup, login, refresh, logout, auth dependencies
  schema_cache.py  reads table and column info from the database
  query.py         turns URL parameters into safe SQL fragments
  rest.py          the generic /rest/v1/{table} endpoints
migrations/        numbered .sql files (append-only)
tests/             pytest suite
```

## Design decisions

| Decision | Alternative | Why |
|---|---|---|
| Permissions as Postgres RLS policies | Checks in Python code | Cannot be forgotten in one endpoint, and one source of truth |
| Transaction-local `set_config` for identity | Session-level `SET` | Safe with connection pooling, so identity cannot leak between requests |
| Hashed, rotating refresh tokens | One long-lived token | A stolen token is detectable, and the whole session can be revoked |
| Raw asyncpg and generated SQL | An ORM | Table access is dynamic, which an ORM cannot express |
| Whitelist and quote identifiers, parameterize values | Escape user input | Injection-safe by construction |
| Append-only SQL migrations | Editing old files | The database history is reproducible |

## Known limitations

- Access tokens cannot be revoked before they expire (15 minutes).
- The schema cache is loaded at startup, so new tables appear after a restart.
- Tokens use HS256 with a shared secret. Anything that can verify a token can also forge one.
- No email verification, password reset or MFA.
- Postgres error messages are returned to the client, which can reveal schema details.

## Tests

```bash
docker compose up -d db redis
python -m app.migrate
pytest -q
```

The suite covers auth (including refresh token reuse), RLS isolation between users, filter parsing and SQL injection attempts.

## What I'd build next

- Realtime updates through Postgres logical replication instead of LISTEN/NOTIFY.
- Per-API-key rate limits and usage metering.
- A retrieval evaluation script for the vector search, reporting recall at k.
- A small demo frontend and a live deployment.