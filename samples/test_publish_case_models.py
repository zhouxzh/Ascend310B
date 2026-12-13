"""发布器离线测试。仅使用临时文件和模拟 HF 客户端。"""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import tempfile
import unittest

import publish_case_models as hub


class PublishTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = Path(temp.name) / "example.om"
        path.write_bytes(b"example")
        self.row = dict(local=path, hub_path="cases/case04/om/8T/example.om",
                        bytes=7, sha256=hub.digest(path))
        self.remote = SimpleNamespace(rfilename=self.row["hub_path"], size=7,
                                      lfs=SimpleNamespace(sha256=self.row["sha256"]))
        self.head = SimpleNamespace(sha="a" * 40, siblings=[self.remote])
        self.api = Mock()
        self.api.model_info.return_value = self.head

    def test_unchanged_and_conflicts_never_commit(self):
        self.assertEqual(hub.publish(self.api, [self.row], "noop"), self.head.sha)
        self.remote.lfs.sha256 = "0" * 64
        with self.assertRaises(hub.PublishError):
            hub.publish(self.api, [self.row], "conflict")
        self.api.create_commit.assert_not_called()

    def test_conditional_commit_and_read_back(self):
        revision = "b" * 40
        self.api.model_info.side_effect = [
            SimpleNamespace(sha=self.head.sha, siblings=[]),
            SimpleNamespace(sha=revision, siblings=[self.remote]),
        ]
        self.api.create_commit.return_value.oid = revision
        self.assertEqual(hub.publish(self.api, [self.row], "added"), revision)
        args = self.api.create_commit.call_args.kwargs
        self.assertEqual(args["repo_id"], "zhouxzh/Ascend310B-Models")
        self.assertEqual(args["parent_commit"], self.head.sha)
        self.assertEqual([op.path_in_repo for op in args["operations"]], [self.row["hub_path"]])
        self.assertEqual(self.api.model_info.call_args.kwargs["revision"], revision)

    def test_changed_input_and_missing_readback(self):
        self.head.siblings = []
        self.row["local"].write_bytes(b"changed")
        with self.assertRaises(hub.PublishError):
            hub.publish(self.api, [self.row], "changed")
        self.api.create_commit.assert_not_called()
        self.row["local"].write_bytes(b"example")
        self.api.create_commit.return_value.oid = self.head.sha
        with self.assertRaises(hub.PublishError):
            hub.publish(self.api, [self.row], "missing")


if __name__ == "__main__":
    unittest.main()
