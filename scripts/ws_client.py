import asyncio
import json
import sys

import websockets


async def main(token: str, table: str):
    url = f"ws://localhost:8000/realtime/v1?token={token}"
    async with websockets.connect(url) as ws:
        await ws.send(json.dumps({"action": "subscribe", "table": table}))
        async for message in ws:
            print(message)


asyncio.run(main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "todos"))