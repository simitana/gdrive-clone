import requests


class ApiError(Exception):
    def __init__(self, status_code: int, message: str):
        super().__init__(f"{status_code}: {message}")
        self.status_code = status_code


class ApiClient:
    def __init__(self, base_url: str, email: str, password: str):
        self.base_url = base_url
        self.email = email
        self.password = password
        self.session = requests.Session()
        self.access_token: str | None = None
        self.refresh_token: str | None = None

    def login(self) -> None:
        response = self.session.post(
            f"{self.base_url}/auth/login",
            json={"email": self.email, "password": self.password},
            timeout=30,
        )
        response.raise_for_status()
        data = response.json()
        self.access_token = data["access_token"]
        self.refresh_token = data["refresh_token"]

    def _refresh(self) -> None:
        if self.refresh_token is None:
            self.login()
            return
        response = self.session.post(
            f"{self.base_url}/auth/refresh",
            json={"refresh_token": self.refresh_token},
            timeout=30,
        )
        if response.status_code != 200:
            self.login()
            return
        data = response.json()
        self.access_token = data["access_token"]
        self.refresh_token = data["refresh_token"]

    def request(self, method: str, path: str, retry: bool = True, **kwargs) -> requests.Response:
        headers = kwargs.pop("headers", {})
        headers["Authorization"] = f"Bearer {self.access_token}"
        response = self.session.request(
            method, f"{self.base_url}{path}", headers=headers, timeout=60, **kwargs
        )
        if response.status_code == 401 and retry:
            self._refresh()
            return self.request(method, path, retry=False, **kwargs)
        if not response.ok:
            detail = response.text
            try:
                detail = response.json().get("detail", detail)
            except ValueError:
                pass
            raise ApiError(response.status_code, detail)
        return response

    def get_json(self, path: str, **kwargs):
        return self.request("GET", path, **kwargs).json()

    def post_json(self, path: str, json=None, **kwargs):
        return self.request("POST", path, json=json, **kwargs).json()

    def patch_json(self, path: str, json=None, **kwargs):
        return self.request("PATCH", path, json=json, **kwargs).json()

    def delete(self, path: str, **kwargs) -> None:
        self.request("DELETE", path, **kwargs)

    def create_folder(self, name: str, parent_id: str | None) -> dict:
        return self.post_json("/folders", json={"name": name, "parent_id": parent_id})

    def create_folder_idempotent(self, name: str, parent_id: str | None) -> dict:
        try:
            return self.create_folder(name, parent_id)
        except ApiError as error:
            if error.status_code != 409:
                raise
            contents = self.list_contents(parent_id)
            for folder in contents["folders"]:
                if folder["name"] == name:
                    return folder
            raise

    def list_contents(self, folder_id: str | None) -> dict:
        path = f"/folders/{folder_id}/contents" if folder_id else "/folders/root/contents"
        return self.get_json(path)

    def rename_folder(self, folder_id: str, name: str) -> dict:
        return self.patch_json(f"/folders/{folder_id}", json={"name": name})

    def move_folder(self, folder_id: str, parent_id: str | None) -> dict:
        return self.patch_json(f"/folders/{folder_id}/move", json={"parent_id": parent_id})

    def delete_folder_permanently(self, folder_id: str) -> None:
        self.delete(f"/folders/{folder_id}/permanent")

    def rename_file(self, file_id: str, name: str) -> dict:
        return self.patch_json(f"/files/{file_id}", json={"name": name})

    def move_file(self, file_id: str, folder_id: str | None) -> dict:
        return self.patch_json(f"/files/{file_id}/move", json={"folder_id": folder_id})

    def delete_file_permanently(self, file_id: str) -> None:
        self.delete(f"/files/{file_id}/permanent")

    def get_download_url(self, file_id: str) -> str:
        return self.get_json(f"/files/{file_id}/download")["url"]

    def get_file(self, file_id: str) -> dict:
        return self.get_json(f"/files/{file_id}")

    def resolve_folder(self, path: str) -> dict | None:
        if not path:
            return None
        return self.post_json("/sync/resolve-folder", json={"path": path})

    def get_changes(self, cursor: int, limit: int = 500) -> dict:
        return self.get_json(f"/sync/changes?cursor={cursor}&limit={limit}")
