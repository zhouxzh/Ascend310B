import hashlib
import io
from unittest.mock import patch

import pytest

from ascend_edge_chat.artifacts import model_store as store


@pytest.mark.parametrize("length,payload,valid", [
    (None, b"abc", True),
    ("3", b"abc", True),
    ("2", b"abc", False),
    ("invalid", b"abc", False),
    (None, b"ab", False),
    (None, b"abcd", False),
    (None, b"xyz", False),
])
def test_locked_download(tmp_path, length, payload, valid):
    url = "https://hf-mirror.com/example"
    spec = store.ArtifactSpec("model", "weights", "model.bin", url, 3,
                              hashlib.sha256(b"abc").hexdigest())
    response = io.BytesIO(payload)
    response.headers = ({"Transfer-Encoding": "chunked"} if length is None
                        else {"Content-Length": length})
    target = tmp_path / spec.filename
    with patch.object(store, "urlopen", return_value=response):
        if valid:
            store._download_one(url, target, spec)
            assert target.read_bytes() == b"abc"
        else:
            with pytest.raises(store.ArtifactError):
                store._download_one(url, target, spec)
            assert not target.exists()
    assert not (tmp_path / ".model.bin.part").exists()
