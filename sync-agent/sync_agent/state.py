import sqlite3
import threading
from pathlib import Path


class StateStore:
    def __init__(self, db_path: Path):
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS items (
                local_path TEXT PRIMARY KEY,
                remote_id TEXT NOT NULL,
                kind TEXT NOT NULL,
                checksum TEXT,
                version INTEGER
            )
            """
        )
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_items_remote_id ON items(remote_id)")
        self.conn.execute("CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT)")
        self.conn.commit()

    def get_cursor(self) -> int:
        with self._lock:
            row = self.conn.execute("SELECT value FROM kv WHERE key = 'cursor'").fetchone()
            return int(row[0]) if row else 0

    def set_cursor(self, value: int) -> None:
        with self._lock:
            self.conn.execute(
                "INSERT INTO kv(key, value) VALUES ('cursor', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (str(value),),
            )
            self.conn.commit()

    def upsert_item(
        self, local_path: Path, remote_id: str, kind: str, checksum: str | None, version: int | None
    ) -> None:
        with self._lock:
            self.conn.execute(
                "INSERT INTO items(local_path, remote_id, kind, checksum, version) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(local_path) DO UPDATE SET "
                "remote_id = excluded.remote_id, kind = excluded.kind, "
                "checksum = excluded.checksum, version = excluded.version",
                (str(local_path), remote_id, kind, checksum, version),
            )
            self.conn.commit()

    def get_by_local_path(self, local_path: Path) -> dict | None:
        with self._lock:
            row = self.conn.execute(
                "SELECT remote_id, kind, checksum, version FROM items WHERE local_path = ?",
                (str(local_path),),
            ).fetchone()
        if row is None:
            return None
        return {"remote_id": row[0], "kind": row[1], "checksum": row[2], "version": row[3]}

    def get_by_remote_id(self, remote_id: str) -> dict | None:
        with self._lock:
            row = self.conn.execute(
                "SELECT local_path, kind, checksum, version FROM items WHERE remote_id = ?",
                (remote_id,),
            ).fetchone()
        if row is None:
            return None
        return {"local_path": row[0], "kind": row[1], "checksum": row[2], "version": row[3]}

    def remove_by_local_path(self, local_path: Path) -> None:
        with self._lock:
            self.conn.execute("DELETE FROM items WHERE local_path = ?", (str(local_path),))
            self.conn.commit()

    def remove_by_remote_id(self, remote_id: str) -> None:
        with self._lock:
            self.conn.execute("DELETE FROM items WHERE remote_id = ?", (remote_id,))
            self.conn.commit()

    def remove_prefix(self, local_prefix: Path) -> None:
        with self._lock:
            self.conn.execute(
                "DELETE FROM items WHERE local_path = ? OR local_path LIKE ?",
                (str(local_prefix), f"{local_prefix}/%"),
            )
            self.conn.commit()

    def rename_local_path(self, old_path: Path, new_path: Path) -> None:
        with self._lock:
            self.conn.execute(
                "UPDATE items SET local_path = ? WHERE local_path = ?",
                (str(new_path), str(old_path)),
            )
            self.conn.commit()

    def rename_descendants(self, old_root: Path, new_root: Path) -> None:
        old_prefix = f"{old_root}/"
        with self._lock:
            rows = self.conn.execute(
                "SELECT local_path FROM items WHERE local_path LIKE ?",
                (f"{old_prefix}%",),
            ).fetchall()
            for (path,) in rows:
                suffix = path[len(old_prefix) :]
                self.conn.execute(
                    "UPDATE items SET local_path = ? WHERE local_path = ?",
                    (str(new_root / suffix), path),
                )
            self.conn.commit()
