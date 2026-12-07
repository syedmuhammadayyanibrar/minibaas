import asyncio
import json
from collections import defaultdict

import asyncpg
import jwt
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app import db, schema_cache
from app.config import settings
from app.query import qi
from app.security import decode_access_token

router = APIRouter(tags=["realtime"])


class Subscriber:
    def __init__(self, ws: WebSocket, claims: dict):
        self.ws = ws
        self.claims = claims
        self.queue: asyncio.Queue = asyncio.Queue(maxsize=100)

    async def send_loop(self):
        try:
            while True:
                msg = await self.queue.get()
                await self.ws.send_json(msg)
        except Exception:
            pass   # client went away; the handler's finally block cleans up


class Hub:
    def __init__(self):
        self.subs: dict[str, set[Subscriber]] = defaultdict(set)
        self._tasks: set[asyncio.Task] = set()   # keep refs so tasks aren't garbage collected

    def subscribe(self, table: str, sub: Subscriber):
        self.subs[table].add(sub)

    def unsubscribe(self, table: str, sub: Subscriber):
        self.subs[table].discard(sub)

    def remove(self, sub: Subscriber):
        for subs in self.subs.values():
            subs.discard(sub)

    # Called by asyncpg from the event loop when NOTIFY arrives. Must be sync.
    def on_notify(self, conn, pid, channel, payload):
        task = asyncio.create_task(self.dispatch(json.loads(payload)))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def visible(self, sub: Subscriber, event: dict) -> bool:
        """Can this subscriber SELECT the changed row? Ask Postgres, as them."""
        table = schema_cache.tables.get(event["table"])
        if table is None or len(table.primary_key) != 1:
            return False
        pk = table.primary_key[0]
        col = table.columns[pk]
        sql = (
            f"SELECT 1 FROM public.{qi(table.name)} AS t "
            f"WHERE t.{qi(pk)} = $1::text::{qi(col.udt)}"
        )
        try:
            async with db.rls_connection(sub.claims) as conn:
                return await conn.fetchval(sql, str(event["pk"])) is not None
        except asyncpg.PostgresError:
            return False

    async def dispatch(self, event: dict):
        for sub in list(self.subs.get(event["table"], ())):
            if event["type"] == "DELETE":
                msg = {"table": event["table"], "type": "DELETE", "pk": event["pk"]}
            else:
                if not await self.visible(sub, event):
                    continue
                msg = event
            try:
                sub.queue.put_nowait(msg)
            except asyncio.QueueFull:
                # Slow consumer: drop it rather than buffer without bound.
                self.remove(sub)
                await sub.ws.close(code=1013)


hub = Hub()


async def listen_forever(hub: Hub):
    """Hold one dedicated connection that LISTENs; reconnect if it dies.
    Events that happen while we're disconnected are lost (known limitation)."""
    while True:
        conn = None
        try:
            conn = await asyncpg.connect(settings.database_url)
            closed = asyncio.Event()
            conn.add_termination_listener(lambda c: closed.set())
            await conn.add_listener("table_changes", hub.on_notify)
            await closed.wait()
        except asyncio.CancelledError:
            if conn is not None and not conn.is_closed():
                await conn.close()
            raise
        except Exception as e:
            print("realtime listener error:", e)
        await asyncio.sleep(2)


@router.websocket("/realtime/v1")
async def realtime_ws(ws: WebSocket, token: str = ""):
    # Browsers can't set headers on WebSockets, so the token comes in the query string.
    # (Tradeoff: query strings end up in access logs. Short-lived tokens help.)
    try:
        claims = decode_access_token(token)
    except jwt.PyJWTError:
        await ws.close(code=4401)
        return

    await ws.accept()
    sub = Subscriber(ws, claims)
    sender = asyncio.create_task(sub.send_loop())
    try:
        while True:
            try:
                msg = await ws.receive_json()
            except (json.JSONDecodeError, KeyError):
                await ws.send_json({"error": "send JSON like {\"action\":\"subscribe\",\"table\":\"todos\"}"})
                continue
            if not isinstance(msg, dict):
                continue
            table = msg.get("table")
            if table not in schema_cache.tables:
                await ws.send_json({"error": f"unknown table {table}"})
                continue
            if msg.get("action") == "subscribe":
                hub.subscribe(table, sub)
                await ws.send_json({"ok": "subscribed", "table": table})
            elif msg.get("action") == "unsubscribe":
                hub.unsubscribe(table, sub)
                await ws.send_json({"ok": "unsubscribed", "table": table})
    except WebSocketDisconnect:
        pass
    finally:
        sender.cancel()
        hub.remove(sub)