"""REST + WebSocket API routes."""
from __future__ import annotations

import asyncio
import functools
import threading
from pathlib import Path
from typing import Literal, get_args
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from ..agent.service import run_agent_stream, title_from
from ..auth_sso import require_user, ws_authorized
from ..azauth import AzureAuthError, is_configured as azure_configured
from ..config import settings
from ..provider_config import config_lock, persist_env, provider_updates, public_config
from ..connectors.graph import ConnectorError
from ..connectors.powerbi import PowerBIConnector
from ..connectors.sharepoint import SharePointConnector
from ..knowledge import store
from ..knowledge.retriever import index as retriever_index
from ..knowledge.watcher import get_watcher

api_router = APIRouter(prefix="/api", dependencies=[Depends(require_user)])
ws_router = APIRouter()


def handles_connector_errors(fn):
    """Turn connector/auth errors into JSON the UI can display."""

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except (ConnectorError, AzureAuthError, ValueError) as exc:
            return JSONResponse(status_code=502, content={"error": str(exc)})

    return wrapper


# ------------------------------------------------------------------ models --
class ChatRequest(BaseModel):
    conversation_id: int | None = None
    message: str


class FolderRequest(BaseModel):
    path: str


class SyncRequest(BaseModel):
    site_query: str | None = None
    site_id: str | None = None
    site_name: str = ""
    drive_id: str | None = None
    folder_path: str = ""


class PBIQueryRequest(BaseModel):
    workspace_id: str | None = None
    dataset_id: str | None = None
    dax: str


Provider = Literal["offline", "azure_openai", "openai", "anthropic", "yuxor", "ollama"]


class SettingsUpdate(BaseModel):
    llm_provider: Provider | None = None
    provider_config: dict[str, str] = Field(default_factory=dict, repr=False)
    llm_temperature: float | None = Field(None, ge=0, le=1)
    sharepoint_site: str | None = None
    powerbi_workspace_id: str | None = None


# ------------------------------------------------------------------ health --
@api_router.get("/health")
def health() -> dict:
    watcher = get_watcher()
    return {
        "status": "ok",
        "app": "ChatUI",
        "llm_provider": settings.llm_provider,
        "azure_configured": azure_configured(),
        "knowledge_dir": str(watcher.folder),
        "knowledge": store.knowledge_stats(),
        "watcher_running": bool(watcher._thread and watcher._thread.is_alive()),
    }


@api_router.get("/settings")
def get_settings_route() -> dict:
    return {
        "llm_provider": settings.llm_provider,
        "providers": list(get_args(Provider)),
        **public_config(),
        "azure": {
            "configured": azure_configured(),
            "tenant_id": settings.azure_tenant_id,
            "client_id": settings.azure_client_id,
        },
        "knowledge_dir": str(get_watcher().folder),
        "sharepoint_site": settings.sharepoint_site,
        "powerbi_workspace_id": settings.powerbi_workspace_id,
    }


@api_router.post("/settings")
def update_settings(body: SettingsUpdate, request: Request) -> dict:
    origin = request.headers.get("origin")
    if origin and urlsplit(origin).netloc != request.headers.get("host"):
        raise HTTPException(403, "Open Settings on the ChatUI server to make changes.")
    with config_lock:
        updates: dict = {}
        if body.llm_provider or body.provider_config or body.llm_temperature is not None:
            if not settings.auth_required and (not request.client or request.client.host not in ("127.0.0.1", "::1")):
                raise HTTPException(403, "Configure providers locally or enable sign-in for remote settings.")
            provider = body.llm_provider or settings.llm_provider
            updates.update(provider_updates(provider, body.provider_config))
            if body.llm_provider:
                updates["llm_provider"] = provider
            if body.llm_temperature is not None:
                updates["llm_temperature"] = body.llm_temperature
        if body.sharepoint_site is not None:
            updates["sharepoint_site"] = body.sharepoint_site
        if body.powerbi_workspace_id is not None:
            updates["powerbi_workspace_id"] = body.powerbi_workspace_id
        if updates:
            persist_env(updates)
        return get_settings_route()


# ---------------------------------------------------------- conversations ---
@api_router.get("/conversations")
def list_conversations() -> list[dict]:
    return [dict(r) for r in store.list_conversations()]


@api_router.post("/conversations")
def create_conversation() -> dict:
    cid = store.create_conversation()
    row = store.get_conversation(cid)
    return dict(row) if row else {"id": cid, "title": "New chat"}


@api_router.get("/conversations/{conversation_id}/messages")
def conversation_messages(conversation_id: int) -> list[dict]:
    return store.get_messages(conversation_id)


@api_router.patch("/conversations/{conversation_id}")
def rename_conversation(conversation_id: int, body: dict) -> dict:
    title = (body.get("title") or "").strip() or "New chat"
    store.rename_conversation(conversation_id, title)
    return {"id": conversation_id, "title": title}


@api_router.delete("/conversations/{conversation_id}")
def delete_conversation(conversation_id: int) -> dict:
    store.delete_conversation(conversation_id)
    return {"deleted": conversation_id}


@api_router.post("/chat")
def post_chat(body: ChatRequest) -> dict:
    conversation_id = body.conversation_id or store.create_conversation()
    row = store.get_conversation(conversation_id)
    if row and row["title"] == "New chat":
        store.rename_conversation(conversation_id, title_from(body.message))
    reply_parts: list[str] = []
    sources: list[dict] = []
    for ev in run_agent_stream(conversation_id, body.message):
        if ev["type"] == "delta":
            reply_parts.append(ev["text"])
        elif ev["type"] == "sources":
            sources = ev["sources"]
    return {
        "conversation_id": conversation_id,
        "reply": "".join(reply_parts),
        "sources": sources,
    }


# --------------------------------------------------------------- websocket --
@ws_router.websocket("/ws/chat")
async def ws_chat(websocket: WebSocket) -> None:
    await websocket.accept()
    if not ws_authorized(websocket):
        await websocket.close(code=4001, reason="Sign in required")
        return
    loop = asyncio.get_running_loop()
    try:
        while True:
            try:
                data = await websocket.receive_json()
            except Exception:  # noqa: BLE001
                return
            message = str(data.get("message") or "").strip()
            if not message:
                continue
            conversation_id = data.get("conversation_id")
            if not conversation_id:
                conversation_id = store.create_conversation(title=title_from(message))
            else:
                row = store.get_conversation(int(conversation_id))
                if not row:
                    conversation_id = store.create_conversation(title=title_from(message))
                elif row["title"] == "New chat":
                    store.rename_conversation(int(conversation_id), title_from(message))
            await websocket.send_json({"type": "conversation", "conversation_id": conversation_id})

            queue: asyncio.Queue = asyncio.Queue()
            conv_id = int(conversation_id)

            def producer() -> None:
                try:
                    for ev in run_agent_stream(conv_id, message):
                        loop.call_soon_threadsafe(queue.put_nowait, ev)
                except Exception as exc:  # noqa: BLE001
                    loop.call_soon_threadsafe(
                        queue.put_nowait, {"type": "error", "message": str(exc)}
                    )
                finally:
                    loop.call_soon_threadsafe(queue.put_nowait, None)

            threading.Thread(target=producer, daemon=True).start()
            while True:
                ev = await queue.get()
                if ev is None:
                    # guarantee clients always see a terminal event
                    await websocket.send_json({"type": "done"})
                    break
                await websocket.send_json(ev)
    except WebSocketDisconnect:
        return


# --------------------------------------------------------------- knowledge --
@api_router.get("/knowledge/files")
def knowledge_files() -> dict:
    rows = [dict(r) for r in store.list_files()]
    for r in rows:
        r["path"] = r["path"].replace("\\", "/")
    return {"files": rows, "stats": store.knowledge_stats(), "folder": str(get_watcher().folder)}


@api_router.get("/knowledge/files/{file_id}/content")
def knowledge_file_content(file_id: int) -> FileResponse:
    row = store.get_file_by_id(file_id)
    if row is None:
        raise HTTPException(404, "This file is no longer in the knowledge base.")
    root = settings.sharepoint_cache_dir if row["source_type"] == "sharepoint" else get_watcher().folder
    path = Path(row["path"]).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        raise HTTPException(404, "This indexed file is no longer available.")
    preview_types = {
        ".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif",
        ".txt": "text/plain", ".md": "text/plain", ".csv": "text/plain",
    }
    mime = preview_types.get(path.suffix.lower())
    return FileResponse(
        path, media_type=mime or "application/octet-stream", filename=row["name"],
        content_disposition_type="inline" if mime else "attachment",
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"},
    )


@api_router.post("/knowledge/scan")
def knowledge_scan() -> dict:
    result = get_watcher().scan_now()
    return {**result, "stats": store.knowledge_stats()}


@api_router.post("/knowledge/set-folder")
@handles_connector_errors
def knowledge_set_folder(body: FolderRequest) -> dict:
    watcher = get_watcher()
    result = watcher.set_folder(body.path)
    persist_env({"KNOWLEDGE_DIR": watcher.folder})
    return result


@api_router.get("/knowledge/search")
def knowledge_search(q: str, top_k: int = 8) -> list[dict]:
    return retriever_index.search(q, top_k=min(max(top_k, 1), 20))


# -------------------------------------------------------------- sharepoint --
@api_router.get("/sharepoint/status")
def sharepoint_status() -> dict:
    return {
        "azure_configured": azure_configured(),
        "default_site": settings.sharepoint_site,
    }


@api_router.get("/sharepoint/sites")
@handles_connector_errors
def sharepoint_sites(q: str = "") -> list[dict]:
    sp = SharePointConnector()
    query = q or settings.sharepoint_site
    return sp.search_sites(query)


@api_router.get("/sharepoint/sites/{site_id}/drives")
@handles_connector_errors
def sharepoint_drives(site_id: str) -> list[dict]:
    return SharePointConnector().list_drives(site_id)


@api_router.get("/sharepoint/drives/{drive_id}/items")
@handles_connector_errors
def sharepoint_items(drive_id: str, path: str = "") -> list[dict]:
    return SharePointConnector().list_folder(drive_id, path)


@api_router.post("/sharepoint/sync")
@handles_connector_errors
def sharepoint_sync(body: SyncRequest) -> dict:
    from ..knowledge.sync import sync_folder

    sp = SharePointConnector()
    site_id = body.site_id
    site_name = body.site_name
    if not site_id:
        query = (body.site_query or settings.sharepoint_site).strip()
        if not query:
            raise ValueError("Choose a SharePoint site to sync.")
        sites = sp.search_sites(query)
        if not sites:
            return {"error": f"No site matched '{body.site_query}'."}
        site_id = sites[0]["id"]
        site_name = sites[0].get("displayName", "")
    drive_id = body.drive_id
    if not drive_id:
        drives = sp.list_drives(site_id)
        if not drives:
            return {"error": "Site has no document libraries."}
        drive_id = drives[0]["id"]
    return sync_folder(site_id, drive_id, body.folder_path, site_name=site_name)


# ----------------------------------------------------------------- powerbi --
@api_router.get("/powerbi/status")
def powerbi_status() -> dict:
    return {
        "azure_configured": azure_configured(),
        "default_workspace_id": settings.powerbi_workspace_id,
    }


@api_router.get("/powerbi/workspaces")
@handles_connector_errors
def powerbi_workspaces() -> list[dict]:
    return PowerBIConnector().list_workspaces()


@api_router.get("/powerbi/workspaces/{workspace_id}/reports")
@handles_connector_errors
def powerbi_reports(workspace_id: str) -> list[dict]:
    return PowerBIConnector().list_reports(workspace_id)


@api_router.get("/powerbi/workspaces/{workspace_id}/datasets")
@handles_connector_errors
def powerbi_datasets(workspace_id: str) -> list[dict]:
    return PowerBIConnector().list_datasets(workspace_id)


@api_router.post("/powerbi/query")
@handles_connector_errors
def powerbi_query(body: PBIQueryRequest) -> dict:
    pbi = PowerBIConnector()
    ws = pbi.resolve_workspace(body.workspace_id)
    dataset_id = body.dataset_id
    if not dataset_id:
        datasets = pbi.list_datasets(ws)
        if not datasets:
            return {"error": "No datasets found in the workspace."}
        dataset_id = datasets[0]["id"]
    data = pbi.execute_query(ws, dataset_id, body.dax)
    tables = data.get("results", [{}])[0].get("tables", [])
    rows: list[dict] = []
    for table in tables:
        rows.extend(table.get("rows", []))
    return {"workspace_id": ws, "dataset_id": dataset_id, "rows": rows}
