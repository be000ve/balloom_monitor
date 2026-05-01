from fastapi import FastAPI, Query, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles

from app.bootstrap import init_database
from app.config import APP_NAME, APP_VERSION, STATIC_DIR
from app.database import SessionLocal
from app.routers import api, pages
from app.security import get_user_by_token
from app.services import manager


app = FastAPI(title=APP_NAME, version=APP_VERSION)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
app.include_router(pages.router)
app.include_router(api.router)


@app.on_event("startup")
def on_startup() -> None:
    init_database()


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "app": APP_NAME, "version": APP_VERSION}


@app.websocket("/ws/telemetry")
async def telemetry_websocket(websocket: WebSocket, token: str | None = Query(default=None)) -> None:
    if not token:
        await websocket.close(code=1008)
        return
    with SessionLocal() as db:
        user = get_user_by_token(db, token)
        if not user:
            await websocket.close(code=1008)
            return
    await manager.connect(websocket)
    await websocket.send_json({"type": "hello", "message": "telemetry websocket connected"})
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)

