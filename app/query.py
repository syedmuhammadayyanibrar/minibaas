"""Turns URL query params into safe SQL fragments."""
from fastapi import HTTPException

from app.schema_cache import Column, Table

OPS = {"eq": "=", "neq": "<>", "gt": ">", "gte": ">=", "lt": "<", "lte": "<="}
PATTERN_OPS = {"like": "LIKE", "ilike": "ILIKE"}
RESERVED = {"select", "order", "limit", "offset"}
DEFAULT_LIMIT = 100
MAX_LIMIT = 1000


def bad(msg: str) -> HTTPException:
    return HTTPException(status_code=400, detail=msg)


def qi(name: str) -> str:
    """Quote an identifier. Only ever call this with names that were validated
    against the schema cache."""
    return '"' + name.replace('"', '""') + '"'


def check_column(table: Table, name: str) -> Column:
    col = table.columns.get(name)
    if col is None:
        raise bad(f"unknown column '{name}' on table '{table.name}'")
    return col


def build_where(table: Table, items, args: list) -> str:
    """items: list of (key, raw_value) from the query string.
    Appends parameter values to `args` and returns the SQL for the WHERE body
    (without the word WHERE). Empty string means no filters."""
    clauses = []
    for key, raw in items:
        if key in RESERVED:
            continue
        col = check_column(table, key)
        op, dot, value = raw.partition(".")
        if not dot:
            raise bad(f"filter for '{key}' must look like op.value, e.g. eq.5")
        ref = f"t.{qi(key)}"

        if op in OPS:
            args.append(value)
            clauses.append(f"{ref} {OPS[op]} ${len(args)}::text::{qi(col.udt)}")
        elif op in PATTERN_OPS:
            args.append(value.replace("*", "%"))
            clauses.append(f"{ref}::text {PATTERN_OPS[op]} ${len(args)}")
        elif op == "is":
            keyword = {"null": "IS NULL", "true": "IS TRUE", "false": "IS FALSE"}.get(value)
            if keyword is None:
                raise bad("is filter must be is.null, is.true or is.false")
            clauses.append(f"{ref} {keyword}")
        elif op == "in":
            if not (value.startswith("(") and value.endswith(")")):
                raise bad("in filter must look like in.(1,2,3)")
            args.append([v.strip() for v in value[1:-1].split(",")])
            clauses.append(f"{ref} = ANY(${len(args)}::text[]::{qi(col.udt)}[])")
        else:
            raise bad(f"unknown operator '{op}'")
    return " AND ".join(clauses)


def build_order(table: Table, raw: str | None) -> str:
    if not raw:
        return ""
    parts = []
    for item in raw.split(","):
        name, _, direction = item.partition(".")
        direction = (direction or "asc").lower()
        if direction not in ("asc", "desc"):
            raise bad("order direction must be asc or desc")
        check_column(table, name)
        parts.append(f"t.{qi(name)} {direction.upper()}")
    return " ORDER BY " + ", ".join(parts)


def select_list(table: Table, raw: str | None) -> str:
    if raw and raw != "*":
        names = [n.strip() for n in raw.split(",")]
        for n in names:
            check_column(table, n)
    else:
        # Hide embedding vectors from default responses; they're huge.
        names = [c.name for c in table.columns.values() if c.udt != "vector"]
    return ", ".join(f"t.{qi(n)}" for n in names)


def parse_int(raw: str | None, default: int, name: str, maximum: int | None = None) -> int:
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError:
        raise bad(f"{name} must be an integer")
    if value < 0:
        raise bad(f"{name} must not be negative")
    return min(value, maximum) if maximum else value