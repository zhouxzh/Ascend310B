from pathlib import Path
from unittest.mock import patch

from ascend_edge_chat import cli
from ascend_edge_chat.ui.web import TextChatSettings


def test_browser_ui_defaults_to_loopback(monkeypatch, tmp_path):
    monkeypatch.setenv("ASCEND_EDGE_CHAT_ENV_FILE", str(tmp_path / "empty.env"))
    monkeypatch.delenv("ASCEND_EDGE_CHAT_UI_HOST", raising=False)
    monkeypatch.delenv("ASCEND_EDGE_CHAT_UI_PORT", raising=False)
    assert TextChatSettings.__dataclass_fields__["host"].default == "127.0.0.1"
    with patch.object(cli, "_ui", return_value=0) as launch:
        assert cli.main(["ui"]) == 0
        launch.assert_called_once_with("127.0.0.1", 7865)
        assert cli.main(["ui", "--host", "192.0.2.1"]) == 0
        launch.assert_called_with("192.0.2.1", 7865)
    examples = (Path(__file__).resolve().parents[1] / "configs").glob("release*.env.example")
    for example in examples:
        assert "ASCEND_EDGE_CHAT_UI_HOST=127.0.0.1" in example.read_text("utf-8").splitlines()
