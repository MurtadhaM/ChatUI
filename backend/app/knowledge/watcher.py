"""Keeps the knowledge index in sync with the watched folder (auto-update).

Uses `watchdog` inotify events when available (to trigger a prompt scan), and
a polling loop as the reliable cross-platform fallback that does the actual
scan / re-index work.
"""
from __future__ import annotations

import logging
import threading
import time
from pathlib import Path

from ..config import settings
from . import store
from .indexer import file_hash, index_async, remove_file

log = logging.getLogger("chatui.watcher")

_SKIP_NAMES = {"desktop.ini", "thumbs.db", ".ds_store"}


class KnowledgeWatcher:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._folder: Path = settings.knowledge_dir
        self._last_event = 0.0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._observer = None
        self._stat_cache: dict[str, tuple[float, int]] = {}

    # ------------------------------------------------------------- lifecycle
    def start(self) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        self._start_observer()
        self._thread = threading.Thread(target=self._poll_loop, name="knowledge-watcher", daemon=True)
        self._thread.start()
        log.info("Knowledge watcher started on %s", self._folder)

    def stop(self) -> None:
        self._stop.set()
        self._stop_observer()

    # ---------------------------------------------------------------- folder
    @property
    def folder(self) -> Path:
        return self._folder

    def set_folder(self, path: str | Path) -> dict:
        p = Path(str(path)).expanduser()
        if not p.exists() or not p.is_dir():
            raise ValueError(f"Not an existing folder: {p}")
        p = p.resolve()
        with self._lock:
            self._folder = p
            settings.knowledge_dir = p
            self._stat_cache.clear()
            self._last_event = time.time()
        self._stop_observer()
        self._start_observer()
        log.info("Knowledge folder changed to %s", p)
        return {"folder": str(p)}

    def notify_change(self) -> None:
        self._last_event = time.time()

    # -------------------------------------------------------------- watchdog
    def _start_observer(self) -> None:
        try:
            from watchdog.events import FileSystemEventHandler
            from watchdog.observers import Observer
        except ImportError:
            self._observer = None
            return
        watcher = self

        class Handler(FileSystemEventHandler):
            def on_any_event(self, event):  # noqa: ANN001
                if event.is_directory:
                    return
                watcher.notify_change()

        try:
            obs = Observer(timeout=1.0)
            obs.schedule(Handler(), str(self._folder), recursive=True)
            obs.daemon = True
            obs.start()
            self._observer = obs
        except Exception as exc:  # noqa: BLE001
            log.warning("watchdog observer unavailable (%s); polling only", exc)
            self._observer = None

    def _stop_observer(self) -> None:
        if self._observer:
            try:
                self._observer.stop()
                self._observer.join(timeout=3)
            except Exception:  # noqa: BLE001
                pass
            self._observer = None

    # ----------------------------------------------------------------- poll
    def _poll_loop(self) -> None:
        time.sleep(1.0)
        try:
            self.scan_now()
        except Exception:  # noqa: BLE001
            log.exception("initial scan failed")
        while not self._stop.is_set():
            time.sleep(settings.poll_interval_seconds)
            if time.time() - self._last_event < settings.watcher_debounce_seconds:
                continue
            try:
                if self._stats_changed():
                    self._last_event = time.time()
                    self.scan_now()
            except Exception:  # noqa: BLE001
                log.exception("watcher poll failed")

    def _stats_changed(self) -> bool:
        try:
            entries = [p for p in self._folder.rglob("*") if p.is_file()]
        except OSError:
            return False
        if len(entries) != len(self._stat_cache):
            return True
        for p in entries:
            rel = str(p)
            try:
                st = p.stat()
            except OSError:
                continue
            cached = self._stat_cache.get(rel)
            if cached != (st.st_mtime, st.st_size):
                return True
        return False

    # ------------------------------------------------------------------ scan
    def scan_now(self) -> dict:
        """Full scan: index new/changed files, drop deleted ones."""
        folder = self._folder
        folder.mkdir(parents=True, exist_ok=True)
        seen: set[str] = set()
        queued, removed = 0, 0

        for path in sorted(folder.rglob("*")):
            if not path.is_file():
                continue
            if path.name.startswith(("~$", ".")) or path.name.lower() in _SKIP_NAMES:
                continue
            rel = str(path)
            seen.add(rel)
            try:
                st = path.stat()
            except OSError:
                continue
            self._stat_cache[rel] = (st.st_mtime, st.st_size)
            row = store.get_file_by_path(rel)
            if row and row["sha256"]:
                try:
                    if row["sha256"] == file_hash(path):
                        continue
                except OSError:
                    continue
            index_async(path, source_type="local")
            queued += 1

        for row in store.list_files():
            if row["source_type"] == "local" and row["path"] not in seen:
                remove_file(row["path"])
                self._stat_cache.pop(row["path"], None)
                removed += 1

        if queued or removed:
            log.info("Scan complete: %d queued for indexing, %d removed", queued, removed)
        return {"queued": queued, "removed": removed}


instance: KnowledgeWatcher | None = None


def get_watcher() -> KnowledgeWatcher:
    global instance
    if instance is None:
        instance = KnowledgeWatcher()
    return instance
