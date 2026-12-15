"""Relay local synthesized PCM to a single browser connection per output."""

from __future__ import annotations

import asyncio
import socket
from uuid import uuid4

from fastapi import HTTPException, WebSocket, WebSocketDisconnect

from piano_ddsp_runtime.browser_audio import BROWSER_SAMPLE_RATE


BROWSER_DEVICE = {
    "id": "browser",
    "name": "当前浏览器",
    "backend": "browser",
    "default_sample_rate": BROWSER_SAMPLE_RATE,
    "channels": 2,
    "is_default": False,
}
_ports: dict[str, int] = {}


def browser_port(token: str | None) -> int:
    port = _ports.pop(token, None) if token else None
    if port is None:
        raise HTTPException(status_code=409, detail="浏览器音频连接已关闭，请重新开始")
    return port


async def relay_browser_audio(websocket: WebSocket) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as receiver:
        receiver.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 32768)
        receiver.bind(("127.0.0.1", 0))
        receiver.setblocking(False)
        loop = asyncio.get_running_loop()
        token = uuid4().hex
        await websocket.accept()
        disconnect = asyncio.create_task(websocket.receive())
        send = None
        try:
            _ports[token] = receiver.getsockname()[1]
            await websocket.send_json({"token": token})

            async def forward() -> None:
                while True:
                    pcm = await asyncio.wait_for(loop.sock_recv(receiver, 8192), 30)
                    await asyncio.wait_for(websocket.send_bytes(pcm), 1)

            send = asyncio.create_task(forward())
            done, _ = await asyncio.wait((disconnect, send), return_when=asyncio.FIRST_COMPLETED)
            if send in done:
                send.result()
        except (TimeoutError, asyncio.TimeoutError, WebSocketDisconnect, OSError):
            pass
        finally:
            _ports.pop(token, None)
            tasks = [task for task in (disconnect, send) if task is not None]
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            disconnected = (
                not disconnect.cancelled()
                and disconnect.exception() is None
                and disconnect.result()["type"] == "websocket.disconnect"
            )
            if not disconnected:
                try:
                    await websocket.close()
                except (WebSocketDisconnect, OSError, RuntimeError):
                    pass
