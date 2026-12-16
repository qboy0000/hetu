import json
import tempfile
import time
import uuid
import zipfile
from pathlib import Path
from typing import Optional

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from labelu.internal.application.service import train_job as train_job_service
from labelu.internal.adapter.persistence import crud_sample
from labelu.internal.adapter.persistence import crud_task
from labelu.internal.adapter.persistence import crud_train_job
from labelu.internal.adapter.persistence import crud_user
from labelu.internal.adapter.persistence import crud_yolo_model
from labelu.internal.common import yolo_dataset
from labelu.internal.common.config import settings
from labelu.internal.common.db import begin_transaction
from labelu.tests.conftest import TestingSessionLocal
from labelu.internal.common.storage import get_storage_backend
from labelu.internal.domain.models.attachment import TaskAttachment
from labelu.internal.domain.models.sample import TaskSample
from labelu.internal.domain.models.task import Task
from labelu.internal.domain.models.train_job import ACTIVE_STATUSES, TrainJob

IMAGE_PATH = Path("labelu/tests/data/test.png")
# test.png is 549x698; the box below sits at exactly 1/5 of the image on every axis.
RECT_RESULT = {
    "width": 549,
    "height": 698,
    "valid": True,
    "rotate": 0,
    "rectTool": {
        "toolName": "rectTool",
        "result": [{"x": 54.9, "y": 69.8, "width": 109.8, "height": 139.6, "label": "car", "valid": True}],
    },
}
TASK_CONFIG = json.dumps(
    {
        "tools": [
            {"tool": "rectTool", "config": {"attributes": [{"key": "car", "value": "car"}]}},
            {"tool": "polygonTool", "config": {"attributes": [{"key": "car", "value": "car"}]}},
        ]
    }
)
EXPECTED_BOX_LINE = "0 0.200000 0.200000 0.200000 0.200000"


class FakeTrainService:
    """Stands in for model_server/yolo_train behind an httpx.MockTransport."""

    def __init__(self, running_rounds: int = 1, submit_status: int = 202) -> None:
        self.running_rounds = running_rounds
        self.submit_status = submit_status
        self.submits: list[bytes] = []
        self.deletes: list[str] = []
        self.status_calls = 0

    def install(self, monkeypatch) -> "FakeTrainService":
        transport = httpx.MockTransport(self.handle)
        monkeypatch.setattr(
            train_job_service,
            "_client",
            lambda timeout=None: httpx.Client(transport=transport, base_url="http://train.local"),
        )
        monkeypatch.setattr(settings, "YOLO_TRAIN_ENABLED", True)
        monkeypatch.setattr(settings, "YOLO_TRAIN_ENDPOINT", "http://train.local")
        monkeypatch.setattr(settings, "YOLO_TRAIN_POLL_SECONDS", 0)
        # The worker thread opens its own sessions; point them at the test database.
        monkeypatch.setattr(train_job_service, "SessionLocal", TestingSessionLocal)
        return self

    def handle(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.method == "POST" and path == "/train":
            self.submits.append(request.read())
            if self.submit_status != 202:
                return httpx.Response(self.submit_status, text="boom")
            return httpx.Response(202, json={"job_id": "ext-1", "status": "QUEUED"})
        if request.method == "GET" and path == "/train/ext-1":
            self.status_calls += 1
            if self.status_calls <= self.running_rounds:
                return httpx.Response(
                    200,
                    json={
                        "job_id": "ext-1",
                        "status": "RUNNING",
                        "epoch": 1,
                        "epochs": 2,
                        "progress": 50,
                        "metrics": {"map50": 0.75, "map50_95": 0.3},
                        "history": [{"epoch": 1, "map50": 0.6}],
                        "log_tail": "epoch 1",
                    },
                )
            # ultralytics reports NaN for metrics it could not compute; such a
            # value must never reach the browser, where JSON.parse rejects it.
            # Sent as raw text because httpx refuses to encode NaN itself.
            return httpx.Response(
                200,
                content=(
                    b'{"job_id": "ext-1", "status": "COMPLETED", "epoch": 2, "epochs": 2, "progress": 100,'
                    b' "metrics": {"map50": NaN, "map50_95": 0.5, "precision": 0.9},'
                    b' "history": [{"epoch": 1, "map50": 0.6}, {"epoch": 2, "map50": NaN}],'
                    b' "weights": {"best": "best.pt", "last": "last.pt"}}'
                ),
                headers={"content-type": "application/json"},
            )
        if request.method == "GET" and path == "/train/ext-1/weights/best":
            return httpx.Response(200, content=b"FAKE-WEIGHTS")
        if request.method == "DELETE" and path == "/train/ext-1":
            self.deletes.append(path)
            return httpx.Response(200, json={"status": "CANCELLED"})
        return httpx.Response(404, text="not found")


@pytest.fixture(autouse=True)
def _temp_dir_under_pytest(tmp_path_factory, monkeypatch) -> None:
    """Keep the temp files made by the worker thread inside pytest's temp directory."""
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path_factory.getbasetemp()))


def _enable(monkeypatch, service: Optional[FakeTrainService] = None) -> FakeTrainService:
    return (service or FakeTrainService()).install(monkeypatch)


def _make_task(db: Session, client: TestClient, headers: dict, count: int = 3, state: str = "DONE") -> Task:
    user = crud_user.get_user_by_username(db=db, username="test@example.com")
    with begin_transaction(db):
        task = crud_task.create(
            db=db,
            task=Task(
                name="cars",
                description="d",
                tips="t",
                media_type="IMAGE",
                config=TASK_CONFIG,
                created_by=user.id,
                updated_by=user.id,
            ),
        )
    # Stored files outlive the test DB rows and task ids are reused, so the file
    # names carry a random prefix to stay unique across tests.
    prefix = uuid.uuid4().hex[:8]
    for index in range(count):
        with IMAGE_PATH.open(mode="rb") as f:
            r = client.post(
                f"{settings.API_V1_STR}/tasks/{task.id}/attachments",
                headers=headers,
                files={"file": (f"test-{prefix}-{index}.png", f, "image/png")},
            )
        assert r.status_code == 201, r.text
    attachment_ids = [
        a.id for a in db.query(TaskAttachment).filter(TaskAttachment.task_id == task.id).all()
    ]
    with begin_transaction(db):
        crud_sample.batch(
            db=db,
            samples=[
                TaskSample(
                    task_id=task.id,
                    file_id=attachment_ids[index],
                    created_by=user.id,
                    updated_by=user.id,
                    data=json.dumps({"result": json.dumps(RECT_RESULT)}),
                    annotated_count=1,
                    state=state,
                )
                for index in range(count)
            ],
        )
    db.expire_all()
    return task


def _snapshot(job_id: int) -> dict:
    db = TestingSessionLocal()
    try:
        job = crud_train_job.get(db=db, job_id=job_id)
        return {
            "status": job.status,
            "output_model_id": job.output_model_id,
            "error_message": job.error_message,
            "sample_count": job.sample_count,
        }
    finally:
        db.close()


def _wait_until(condition, timeout: float = 15.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if condition():
            return
        time.sleep(0.02)
    raise AssertionError("condition was not met in time")


def _wait_terminal(job_id: int, timeout: float = 15.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        state = _snapshot(job_id)
        if state["status"] not in ACTIVE_STATUSES:
            return state
        time.sleep(0.05)
    raise AssertionError(f"training job {job_id} did not finish: {state}")


class TestDatasetBuilder:
    def test_rect_annotations_become_normalized_boxes(self, tmp_path) -> None:
        lines = yolo_dataset.annotation_lines(RECT_RESULT, ["car"], yolo_dataset.DETECT, 549, 698)
        assert lines == [EXPECTED_BOX_LINE]

    def test_polygons_switch_the_task_to_segment_mode(self) -> None:
        polygon = {
            "polygonTool": {
                "result": [
                    {
                        "label": "car",
                        "valid": True,
                        "points": [{"x": 54.9, "y": 69.8}, {"x": 164.7, "y": 69.8}, {"x": 54.9, "y": 209.4}],
                    }
                ]
            }
        }
        lines = yolo_dataset.annotation_lines(polygon, ["car"], yolo_dataset.SEGMENT, 549, 698)
        assert lines == ["0 0.100000 0.100000 0.300000 0.100000 0.100000 0.300000"]
        # The same polygon trained as detection is reduced to its bounding box.
        assert yolo_dataset.annotation_lines(polygon, ["car"], yolo_dataset.DETECT, 549, 698) == [EXPECTED_BOX_LINE]

        sample_done = TaskSample(data=json.dumps({"result": json.dumps(polygon)}))
        only_boxes = TaskSample(data=json.dumps({"result": json.dumps(RECT_RESULT)}))
        assert yolo_dataset.resolve_mode(json.loads(TASK_CONFIG), [only_boxes])[1] == yolo_dataset.DETECT
        assert yolo_dataset.resolve_mode(json.loads(TASK_CONFIG), [sample_done])[1] == yolo_dataset.SEGMENT

    def test_unknown_and_invalid_shapes_are_dropped(self) -> None:
        result = {
            "rectTool": {
                "result": [
                    {"x": 1, "y": 1, "width": 5, "height": 5, "label": "plane", "valid": True},
                    {"x": 1, "y": 1, "width": 5, "height": 5, "label": "car", "valid": False},
                    {"x": 900, "y": 900, "width": 10, "height": 10, "label": "car", "valid": True},
                ]
            }
        }
        assert yolo_dataset.annotation_lines(result, ["car"], yolo_dataset.DETECT, 549, 698) == []

    def test_build_dataset_writes_yolo_layout_and_split(self, client, testuser_token_headers, db, monkeypatch, tmp_path) -> None:
        _make_task(db, client, testuser_token_headers, count=3)
        samples = crud_train_job.list_done_samples(db=db, task_id=db.query(Task).first().id)
        summary = yolo_dataset.build_dataset(
            work_dir=tmp_path / "ds",
            samples=samples,
            classes=["car"],
            task_mode=yolo_dataset.DETECT,
            val_ratio=0.2,
        )
        assert (summary.train_count, summary.val_count, summary.skipped_count) == (2, 1, 0)

        labels = sorted(p.read_text() for p in (tmp_path / "ds" / "labels").rglob("*.txt"))
        assert labels == [EXPECTED_BOX_LINE + "\n"] * 3
        assert len(list((tmp_path / "ds" / "images" / "train").glob("*.png"))) == 2
        assert len(list((tmp_path / "ds" / "images" / "val").glob("*.png"))) == 1
        assert (tmp_path / "ds" / "data.yaml").read_text(encoding="utf-8") == (
            "train: images/train\nval: images/val\nnames:\n  0: \"car\"\n"
        )

        zip_path = yolo_dataset.zip_dir(tmp_path / "ds", tmp_path / "ds.zip")
        with zipfile.ZipFile(zip_path) as archive:
            assert "data.yaml" in archive.namelist()
            assert len(archive.namelist()) == 7


class TestTrainJobRouter:
    def test_job_completes_and_adds_model_to_library(
        self, client, testuser_token_headers, db, monkeypatch
    ) -> None:
        service = _enable(monkeypatch)
        task = _make_task(db, client, testuser_token_headers)

        r = client.post(
            f"{settings.API_V1_STR}/tasks/{task.id}/trainings",
            headers=testuser_token_headers,
            json={"name": "cars-v1", "epochs": 2, "imgsz": 640, "batch": 4},
        )
        assert r.status_code == 201, r.text
        job = r.json()["data"]
        assert job["status"] == "PENDING"
        assert job["task_mode"] == "detect"
        assert job["classes"] == ["car"]
        assert job["params"]["epochs"] == 2
        assert job["total_epochs"] == 2

        final = _wait_terminal(job["id"])
        assert final["status"] == "COMPLETED", final
        assert final["sample_count"] == 3

        # the dataset was uploaded with the agreed form fields
        assert len(service.submits) == 1
        assert b'filename="dataset.zip"' in service.submits[0]
        assert b'name="job_id"' in service.submits[0]
        assert f"{job['id']}".encode() in service.submits[0]
        assert b'name="task"' in service.submits[0]
        # the job's files were purged on the service afterwards
        assert service.deletes == ["/train/ext-1"]

        r = client.get(
            f"{settings.API_V1_STR}/tasks/{task.id}/trainings/{job['id']}", headers=testuser_token_headers
        )
        detail = r.json()["data"]
        assert detail["status"] == "COMPLETED"
        assert detail["progress"] == 100
        assert detail["epoch"] == 2
        assert detail["metrics"] == {"map50": None, "map50_95": 0.5, "precision": 0.9}
        assert detail["history"][1] == {"epoch": 2, "map50": None}
        model_id = detail["output_model_id"]
        assert model_id

        model = crud_yolo_model.get(db=db, model_id=model_id)
        assert model.name == "cars-v1-best"
        assert model.filename == "cars-v1-best.pt"
        assert model.format == ".pt"
        assert "mAP50" in model.description and "car" in model.description
        local_path = get_storage_backend().get_local_path(model.path)
        assert local_path.read_bytes() == b"FAKE-WEIGHTS"

        listed = client.get(f"{settings.API_V1_STR}/tasks/{task.id}/trainings", headers=testuser_token_headers)
        assert [item["id"] for item in listed.json()["data"]] == [job["id"]]

    def test_service_failure_marks_the_job_failed(self, client, testuser_token_headers, db, monkeypatch) -> None:
        _enable(monkeypatch, FakeTrainService(submit_status=500))
        task = _make_task(db, client, testuser_token_headers)

        r = client.post(f"{settings.API_V1_STR}/tasks/{task.id}/trainings", headers=testuser_token_headers, json={})
        assert r.status_code == 201
        final = _wait_terminal(r.json()["data"]["id"])
        assert final["status"] == "FAILED"
        assert final["error_message"]

    def test_running_job_blocks_a_second_one_and_can_be_cancelled(
        self, client, testuser_token_headers, db, monkeypatch
    ) -> None:
        service = _enable(monkeypatch, FakeTrainService(running_rounds=10_000))
        task = _make_task(db, client, testuser_token_headers)

        first = client.post(f"{settings.API_V1_STR}/tasks/{task.id}/trainings", headers=testuser_token_headers, json={})
        assert first.status_code == 201
        job_id = first.json()["data"]["id"]

        # wait until the job has been submitted and is being polled on the service
        _wait_until(lambda: service.status_calls > 0)

        second = client.post(f"{settings.API_V1_STR}/tasks/{task.id}/trainings", headers=testuser_token_headers, json={})
        assert second.status_code == 409

        r = client.post(
            f"{settings.API_V1_STR}/tasks/{task.id}/trainings/{job_id}/cancel", headers=testuser_token_headers
        )
        assert r.status_code == 200, r.text
        assert r.json()["data"]["status"] == "CANCELLED"
        assert "/train/ext-1" in service.deletes
        # cancelling twice is rejected
        assert (
            client.post(
                f"{settings.API_V1_STR}/tasks/{task.id}/trainings/{job_id}/cancel", headers=testuser_token_headers
            ).status_code
            == 409
        )
        time.sleep(0.2)
        assert _snapshot(job_id)["status"] == "CANCELLED"

    def test_requests_are_rejected_before_submitting(self, client, testuser_token_headers, db, monkeypatch) -> None:
        url = f"{settings.API_V1_STR}/tasks/{{task_id}}/trainings"

        # feature switch off
        monkeypatch.setattr(settings, "YOLO_TRAIN_ENABLED", False)
        task = _make_task(db, client, testuser_token_headers)
        assert client.post(url.format(task_id=task.id), headers=testuser_token_headers, json={}).status_code == 400

        # no completed samples
        _enable(monkeypatch)
        unannotated = _make_task(db, client, testuser_token_headers, count=2, state="NEW")
        r = client.post(url.format(task_id=unannotated.id), headers=testuser_token_headers, json={})
        assert r.status_code == 400

        # base model that is not a .pt checkpoint
        with open("labelu/tests/data/test.txt", "rb") as f:
            upload = client.post(
                f"{settings.API_V1_STR}/models",
                headers=testuser_token_headers,
                files={"file": ("weights.onnx", f, "application/octet-stream")},
            )
        onnx_id = upload.json()["data"]["id"]
        r = client.post(url.format(task_id=task.id), headers=testuser_token_headers, json={"base_model_id": onnx_id})
        assert r.status_code == 400

        # model name is used as a file name downstream, so it must stay strict
        assert (
            client.post(
                url.format(task_id=task.id), headers=testuser_token_headers, json={"model": "../etc/passwd"}
            ).status_code
            == 422
        )

        # a job the task does not own
        assert (
            client.get(
                url.format(task_id=task.id) + "/999999", headers=testuser_token_headers
            ).status_code
            == 404
        )

    def test_non_member_is_forbidden(self, client, testuser_token_headers, db, monkeypatch) -> None:
        _enable(monkeypatch)
        with begin_transaction(db):
            task = crud_task.create(
                db=db,
                task=Task(
                    name="other", description="d", tips="t", media_type="IMAGE", config=TASK_CONFIG,
                    created_by=999, updated_by=999,
                ),
            )
        r = client.post(f"{settings.API_V1_STR}/tasks/{task.id}/trainings", headers=testuser_token_headers, json={})
        assert r.status_code == 403


def _annotate_all(client: TestClient, headers: dict, task: Task) -> None:
    """Save every sample of `task` through the regular annotation endpoint."""
    db = TestingSessionLocal()
    try:
        sample_ids = [
            row.id for row in db.query(TaskSample.id).filter(TaskSample.task_id == task.id).order_by(TaskSample.id).all()
        ]
    finally:
        db.close()
    for sample_id in sample_ids:
        r = client.patch(
            f"{settings.API_V1_STR}/tasks/{task.id}/samples/{sample_id}",
            headers=headers,
            json={"data": {"result": json.dumps(RECT_RESULT)}, "annotated_count": 1},
        )
        assert r.status_code == 200, r.text


class TestAutoTrainOnFinish:
    def test_last_annotation_starts_a_training_job(self, client, testuser_token_headers, db, monkeypatch) -> None:
        service = _enable(monkeypatch)
        monkeypatch.setattr(settings, "YOLO_TRAIN_AUTO_ON_FINISH_ENABLED", True)
        # Models that other tests leave in the library must not leak into this one.
        monkeypatch.setattr(crud_yolo_model, "latest_pt", lambda db: None)
        task = _make_task(db, client, testuser_token_headers, count=3, state="NEW")

        _annotate_all(client, testuser_token_headers, task)

        jobs = crud_train_job.list_by_task(db=db, task_id=task.id)
        assert len(jobs) == 1
        assert jobs[0].name == "cars-auto"
        assert jobs[0].created_by == crud_user.get_user_by_username(db=db, username="test@example.com").id
        final = _wait_terminal(jobs[0].id)
        assert final["status"] == "COMPLETED"
        assert len(service.submits) == 1, "the dataset was never sent to the training service"
        assert final["output_model_id"]

    def test_no_job_while_the_switch_is_off(self, client, testuser_token_headers, db, monkeypatch) -> None:
        service = _enable(monkeypatch)
        task = _make_task(db, client, testuser_token_headers, count=3, state="NEW")

        _annotate_all(client, testuser_token_headers, task)

        assert crud_train_job.list_by_task(db=db, task_id=task.id) == []
        assert service.submits == []

    def test_a_task_trains_only_once(self, client, testuser_token_headers, db, monkeypatch) -> None:
        _enable(monkeypatch, FakeTrainService(submit_status=500))
        monkeypatch.setattr(settings, "YOLO_TRAIN_AUTO_ON_FINISH_ENABLED", True)
        task = _make_task(db, client, testuser_token_headers, count=2, state="NEW")
        _annotate_all(client, testuser_token_headers, task)
        _wait_terminal(crud_train_job.list_by_task(db=db, task_id=task.id)[0].id)

        # Re-saving a sample of an already finished task must not train again.
        sample_id = db.query(TaskSample.id).filter(TaskSample.task_id == task.id).first().id
        r = client.patch(
            f"{settings.API_V1_STR}/tasks/{task.id}/samples/{sample_id}",
            headers=testuser_token_headers,
            json={"data": {"result": json.dumps(RECT_RESULT)}, "annotated_count": 1},
        )
        assert r.status_code == 200
        assert len(crud_train_job.list_by_task(db=db, task_id=task.id)) == 1

    def test_saving_the_annotation_never_fails(self, client, testuser_token_headers, db, monkeypatch) -> None:
        _enable(monkeypatch)
        monkeypatch.setattr(settings, "YOLO_TRAIN_AUTO_ON_FINISH_ENABLED", True)
        # One sample is below YOLO_TRAIN_MIN_SAMPLES, so the job cannot be created.
        task = _make_task(db, client, testuser_token_headers, count=1, state="NEW")

        _annotate_all(client, testuser_token_headers, task)

        assert crud_train_job.list_by_task(db=db, task_id=task.id) == []

    def test_auto_training_starts_from_the_newest_uploaded_model(
        self, client, testuser_token_headers, db, monkeypatch
    ) -> None:
        _enable(monkeypatch)
        monkeypatch.setattr(settings, "YOLO_TRAIN_AUTO_ON_FINISH_ENABLED", True)
        task = _make_task(db, client, testuser_token_headers, count=2, state="NEW")
        with open("labelu/tests/data/test.txt", "rb") as f:
            uploaded = client.post(
                f"{settings.API_V1_STR}/models",
                headers=testuser_token_headers,
                files={"file": ("yolo11n.pt", f, "application/octet-stream")},
            )
        pt_id = uploaded.json()["data"]["id"]
        # Uploaded later, but a format training cannot start from.
        with open("labelu/tests/data/test.txt", "rb") as f:
            client.post(
                f"{settings.API_V1_STR}/models",
                headers=testuser_token_headers,
                files={"file": ("yolo11n.onnx", f, "application/octet-stream")},
            )

        _annotate_all(client, testuser_token_headers, task)

        jobs = crud_train_job.list_by_task(db=db, task_id=task.id)
        assert len(jobs) == 1
        assert jobs[0].base_model_id == pt_id

    def test_all_trainings_lists_only_accessible_tasks(self, client, testuser_token_headers, db, monkeypatch) -> None:
        _enable(monkeypatch)
        task = _make_task(db, client, testuser_token_headers)
        url = f"{settings.API_V1_STR}/tasks/{task.id}/trainings"
        job_id = client.post(url, headers=testuser_token_headers, json={}).json()["data"]["id"]
        _wait_terminal(job_id)

        # A task of somebody else must not show up.
        with begin_transaction(db):
            other = crud_task.create(
                db=db,
                task=Task(
                    name="other", description="d", tips="t", media_type="IMAGE", config=TASK_CONFIG,
                    created_by=999, updated_by=999,
                ),
            )
        with begin_transaction(db):
            crud_train_job.create(
                db=db,
                job=TrainJob(
                    task_id=other.id,
                    name="hidden",
                    task_mode="detect",
                    status="COMPLETED",
                    params="{}",
                    total_epochs=1,
                    created_by=999,
                ),
            )

        r = client.get(f"{settings.API_V1_STR}/trainings", headers=testuser_token_headers)

        assert r.status_code == 200
        jobs = r.json()["data"]
        assert [job["id"] for job in jobs] == [job_id]
        assert jobs[0]["task_name"] == "cars"
        assert jobs[0]["log_tail"] is None, "the list must not carry every job's log"
