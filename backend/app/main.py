"""ChatUI backend entry point."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .api.routes import api_router, ws_router
from .auth_sso import router as auth_router
from .azauth import start_token_keeper
from .config import BACKEND_DIR, settings
from .knowledge import store
from .knowledge.watcher import get_watcher

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(name)s: %(levelname)s %(message)s",
)
log = logging.getLogger("chatui")

DIST = BACKEND_DIR.parent / "frontend" / "dist"


@asynccontextmanager
async def lifespan(_: FastAPI):
    store.init_db()
    watcher = get_watcher()
    watcher.start()
    start_token_keeper()
    log.info("ChatUI backend ready | provider=%s | knowledge=%s", settings.llm_provider, watcher.folder)
    yield
    watcher.stop()


app = FastAPI(title="ChatUI", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)
app.include_router(ws_router)
app.include_router(auth_router)


if (DIST / "index.html").exists():
    if (DIST / "assets").exists():
        app.mount("/assets", StaticFiles(directory=str(DIST / "assets")), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa_fallback(full_path: str) -> FileResponse:
        candidate = (DIST / full_path).resolve()
        if full_path and candidate.is_file() and str(candidate).startswith(str(DIST.resolve())):
            return FileResponse(candidate)
        return FileResponse(DIST / "index.html")
