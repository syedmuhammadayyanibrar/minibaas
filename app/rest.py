import json

import asyncpg
from fastapi import APIRouter, Body, Depends, HTTPException, Request

from app import db, schema_cache
from app.auth import optional_claims
from app.query import (
    DEFAULT_LIMIT,
    MAX_LIMIT,
    bad,
    build_order,
    build_where,
    check_column,
    parse_int,
    qi,
    select_list,
)

router = APIRouter(prefix="/rest/v1", tags=["rest"])

# Postgres SQLSTATE codes -> HTTP status
ERROR_STATUS = {
    "23505": 409,  # unique violation
    "23503": 409,  # foreign key violation
    "23502": 400,  # not null violation
    "23514": 400,  # check violation
    "22P02": 400,  # invalid text representation (e.g. id=eq.abc)
    "22003": 400,  # numeric out of range
}


def get_table(name: str):
    table = schema_cache.tables.get(name)
    if table is None:
        raise HTTPException(404, f"unknown table '{name}'")
    return table


async def run(claims: dict | None, sql: str, args: list) -> list[dict]:
    try:
        async with db.rls_connection(claims) as conn:
            rows = await conn.fetch(sql, *args)
    except asyncpg.PostgresError as e:
        if e.sqlstate == "42501":  # insufficient_privilege (also RLS WITH CHECK failures)
            raise HTTPException(401 if claims is None else 403, e.message)
        raise HTTPException(ERROR_STATUS.get(e.sqlstate, 400), e.message)
    return [dict(r) for r in rows]


@router.get("/{table_name}")
async def select_rows(
    table_name: str, request: Request, claims: dict | None = Depends(optional_claims)
):
    table = get_table(table_name)
    items = request.query_params.multi_items()   # keeps repeated keys: age=gte.18&age=lt.65
    params = dict(items)
    args: list = []

    where = build_where(table, items, args)
    sql = f"SELECT {select_list(table, params.get('select'))} FROM public.{qi(table.name)} AS t"
    if where:
        sql += f" WHERE {where}"
    sql += build_order(table, params.get("order"))
    sql += f" LIMIT {parse_int(params.get('limit'), DEFAULT_LIMIT, 'limit', MAX_LIMIT)}"
    sql += f" OFFSET {parse_int(params.get('offset'), 0, 'offset')}"
    return await run(claims, sql, args)


@router.post("/{table_name}", status_code=201)
async def insert_rows(
    table_name: str,
    body: dict | list[dict] = Body(...),
    claims: dict | None = Depends(optional_claims),
):
    table = get_table(table_name)
    rows = body if isinstance(body, list) else [body]
    if not rows:
        raise bad("empty body")
    keys = set(rows[0])
    if not keys:
        raise bad("rows need at least one column")
    if any(set(r) != keys for r in rows):
        raise bad("all rows in one request must have the same columns")
    for k in keys:
        check_column(table, k)

    cols = ", ".join(qi(k) for k in sorted(keys))
    # jsonb_populate_recordset lets Postgres do the type conversion for us.
    # Columns we don't list (id, user_id, created_at...) keep their DEFAULTs.
    sql = (
        f"INSERT INTO public.{qi(table.name)} AS t ({cols}) "
        f"SELECT {cols} FROM jsonb_populate_recordset(null::public.{qi(table.name)}, $1::jsonb) "
        f"RETURNING {select_list(table, None)}"
    )
    return await run(claims, sql, [json.dumps(rows)])


@router.patch("/{table_name}")
async def update_rows(
    table_name: str,
    request: Request,
    body: dict = Body(...),
    claims: dict | None = Depends(optional_claims),
):
    table = get_table(table_name)
    if not body:
        raise bad("empty body")
    for k in body:
        check_column(table, k)

    args: list = [json.dumps(body)]                 # becomes $1; filters start at $2
    where = build_where(table, request.query_params.multi_items(), args)
    if not where:
        raise bad("refusing to update without a filter")

    sets = ", ".join(f"{qi(k)} = r.{qi(k)}" for k in body)
    sql = (
        f"UPDATE public.{qi(table.name)} AS t SET {sets} "
        f"FROM jsonb_populate_record(null::public.{qi(table.name)}, $1::jsonb) AS r "
        f"WHERE {where} RETURNING {select_list(table, None)}"
    )
    return await run(claims, sql, args)


@router.delete("/{table_name}")
async def delete_rows(
    table_name: str, request: Request, claims: dict | None = Depends(optional_claims)
):
    table = get_table(table_name)
    args: list = []
    where = build_where(table, request.query_params.multi_items(), args)
    if not where:
        raise bad("refusing to delete without a filter")
    sql = (
        f"DELETE FROM public.{qi(table.name)} AS t "
        f"WHERE {where} RETURNING {select_list(table, None)}"
    )
    return await run(claims, sql, args)