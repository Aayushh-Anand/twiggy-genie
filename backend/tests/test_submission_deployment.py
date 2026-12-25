from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.responses import StreamingResponse
import pytest

from app.core.public_demo import PublicDemoGuard, SlidingWindow


def test_window_capacity_is_atomic_and_prunes_expired_keys():
    time = [0]
    limit = SlidingWindow(max_keys=2, clock=lambda: time[0])
    assert limit.allow([("global", 10, 100), ("a", 1, 10)])[0]
    assert not limit.allow([("global", 10, 100), ("b", 1, 10)])[0]
    assert len(limit.windows["global"]) == 1
    time[0] = 11
    assert limit.allow([("global", 10, 100), ("b", 1, 10)])[0]
    assert "a" not in limit.windows


def test_rejected_request_does_not_consume_other_bucket():
    limit = SlidingWindow(clock=lambda: 0)
    assert limit.allow([("global", 2, 60), ("client", 1, 60)])[0]
    assert not limit.allow([("global", 2, 60), ("client", 1, 60)])[0]
    assert limit.allow([("global", 2, 60), ("other", 1, 60)])[0]


def test_hosted_demo_guard_preserves_mcp_and_streaming(monkeypatch):
    monkeypatch.setenv("PUBLIC_DEMO_DAILY_CHAT_LIMIT", "40")
    app = FastAPI()

    @app.post("/api/eval/token")
    def demo():
        return {"token": "test-only"}

    @app.post("/mcp")
    def mcp():
        return {"ok": True}

    @app.post("/api/genie/chat/stream")
    def stream():
        return StreamingResponse(iter(["data: one\n\n","data: two\n\n"]),
                                 media_type="text/event-stream")

    with TestClient(PublicDemoGuard(app, clock=lambda: 0)) as client:
        assert client.post("/api/eval/token").json() == {"token":"test-only"}
        assert client.post("/api/eval/token", content=b"x"*65537).status_code == 413
        for _ in range(30):
            result = client.post("/api/genie/chat/stream", headers={"Authorization":"Bearer test-only"})
            assert result.status_code == 200
            assert result.text == "data: one\n\ndata: two\n\n"
        blocked = client.post("/api/genie/chat/stream", headers={"Authorization":"Bearer test-only"})
        assert blocked.status_code == 429
        assert int(blocked.headers["Retry-After"]) > 0
        assert client.post("/mcp").json() == {"ok": True}


def test_evaluation_summary_refuses_empty_or_unverified_run():
    from scripts.publish_evaluation_summary import build_summary
    from evaluation.catalog import Catalog
    run = {"dataset_sha256":Catalog().sha256, "plan":list(range(1,26)), "results":[]}
    with pytest.raises(ValueError, match="25 original cases"):
        build_summary(run, model="gemini-test", free_tier=True)
