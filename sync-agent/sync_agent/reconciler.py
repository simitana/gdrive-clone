import logging
from datetime import datetime
from pathlib import Path

from sync_agent.engine import Engine, is_ignored
from sync_agent.uploader import compute_sha256, download_file

logger = logging.getLogger("sync_agent.reconciler")


def _epoch(iso: str) -> float:
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp()


def reconcile(engine: Engine) -> None:
    engine.bootstrap_roots()
    for mapping in engine.mappings:
        root_item = engine.state.get_by_local_path(mapping.local)
        _reconcile_dir(engine, mapping.local, root_item["remote_id"])


def _reconcile_dir(engine: Engine, local_dir: Path, remote_folder_id: str) -> None:
    contents = engine.client.list_contents(engine.remote_parent_id(remote_folder_id))
    remote_folders = {f["name"]: f for f in contents["folders"]}
    remote_files = {f["name"]: f for f in contents["files"] if f["status"] == "completed"}
    local_entries = {p.name: p for p in local_dir.iterdir()} if local_dir.exists() else {}

    for name in sorted(set(remote_folders) | set(remote_files) | set(local_entries)):
        local_path = local_dir / name

        if name in remote_folders:
            folder = remote_folders[name]
            local_path.mkdir(parents=True, exist_ok=True)
            engine.state.upsert_item(local_path, folder["id"], "folder", None, None)
            _reconcile_dir(engine, local_path, folder["id"])
            continue

        if name in remote_files:
            _reconcile_file(engine, local_path, remote_files[name])
            continue

        if is_ignored(local_path):
            continue
        if local_path.is_dir():
            engine.ensure_remote_folder(local_path)
            item = engine.state.get_by_local_path(local_path)
            _reconcile_dir(engine, local_path, item["remote_id"])
        elif local_path.is_file():
            engine.push_file_content(local_path)


def _reconcile_file(engine: Engine, local_path: Path, file_meta: dict) -> None:
    remote_id = file_meta["id"]
    remote_checksum = file_meta.get("checksum_sha256")
    state_item = engine.state.get_by_local_path(local_path)

    if not local_path.exists():
        download_file(engine.client, remote_id, local_path)
        checksum = compute_sha256(local_path)
        engine.state.upsert_item(local_path, remote_id, "file", checksum, file_meta["version"])
        return

    local_checksum = compute_sha256(local_path)

    if remote_checksum and remote_checksum == local_checksum:
        engine.state.upsert_item(local_path, remote_id, "file", local_checksum, file_meta["version"])
        return

    if state_item is None:
        newer_local = local_path.stat().st_mtime > _epoch(file_meta["updated_at"])
    else:
        local_changed = local_checksum != state_item["checksum"]
        remote_changed = remote_checksum != state_item["checksum"]
        if local_changed and not remote_changed:
            engine.push_file_content(local_path)
            return
        if remote_changed and not local_changed:
            newer_local = False
        else:
            logger.warning("conflito em %s: alterado dos dois lados, mantendo o mais recente", local_path)
            newer_local = local_path.stat().st_mtime > _epoch(file_meta["updated_at"])

    if newer_local:
        engine.push_file_content(local_path)
    else:
        download_file(engine.client, remote_id, local_path)
        new_checksum = compute_sha256(local_path)
        engine.state.upsert_item(local_path, remote_id, "file", new_checksum, file_meta["version"])
