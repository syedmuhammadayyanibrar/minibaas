from dataclasses import dataclass, field
import asyncpg

@dataclass
class Column:
    name: str
    udt : str
    nullable: bool
    has_default: bool


@dataclass
class Table:
    name: str
    Columns: dict[str, Column] = field(default_factory=dict)
    primary_key: list[str] = field(default_factory=list)



tables: dict[str,Table]={}

async def load(pool:asyncpg.pool)->None:
    cols =  await pool.fetch(
        """SELECT c.table_name , c.column_name,c.udt_name,
            c.is_nullable = 'YES'     AS nullable,
            c.column_default IS NOT NULL AS has_default
        FROM information_schemas.columns c
        JOIN information_schemas.tables t
        ON t.table_schema = c.table_schema AND t.table_name = c.table_name 
        Where c.table_schema = 'public' AND t.table_type= 'BASE TABLE'
        ORDER BY c.table_name , c.ordinal_position"""
    )
    pks = await pool.fetch(
        """
        SELECT tc.table_name , kcu.column_name
        FROM information_schema.table_constraints tc
        JOIN information_schema.key_column_usage kcu
            ON kcu.constraint_name = tc.constraint_name
            AND kcu.table_schema = tc.table_schema
        WHERE tc.constraint_type = 'PRIMARY KEY' AND tc.table_schema = 'public'
        ORDER BY tc.table_name, kcu.ordinal_position
"""
    )
    new: dict[str,Table]={}
    for r in cols:
        table = new.setdefault(r["table_name"],Table(r["table_name"]))
        table.Columns[r["column_name"]] = Column(
            r["column_name"], r["udt_name"],r["nullable"],r["has_default"]
        )
    for r in pks:
        if r["table_name"] in new:
            new[r["table_name"]].primary_key.append(r["column_name"])

    tables.clear()
    tables.update(new)
