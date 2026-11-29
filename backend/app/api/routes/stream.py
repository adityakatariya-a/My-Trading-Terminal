from __future__ import annotations

import hmac

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

router = APIRouter(tags=["stream"])


@router.websocket("/ws/v1/prices")
async def ws_prices(
    websocket: WebSocket,
    token: str | None = Query(default=None),
    symbols: str | None = Query(default=None),
) -> None:
    """Live price feed. Requires the engine token when one is configured."""
    settings = websocket.app.state.settings
    expected = settings.engine_api_token
    if expected and not (
        token is not None and hmac.compare_digest(token, expected)
    ):
        await websocket.close(code=4401)
        return

    stream = getattr(websocket.app.state, "stream", None)
    if stream is None or not stream.enabled:
        await websocket.close(code=1011, reason="live stream is disabled")
        return

    wanted = {item.strip().upper() for item in (symbols or "").split(",") if item.strip()}
    await websocket.accept()
    try:
        async with stream.subscribe() as queue:
            for tick in stream.latest_all():
                if not wanted or tick.symbol in wanted:
                    await websocket.send_json(tick.to_dict())
            while True:
                payload = await queue.get()
                if not wanted or payload["symbol"] in wanted:
                    await websocket.send_json(payload)
    except WebSocketDisconnect:
        return
    except Exception:  # noqa: BLE001 - client vanished mid-send
        return
