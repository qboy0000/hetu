import io

from fastapi.testclient import TestClient

from labelu.internal.common.config import settings


def _upload(client, headers, filename="best.pt", name=None, description=None):
    files = {"file": (filename, io.BytesIO(b"fake-yolo-weights"), "application/octet-stream")}
    data = {}
    if name is not None:
        data["name"] = name
    if description is not None:
        data["description"] = description
    return client.post(
        f"{settings.API_V1_STR}/models",
        headers=headers,
        files=files,
        data=data,
    )


def _other_user_headers(client: TestClient) -> dict:
    """Sign up (idempotent) and log in a second user who owns nothing."""
    data = {"username": "yolo-model-other@example.com", "password": "otherPass123"}
    client.post(f"{settings.API_V1_STR}/users/signup", json=data)
    login = client.post(f"{settings.API_V1_STR}/users/login", json=data)
    return {"Authorization": login.json()["data"]["token"]}


class TestYoloModelRouter:
    def test_upload_successful(self, client: TestClient, testuser_token_headers: dict) -> None:
        r = _upload(client, testuser_token_headers, name="my-yolov8", description="desc")
        assert r.status_code == 201
        data = r.json()["data"]
        assert data["name"] == "my-yolov8"
        assert data["filename"] == "best.pt"
        assert data["format"] == ".pt"
        assert data["size"] == len(b"fake-yolo-weights")
        assert data["url"].endswith(f"/models/{data['id']}/download")

    def test_upload_invalid_format(self, client: TestClient, testuser_token_headers: dict) -> None:
        r = _upload(client, testuser_token_headers, filename="best.txt")
        assert r.status_code == 400
        assert r.json()["err_code"] == 57001

    def test_list_and_get(self, client: TestClient, testuser_token_headers: dict) -> None:
        created = _upload(client, testuser_token_headers).json()["data"]
        model_id = created["id"]

        r = client.get(f"{settings.API_V1_STR}/models", headers=testuser_token_headers)
        assert r.status_code == 200
        body = r.json()
        assert body["meta_data"]["total"] >= 1
        assert any(item["id"] == model_id for item in body["data"])

        get_r = client.get(f"{settings.API_V1_STR}/models/{model_id}", headers=testuser_token_headers)
        assert get_r.status_code == 200
        assert get_r.json()["data"]["id"] == model_id

    def test_get_not_found(self, client: TestClient, testuser_token_headers: dict) -> None:
        r = client.get(f"{settings.API_V1_STR}/models/0", headers=testuser_token_headers)
        assert r.status_code == 404
        assert r.json()["err_code"] == 57000

    def test_download(self, client: TestClient, testuser_token_headers: dict) -> None:
        created = _upload(client, testuser_token_headers).json()["data"]
        r = client.get(created["url"], headers=testuser_token_headers)
        assert r.status_code == 200
        assert r.content == b"fake-yolo-weights"

    def test_delete_and_not_found_after(self, client: TestClient, testuser_token_headers: dict) -> None:
        created = _upload(client, testuser_token_headers).json()["data"]
        model_id = created["id"]

        r = client.delete(f"{settings.API_V1_STR}/models/{model_id}", headers=testuser_token_headers)
        assert r.status_code == 200
        assert r.json()["data"]["ok"] is True

        get_r = client.get(f"{settings.API_V1_STR}/models/{model_id}", headers=testuser_token_headers)
        assert get_r.status_code == 404

    def test_update_description_and_name(self, client: TestClient, testuser_token_headers: dict) -> None:
        created = _upload(client, testuser_token_headers, description="old").json()["data"]
        model_id = created["id"]
        url = f"{settings.API_V1_STR}/models/{model_id}"
        markdown = "## 标题\n\n- 支持 **Markdown**\n\n```python\nprint(1)\n```"

        r = client.patch(
            url,
            headers=testuser_token_headers,
            json={"name": "renamed", "description": markdown},
        )
        assert r.status_code == 200
        assert r.json()["data"]["name"] == "renamed"
        assert r.json()["data"]["description"] == markdown

        # omitted fields stay untouched; explicit null clears the description
        r = client.patch(url, headers=testuser_token_headers, json={"description": None})
        assert r.status_code == 200
        assert r.json()["data"]["description"] is None
        assert r.json()["data"]["name"] == "renamed"

        # blank name is ignored instead of violating NOT NULL
        r = client.patch(url, headers=testuser_token_headers, json={"name": "   "})
        assert r.status_code == 200
        assert r.json()["data"]["name"] == "renamed"

    def test_update_by_non_owner_forbidden(self, client: TestClient, testuser_token_headers: dict) -> None:
        created = _upload(client, testuser_token_headers).json()["data"]
        model_id = created["id"]
        url = f"{settings.API_V1_STR}/models/{model_id}"

        r = client.patch(url, headers=_other_user_headers(client), json={"description": "hijack"})
        assert r.status_code == 403

        get_r = client.get(url, headers=testuser_token_headers)
        assert get_r.json()["data"]["description"] is None

    def test_requires_auth(self, client: TestClient) -> None:
        r = client.get(f"{settings.API_V1_STR}/models")
        assert r.status_code in (401, 403)
