import logging
import threading
import time

from sync_agent.engine import Engine

logger = logging.getLogger("sync_agent.poller")


class RemotePoller:
    def __init__(self, engine: Engine, interval_seconds: float):
        self.engine = engine
        self.interval_seconds = interval_seconds
        self._stop_event = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def fast_forward(self) -> None:
        cursor = self.engine.state.get_cursor()
        while True:
            data = self.engine.client.get_changes(cursor, limit=2000)
            cursor = data["next_cursor"]
            if len(data["events"]) < 2000:
                break
        self.engine.state.set_cursor(cursor)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        self._thread.join(timeout=self.interval_seconds + 5)

    def _run(self) -> None:
        while not self._stop_event.is_set():
            try:
                self._poll_once()
            except Exception:
                logger.exception("falha ao consultar mudanças remotas")
            self._stop_event.wait(self.interval_seconds)

    def _poll_once(self) -> None:
        cursor = self.engine.state.get_cursor()
        while True:
            data = self.engine.client.get_changes(cursor)
            events = data["events"]
            for event in events:
                self.engine.apply_remote_event(event)
            cursor = data["next_cursor"]
            self.engine.state.set_cursor(cursor)
            if len(events) < 500:
                break
