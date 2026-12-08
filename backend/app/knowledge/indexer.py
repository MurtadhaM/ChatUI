"""Indexing pipeline: parse -> chunk -> store, with status tracking."""
from __future__ import annotations

import hashlib
import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..config import settings
from . import store
from .chunker import chunk_text
from .parsers import parse_file
from .retriever import index as retriever_index

log = logging.getLogger("chatui.indexer")

_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="indexer")


def file_hash(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def index_file(path: Path, source_type: str = "local", extra: dict | None = None) -> dict:
    """Index one file synchronously. Returns a small result dict."""
    path = Path(path)
    extra = extra or {}
    rel_path = str(path)
    try:
        stat = path.stat()
    except OSError as exc:
        return {"name": path.name, "status": "error", "error": str(exc)}

    fid = store.upsert_file(
        rel_path,
        name=path.name,
        ext=path.suffix.lower(),
        size=stat.st_size,
        mtime=stat.st_mtime,
        status="queued",
        source_type=source_type,
        **extra,
    )
    retriever_index.invalidate()
    try:
        if stat.st_size > settings.max_file_mb * 1024 * 1024:
            raise ValueError(f"File larger than {settings.max_file_mb} MB - skipped.")
        parts = parse_file(path)
        chunks: list[dict] = []
        for part in parts:
            chunks.extend(chunk_text(part["text"], part.get("section")))
        store.replace_chunks(fid, chunks)
        store.upsert_file(rel_path, sha256=file_hash(path), status="indexed")
    except Exception as exc:  # noqa: BLE001
        log.warning("Indexing failed for %s: %s", rel_path, exc)
        store.mark_file_error(fid, str(exc))
        retriever_index.invalidate()
        return {"id": fid, "name": path.name, "status": "error", "error": str(exc)}
    retriever_index.invalidate()
    return {"id": fid, "name": path.name, "status": "indexed", "chunks": len(chunks)}


def index_async(path: Path, source_type: str = "local", extra: dict | None = None) -> None:
    _pool.submit(index_file, path, source_type, extra)


def remove_file(path: str) -> None:
    store.delete_file(path)
    retriever_index.invalidate()
