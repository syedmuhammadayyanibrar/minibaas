import asyncio

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app import db
from app.auth import current_claims

router = APIRouter(prefix="/ai/v1", tags=["ai"])

_model = None


def get_model():
    global _model
    if _model is None:
        from fastembed import TextEmbedding     # imported lazily: heavy, downloads the model once

        _model = TextEmbedding("BAAI/bge-small-en-v1.5")
    return _model


def embed_sync(texts: list[str]) -> list[list[float]]:
    return [vec.tolist() for vec in get_model().embed(texts)]


async def embed(texts: list[str]) -> list[list[float]]:
    return await asyncio.to_thread(embed_sync, texts)


def to_pgvector(vec: list[float]) -> str:
    return "[" + ",".join(str(x) for x in vec) + "]"


class DocumentIn(BaseModel):
    content: str = Field(min_length=1, max_length=20_000)


class SearchIn(BaseModel):
    query: str = Field(min_length=1, max_length=2_000)
    k: int = Field(5, ge=1, le=50)


@router.post("/documents", status_code=201)
async def add_document(body: DocumentIn, claims: dict = Depends(current_claims)):
    [vec] = await embed([body.content])
    async with db.rls_connection(claims) as conn:
        row = await conn.fetchrow(
            "INSERT INTO public.documents (content, embedding) "
            "VALUES ($1, $2::text::vector) RETURNING id, content, created_at",
            body.content,
            to_pgvector(vec),
        )
    return dict(row)


@router.post("/search")
async def search(body: SearchIn, claims: dict = Depends(current_claims)):
    [vec] = await embed([body.query])
    qv = to_pgvector(vec)
    async with db.rls_connection(claims) as conn:
        rows = await conn.fetch(
            "SELECT id, content, 1 - (embedding <=> $1::text::vector) AS score "
            "FROM public.documents "
            "ORDER BY embedding <=> $1::text::vector "
            "LIMIT $2",
            qv,
            body.k,
        )
    return [dict(r) for r in rows]