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


class FakeValidationClient:
    """Stand-in for httpx.AsyncClient used by the validation service."""
    status_code = 200
    payload = {
        "model": "weights.pt",
        "width": 640,
        "height": 480,
        "conf": 0.3,
        "task": "detect",
        "elapsed_ms": 42,
        "detections": [
            {
                "class_id": 0,
                "label": "car",
                "confidence": 0.91,
                "bbox": [10.0, 20.0, 100.0, 200.0],
                "polygon": None,
            }
        ],
    }
    calls = []

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def post(self, url, files=None, data=None):
        type(self).calls.append((url, files, data))
        return FakeResponse(type(self).status_code, type(self).payload)


class FakeResponse:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self.text = "validation failed"
        self._payload = payload

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            import httpx
            raise httpx.HTTPStatusError("error", request=None, response=None)


class TestModelValidation:
    def _enable(self, monkeypatch):
        from labelu.internal.application.service import model_validation as service

        monkeypatch.setattr(settings, "YOLO_TRAIN_ENABLED", True)
        monkeypatch.setattr(settings, "YOLO_TRAIN_ENDPOINT", "http://validate.local")
        monkeypatch.setattr(service, "_weights", lambda model: b"fake-weights")
        monkeypatch.setattr(service.httpx, "AsyncClient", FakeValidationClient)
        FakeValidationClient.calls = []
        FakeValidationClient.status_code = 200
        return service

    @staticmethod
    def _image(client, headers, model_id, filename="photo.jpg"):
        return client.post(
            f"{settings.API_V1_STR}/models/{model_id}/predict",
            headers=headers,
            files={"image": (filename, io.BytesIO(b"fake-image"), "image/jpeg")},
            data={"conf": "0.3"},
        )

    def test_predict_returns_detections(self, client, testuser_token_headers, monkeypatch) -> None:
        self._enable(monkeypatch)
        model_id = _upload(client, testuser_token_headers, name="validator").json()["data"]["id"]

        r = self._image(client, testuser_token_headers, model_id)

        assert r.status_code == 200
        data = r.json()["data"]
        assert data["model"] == "validator"
        assert data["model_id"] == model_id
        assert data["width"] == 640 and data["height"] == 480
        assert data["detections"] == [
            {
                "class_id": 0,
                "label": "car",
                "confidence": 0.91,
                "bbox": [10.0, 20.0, 100.0, 200.0],
                "polygon": None,
            }
        ]
        url, files, form = FakeValidationClient.calls[0]
        assert url == "http://validate.local/predict"
        assert "image" in files and "weights" in files
        assert form == {"conf": 0.3}

    def test_predict_rejects_unsupported_weight_format(self, client, testuser_token_headers, monkeypatch) -> None:
        self._enable(monkeypatch)
        model_id = _upload(client, testuser_token_headers, filename="best.engine").json()["data"]["id"]

        r = self._image(client, testuser_token_headers, model_id)

        assert r.status_code == 400
        assert r.json()["err_code"] == 58012
        assert FakeValidationClient.calls == []

    def test_predict_rejects_non_image_upload(self, client, testuser_token_headers, monkeypatch) -> None:
        self._enable(monkeypatch)
        model_id = _upload(client, testuser_token_headers).json()["data"]["id"]

        r = self._image(client, testuser_token_headers, model_id, filename="notes.txt")

        assert r.status_code == 400
        assert r.json()["err_code"] == 58014

    def test_predict_reports_service_failure(self, client, testuser_token_headers, monkeypatch) -> None:
        self._enable(monkeypatch)
        model_id = _upload(client, testuser_token_headers).json()["data"]["id"]
        FakeValidationClient.status_code = 500

        r = self._image(client, testuser_token_headers, model_id)

        assert r.status_code == 502
        assert r.json()["err_code"] == 58013

    def test_predict_requires_the_service_to_be_enabled(self, client, testuser_token_headers, monkeypatch) -> None:
        model_id = _upload(client, testuser_token_headers).json()["data"]["id"]
        monkeypatch.setattr(settings, "YOLO_TRAIN_ENABLED", False)

        r = self._image(client, testuser_token_headers, model_id)

        assert r.status_code == 400
        assert r.json()["err_code"] == 58010
