"""Sync SharePoint folders into the knowledge base."""
from __future__ import annotations

import logging
import re
from pathlib import Path

from ..config import settings
from ..connectors.sharepoint import SharePointConnector
from . import store
from .indexer import index_file

log = logging.getLogger("chatui.sharepointsync")

MAX_FILES_PER_SYNC = 300


def _slug(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "_", name).strip("_") or "site"


def sync_folder(site_id: str, drive_id: str, folder_path: str, site_name: str = "") -> dict:
    sp = SharePointConnector()
    items = sp.list_folder(drive_id, folder_path)
    site_slug = _slug(site_name or site_id)
    path_parts = [p for p in (folder_path or "").strip("/").split("/") if p]
    target_dir = settings.sharepoint_cache_dir / site_slug / Path(*path_parts) if path_parts \
        else settings.sharepoint_cache_dir / site_slug
    target_dir.mkdir(parents=True, exist_ok=True)

    downloaded, skipped, errors = 0, 0, []
    current_names = {item["name"] for item in items if "file" in item}

    for item in items[:MAX_FILES_PER_SYNC]:
        if "file" not in item:
            continue  # folders only listed, not synced recursively here
        name = item["name"]
        size = int(item.get("size") or 0)
        if size > settings.max_file_mb * 1024 * 1024:
            skipped += 1
            errors.append(f"{name}: larger than {settings.max_file_mb} MB")
            continue
        dest = target_dir / name
        try:
            content = sp.download_file(drive_id, item["id"])
            dest.write_bytes(content)
        except Exception as exc:  # noqa: BLE001
            skipped += 1
            errors.append(f"{name}: {exc}")
            continue
        result = index_file(
            dest,
            source_type="sharepoint",
            extra={
                "remote_site": site_id,
                "remote_drive": drive_id,
                "remote_item": item["id"],
            },
        )
        if result["status"] == "error":
            errors.append(f"{name}: {result.get('error')}")
        else:
            downloaded += 1

    # Remove previously-synced files that disappeared from the folder
    for row in store.list_files():
        if row["source_type"] == "sharepoint" and row["remote_drive"] == drive_id:
            row_dir = Path(row["path"]).parent
            if row_dir == target_dir and row["name"] not in current_names:
                store.delete_file(row["path"])
                try:
                    Path(row["path"]).unlink(missing_ok=True)
                except OSError:
                    pass

    return {
        "site": site_name or site_id,
        "folder": folder_path or "/",
        "downloaded": downloaded,
        "skipped": skipped,
        "errors": errors,
    }
