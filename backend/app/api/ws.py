"""WebSocket /ws/runs/{run_id}?token=<jwt> — live messages of contracts/ws_messages.schema.json."""

import asyncio
import contextlib

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from backend.app.deps import AppContext, user_from_token
from backend.app.errors import ApiError
from backend.app.models import Run

router = APIRouter()


@router.websocket("/ws/runs/{run_id}")
async def run_socket(websocket: WebSocket, run_id: str, token: str | None = None) -> None:
    ctx: AppContext = websocket.app.state.ctx
    with ctx.session_factory() as db:
        try:
            user_from_token(token, ctx, db)
        except ApiError:
            await websocket.close(code=4401, reason="Unauthorized")
            return
        run = db.get(Run, run_id)
        if run is None:
            await websocket.close(code=4404, reason="Run not found")
            return
    manager = ctx.run_manager
    queue = manager.subscribe(run_id)  # subscribe before reading the snapshot so nothing is missed
    await websocket.accept()
    try:
        for msg in manager.initial_messages(run):
            await websocket.send_json(msg)

        async def sender() -> None:
            while True:
                await websocket.send_json(await queue.get())

        async def receiver() -> None:
            while True:
                data = await websocket.receive_json()
                if isinstance(data, dict) and data.get("type") == "ping":
                    await websocket.send_json({"type": "pong"})

        tasks = [asyncio.create_task(sender()), asyncio.create_task(receiver())]
        done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in pending:
            task.cancel()
        for task in done:
            with contextlib.suppress(WebSocketDisconnect, RuntimeError):
                task.result()
    except WebSocketDisconnect:
        pass
    finally:
        manager.unsubscribe(run_id, queue)
