from fastapi.testclient import TestClient

from app import main
from app.llm import ChatResult
from tests.conftest import ScriptedLLM


def test_chat_feedback_metrics_flow(make_agent, settings, monkeypatch):
    agent = make_agent(ScriptedLLM([ChatResult(content="Yüzde 6 [KAYNAK 1]", prompt_tokens=100, completion_tokens=20)]))
    main.app.dependency_overrides[main.get_agent] = lambda: agent
    main.app.dependency_overrides[main.get_telemetry] = lambda: agent.telemetry
    client = TestClient(main.app)

    r = client.post("/chat", json={"question": "Fındık nem sınırı?"})
    assert r.status_code == 200
    body = r.json()
    assert body["answer"].startswith("Yüzde 6")

    assert client.post("/feedback", json={"request_id": body["request_id"], "score": 1}).json() == {"ok": True}
    assert client.post("/feedback", json={"request_id": 9999, "score": 1}).status_code == 404

    metrics = client.get("/metrics").json()
    assert metrics["total_requests"] == 1
    assert metrics["avg_feedback"] == 1

    assert client.post("/chat", json={"question": ""}).status_code == 422
    assert "askAgroAssistant" in str(client.get("/openapi.json").json())
    main.app.dependency_overrides.clear()
