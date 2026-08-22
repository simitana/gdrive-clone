import logging
import os
import shutil
from pathlib import Path

from sync_agent.api_client import ApiClient
from sync_agent.config import FolderMapping
from sync_agent.state import StateStore
from sync_agent.uploader import compute_sha256, download_file, upload_file

logger = logging.getLogger("sync_agent.engine")

ROOT_SENTINEL = "ROOT"

IGNORED_SUFFIXES = (".part", ".swp", ".tmp", "~")


def is_ignored(path: Path) -> bool:
    name = path.name
    if name.startswith("."):
        return True
    return name.endswith(IGNORED_SUFFIXES)


class Engine:
    def __init__(self, client: ApiClient, state: StateStore, mappings: list[FolderMapping]):
        self.client = client
        self.state = state
        self.mappings = mappings

    def bootstrap_roots(self) -> None:
        for mapping in self.mappings:
            mapping.local.mkdir(parents=True, exist_ok=True)
            if mapping.remote:
                folder = self.client.resolve_folder(mapping.remote)
                remote_id = folder["id"]
            else:
                remote_id = ROOT_SENTINEL
            self.state.upsert_item(mapping.local, remote_id, "folder", None, None)

    def find_mapping(self, local_path: Path) -> FolderMapping | None:
        for mapping in self.mappings:
            if local_path == mapping.local or mapping.local in local_path.parents:
                return mapping
        return None

    def remote_parent_id(self, folder_id: str | None) -> str | None:
        return None if folder_id == ROOT_SENTINEL else folder_id

    def local_path_for_remote_parent(self, folder_id: str | None) -> Path | None:
        key = folder_id or ROOT_SENTINEL
        item = self.state.get_by_remote_id(key)
        return Path(item["local_path"]) if item else None

    def ensure_remote_folder(self, local_dir: Path) -> str:
        item = self.state.get_by_local_path(local_dir)
        if item:
            return item["remote_id"]

        mapping = self.find_mapping(local_dir)
        if mapping is None:
            raise ValueError(f"{local_dir} não pertence a nenhuma pasta configurada")

        if local_dir == mapping.local:
            self.bootstrap_roots()
            return self.state.get_by_local_path(local_dir)["remote_id"]

        parent_remote_id = self.ensure_remote_folder(local_dir.parent)
        folder = self.client.create_folder_idempotent(
            local_dir.name, self.remote_parent_id(parent_remote_id)
        )
        self.state.upsert_item(local_dir, folder["id"], "folder", None, None)
        return folder["id"]

    def push_created(self, local_path: Path) -> None:
        if is_ignored(local_path) or not local_path.exists():
            return
        if local_path.is_dir():
            self.ensure_remote_folder(local_path)
            return
        self.push_file_content(local_path)

    def push_file_content(self, local_path: Path) -> None:
        if is_ignored(local_path) or not local_path.is_file():
            return
        checksum = compute_sha256(local_path)
        existing = self.state.get_by_local_path(local_path)
        if existing and existing["checksum"] == checksum:
            return

        parent_remote_id = self.ensure_remote_folder(local_path.parent)
        if existing and existing["kind"] == "file":
            result = upload_file(self.client, local_path, local_path.name, file_id=existing["remote_id"])
        else:
            result = upload_file(
                self.client,
                local_path,
                local_path.name,
                folder_id=self.remote_parent_id(parent_remote_id),
            )
        self.state.upsert_item(local_path, result["id"], "file", checksum, result["version"])

    def push_deleted(self, local_path: Path) -> None:
        item = self.state.get_by_local_path(local_path)
        if item is None:
            return
        try:
            if item["kind"] == "folder":
                self.client.delete_folder_permanently(item["remote_id"])
            else:
                self.client.delete_file_permanently(item["remote_id"])
        except Exception:
            logger.exception("falha ao excluir %s remotamente", local_path)
        self.state.remove_prefix(local_path)

    def push_moved(self, src: Path, dest: Path) -> None:
        if is_ignored(dest):
            self.push_deleted(src)
            return

        item = self.state.get_by_local_path(src)
        if item is None:
            self.push_created(dest)
            return

        new_parent_remote_id = self.ensure_remote_folder(dest.parent)
        name_changed = src.name != dest.name
        parent_changed = src.parent != dest.parent

        try:
            if item["kind"] == "folder":
                if parent_changed:
                    self.client.move_folder(item["remote_id"], self.remote_parent_id(new_parent_remote_id))
                if name_changed:
                    self.client.rename_folder(item["remote_id"], dest.name)
            else:
                if parent_changed:
                    self.client.move_file(item["remote_id"], self.remote_parent_id(new_parent_remote_id))
                if name_changed:
                    self.client.rename_file(item["remote_id"], dest.name)
        except Exception:
            logger.exception("falha ao mover/renomear %s -> %s remotamente", src, dest)

        self.state.rename_local_path(src, dest)
        if item["kind"] == "folder":
            self.state.rename_descendants(src, dest)

    def apply_remote_event(self, event: dict) -> None:
        resource_id = event["resource_id"]
        kind = event["resource_kind"]
        event_type = event["event_type"]
        name = event["name"]

        if event_type == "deleted":
            item = self.state.get_by_remote_id(resource_id)
            if item is None:
                return
            local_path = Path(item["local_path"])
            self._remove_local(local_path, kind)
            self.state.remove_prefix(local_path)
            return

        parent_local = self.local_path_for_remote_parent(event.get("folder_id"))
        existing = self.state.get_by_remote_id(resource_id)

        if event_type in ("created", "updated"):
            if existing:
                target_path = Path(existing["local_path"])
            elif parent_local is not None:
                target_path = parent_local / name
            else:
                return

            if kind == "folder":
                target_path.mkdir(parents=True, exist_ok=True)
                self.state.upsert_item(target_path, resource_id, "folder", None, None)
                return

            file_meta = self.client.get_file(resource_id)

            if existing and existing["version"] is not None and file_meta["version"] <= existing["version"]:
                # já aplicamos essa versão (provavelmente o eco da nossa própria escrita local)
                return

            local_checksum = compute_sha256(target_path) if target_path.exists() else None
            if local_checksum and local_checksum == file_meta.get("checksum_sha256"):
                self.state.upsert_item(
                    target_path, resource_id, "file", local_checksum, file_meta["version"]
                )
                return

            download_file(self.client, resource_id, target_path)
            new_checksum = compute_sha256(target_path)
            self.state.upsert_item(target_path, resource_id, "file", new_checksum, file_meta["version"])
            return

        if event_type in ("renamed", "moved"):
            if existing is None:
                if parent_local is not None:
                    self.apply_remote_event({**event, "event_type": "created"})
                return
            old_path = Path(existing["local_path"])
            new_parent = parent_local if parent_local is not None else old_path.parent
            new_path = new_parent / name
            if old_path == new_path:
                return
            if old_path.exists():
                new_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(old_path), str(new_path))
            self.state.rename_local_path(old_path, new_path)
            if existing["kind"] == "folder":
                self.state.rename_descendants(old_path, new_path)
            return

    def _remove_local(self, local_path: Path, kind: str) -> None:
        if not local_path.exists():
            return
        try:
            if kind == "folder" or local_path.is_dir():
                shutil.rmtree(local_path, ignore_errors=True)
            else:
                os.remove(local_path)
        except OSError:
            logger.exception("falha ao remover %s localmente", local_path)
