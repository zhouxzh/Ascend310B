import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, call

import pytest
from ascend_edge_chat import backend_supervisor as mod


def supervisor(tmp_path):
    item = mod.BackendSupervisor(catalog_path=tmp_path, acl_catalog_path=tmp_path, candidate_data_dir=tmp_path)
    item.public_backends = lambda: []
    return item


@pytest.mark.parametrize("role", ["_gateway", "_worker"])
def test_dead_process_not_ready(tmp_path, role):
    item = supervisor(tmp_path)
    item._backend = "mindspore"
    item._gateway = SimpleNamespace(returncode=None)
    item._worker = SimpleNamespace(returncode=None)
    assert item.status()["ready"]
    getattr(item, role).returncode = -9
    state = item.status()
    assert not state["ready"]
    assert "-9" in state["last_error"] and "核对" in state["last_error"]


@pytest.mark.parametrize("failure", [RuntimeError("gateway failed"), asyncio.CancelledError()])
def test_transition_cleanup(tmp_path, monkeypatch, failure):
    item = supervisor(tmp_path)
    worker = SimpleNamespace(returncode=None, pid=1)
    gateway = SimpleNamespace(returncode=None, pid=2)
    monkeypatch.setattr(mod, "load_profiles", lambda path: {"test": object()})
    item._mindspore_catalog = lambda: {"test": {"selectable": True, "worker_registry": "test"}}
    item._spawn = AsyncMock(side_effect=[worker, gateway])
    item._stop_process = AsyncMock()
    item._wait_worker = AsyncMock()
    item._health = AsyncMock(side_effect=failure)
    with pytest.raises((mod.SupervisorError, asyncio.CancelledError)):
        asyncio.run(item.select("mindspore", "test"))
    assert item._stop_process.await_args_list[-2:] == [call(gateway), call(worker)]
    assert item._worker is item._gateway is None


def test_ui_health_reflects_exited_worker(monkeypatch):
    from fastapi.testclient import TestClient
    from ascend_edge_chat.ui.web import TextChatSettings, create_text_chat_app

    settings = TextChatSettings(gateway_api_key="gateway-token-0123456789",
                                backend_supervisor_url="http://127.0.0.1:7863")
    app = create_text_chat_app(settings, llm=object())

    async def get_status(client, url, **kwargs):
        assert url.endswith("/api/status")
        return mod.httpx.Response(200, request=mod.httpx.Request("GET", url), json={
            "backend": "mindspore", "ready": False, "last_error": "推理进程已退出，退出码为 -9"})

    monkeypatch.setattr(mod.httpx.AsyncClient, "get", get_status)
    with TestClient(app) as client:
        status = client.get("/health").json()
    assert status["status"] == "degraded"
    assert not status["worker"]["ready"]
    assert "-9" in status["worker"]["reason"]
