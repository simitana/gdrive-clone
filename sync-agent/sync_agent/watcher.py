import logging
import threading
from pathlib import Path

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from sync_agent.engine import Engine, is_ignored

logger = logging.getLogger("sync_agent.watcher")

DEBOUNCE_SECONDS = 0.8


class DebouncedHandler(FileSystemEventHandler):
    def __init__(self, engine: Engine):
        self.engine = engine
        self._timers: dict[Path, threading.Timer] = {}
        self._lock = threading.Lock()

    def _schedule(self, path: Path, action) -> None:
        if is_ignored(path):
            return
        with self._lock:
            existing = self._timers.get(path)
            if existing:
                existing.cancel()
            timer = threading.Timer(DEBOUNCE_SECONDS, self._run, args=(path, action))
            timer.daemon = True
            self._timers[path] = timer
            timer.start()

    def _run(self, path: Path, action) -> None:
        with self._lock:
            self._timers.pop(path, None)
        try:
            action(path)
        except Exception:
            logger.exception("erro ao processar evento local para %s", path)

    def on_created(self, event) -> None:
        self._schedule(Path(event.src_path), self.engine.push_created)

    def on_modified(self, event) -> None:
        if event.is_directory:
            return
        self._schedule(Path(event.src_path), self.engine.push_file_content)

    def on_deleted(self, event) -> None:
        path = Path(event.src_path)
        with self._lock:
            timer = self._timers.pop(path, None)
        if timer:
            timer.cancel()
        try:
            self.engine.push_deleted(path)
        except Exception:
            logger.exception("erro ao processar exclusão local de %s", path)

    def on_moved(self, event) -> None:
        src = Path(event.src_path)
        dest = Path(event.dest_path)
        with self._lock:
            timer = self._timers.pop(src, None)
        if timer:
            timer.cancel()
        try:
            self.engine.push_moved(src, dest)
        except Exception:
            logger.exception("erro ao processar mover local de %s para %s", src, dest)


class LocalWatcher:
    def __init__(self, engine: Engine):
        self.engine = engine
        self.observer = Observer()
        handler = DebouncedHandler(engine)
        for mapping in engine.mappings:
            self.observer.schedule(handler, str(mapping.local), recursive=True)

    def start(self) -> None:
        self.observer.start()

    def stop(self) -> None:
        self.observer.stop()
        self.observer.join()
