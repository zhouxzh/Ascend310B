from types import SimpleNamespace
import sys

import pytest
from ascend_edge_chat.backends import mindspore_qwen as q


class Tokenizer:
    eos_token_id = 7

    def decode(self, ids, **kwargs):
        return bytes(ids).decode("utf-8", errors="replace")


def provider():
    profile = SimpleNamespace(id="qwen2-1.5b-instruct-mindspore", model_id="Qwen/Qwen2-1.5B-Instruct",
                              revision="b139ca2b8d7ba579ed727ffcd7060075666a808b",
                              mirror="https://hf-mirror.com", context_length=1024)
    return q.MindSporeChatProvider(profile, generation_timeout=3)


def test_memory_before_load_and_generation(monkeypatch):
    monkeypatch.setattr(q.Path, "read_text", lambda *a, **kw: "MemAvailable: 1024 kB\n")
    item = provider()
    monkeypatch.setenv("ASCEND_EDGE_CHAT_MIN_AVAILABLE_MIB_LOAD", "2")
    monkeypatch.setenv("ASCEND_EDGE_CHAT_MIN_AVAILABLE_MIB_GENERATE", "2")
    with pytest.raises(q.ProviderUnavailable, match="LOAD"):
        item.load()
    with pytest.raises(q.ProviderUnavailable, match="GENERATE"):
        item._check_budget([], 3)
    monkeypatch.setenv("ASCEND_EDGE_CHAT_MIN_AVAILABLE_MIB_LOAD", "1")
    q._check_host_memory("LOAD")
    assert "内存分配失败" in q._generation_error(RuntimeError("Alloc failed"))


def test_truncated_unicode():
    ids = list("你好".encode())
    assert q._completion_text(Tokenizer(), ids[:-1], "length") == "你"
    assert q._completion_text(Tokenizer(), ids, "length") == "你好"
    with pytest.raises(q.ProviderUnavailable):
        q._completion_text(Tokenizer(), [255, 65], "length")


def test_stream_recovers_split_character(monkeypatch):
    item = provider()
    item.tokenizer = Tokenizer()
    item.model = SimpleNamespace(generate=lambda **kw: [[1, 2, *"你好".encode()]])
    item._healthy = item._loaded = True
    monkeypatch.setattr(item, "_check_budget", lambda *a: ([[1, 2]], 2))
    monkeypatch.setattr(item, "_generate_kwargs", lambda *a: {})
    monkeypatch.setitem(sys.modules, "mindnlp.transformers", SimpleNamespace(
        TextIteratorStreamer=lambda *a, **kw: iter(["你", "\ufffd", "\ufffd"])))
    assert list(item.stream([], 6)) == [("你", 1), ("你好", 6)]
