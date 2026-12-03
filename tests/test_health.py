from typing import Any

import pytest
from botocore.exceptions import ClientError
from fastapi.testclient import TestClient

from app import storage
from app.main import app
from tests.conftest import needs_services


def test_health() -> None:
    assert TestClient(app).get("/health").json() == {"status": "ok"}


@needs_services
def test_ready_checks_every_dependency() -> None:
    with TestClient(app) as c:  # runs the lifespan, so the Redis pool exists
        r = c.get("/health/ready")
    assert r.status_code == 200, r.text
    assert r.json() == {"status": "ok", "database": "ok", "redis": "ok", "storage": "ok"}


def test_a_paused_store_is_reported_not_mistaken_for_a_missing_bucket(monkeypatch: pytest.MonkeyPatch) -> None:
    """Supabase answers 540 when its project is paused. That must not turn into a CreateBucket attempt."""

    class Paused:
        exceptions = type("E", (), {"ClientError": ClientError})

        def head_bucket(self, **_: Any) -> None:
            raise ClientError({"Error": {"Code": "540"}, "ResponseMetadata": {"HTTPStatusCode": 540}}, "HeadBucket")

        def create_bucket(self, **_: Any) -> None:
            raise AssertionError("must not try to create the bucket")

    monkeypatch.setattr(storage.boto3, "client", lambda *a, **k: Paused())
    storage._client.cache_clear()
    try:
        with pytest.raises(storage.StorageUnavailable, match="540.*paused"):
            storage.put("k", b"x")
    finally:
        storage._client.cache_clear()
