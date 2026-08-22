import hashlib
import mimetypes
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests

from sync_agent.api_client import ApiClient

MAX_CONCURRENT_PARTS = 4


def compute_sha256(path: Path) -> str:
    hasher = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def guess_mime_type(path: Path) -> str:
    return mimetypes.guess_type(str(path))[0] or "application/octet-stream"


def upload_file(
    client: ApiClient,
    local_path: Path,
    name: str,
    folder_id: str | None = None,
    file_id: str | None = None,
) -> dict:
    size_bytes = local_path.stat().st_size
    mime_type = guess_mime_type(local_path)

    payload = {"name": name, "size_bytes": size_bytes, "mime_type": mime_type}
    if folder_id is not None:
        payload["folder_id"] = folder_id
    if file_id is not None:
        payload["file_id"] = file_id

    init = client.post_json("/uploads/init", json=payload)
    session_id = init["upload_session_id"]

    if not init["is_multipart"]:
        with open(local_path, "rb") as fh:
            data = fh.read()
        response = requests.put(
            init["single_upload_url"], data=data, headers={"Content-Type": mime_type}, timeout=600
        )
        response.raise_for_status()
        parts_payload: list[dict] = []
    else:
        chunk_size = init["chunk_size_bytes"]
        total_parts = init["total_parts"]
        part_urls = {p["part_number"]: p["url"] for p in init["parts"]}

        def resolve_url(part_number: int) -> str:
            url = part_urls.get(part_number)
            if url:
                return url
            fresh = client.post_json(
                f"/uploads/{session_id}/parts", json={"part_numbers": [part_number]}
            )
            return fresh[0]["url"]

        def upload_part(part_number: int) -> tuple[int, str]:
            with open(local_path, "rb") as fh:
                fh.seek((part_number - 1) * chunk_size)
                data = fh.read(chunk_size)
            url = resolve_url(part_number)
            response = requests.put(url, data=data, timeout=600)
            response.raise_for_status()
            return part_number, response.headers.get("ETag", "").strip('"')

        etags: dict[int, str] = {}
        with ThreadPoolExecutor(max_workers=MAX_CONCURRENT_PARTS) as pool:
            futures = [pool.submit(upload_part, n) for n in range(1, total_parts + 1)]
            for future in as_completed(futures):
                part_number, etag = future.result()
                etags[part_number] = etag

        parts_payload = [{"part_number": n, "etag": etags[n]} for n in range(1, total_parts + 1)]

    checksum = compute_sha256(local_path)
    return client.post_json(
        f"/uploads/{session_id}/complete",
        json={"parts": parts_payload, "checksum_sha256": checksum},
    )


def download_file(client: ApiClient, file_id: str, destination: Path) -> None:
    url = client.get_download_url(file_id)
    destination.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = destination.with_name(f".{destination.name}.part")
    with requests.get(url, stream=True, timeout=600) as response:
        response.raise_for_status()
        with open(tmp_path, "wb") as fh:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    fh.write(chunk)
    tmp_path.replace(destination)
