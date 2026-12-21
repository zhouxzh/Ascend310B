"""对教材模型和数据清单、双板共存和离线校验做无硬件测试。"""
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import download_case_datasets as datasets
import download_case_models as models
from common import model_downloader as downloader
from common.case_assets import detect_tier, om_dir, run_dataset


class AssetsTest(unittest.TestCase):
    def test_case_catalogs(self):
        self.assertEqual(set(datasets.DEFAULTS), set(range(1, 10)))
        self.assertEqual(datasets.REVISION, "main")
        self.assertEqual(set(models.MANIFESTS), set(datasets.DEFAULTS))
        for number, subset in datasets.DEFAULTS.items():
            self.assertEqual(datasets.FILES[subset][0], number)
            self.assertRegex(models.MANIFESTS[number], "^[a-f0-9]{64}$")
            self.assertRegex(models.CASE_REVISIONS.get(number, models.REVISION), "^[a-f0-9]{40}$")
        for number, name, digest in datasets.FILES.values():
            self.assertIn(number, datasets.DEFAULTS)
            self.assertEqual(Path(name).name, name)
            self.assertRegex(digest, "^[a-f0-9]{64}$")

    def test_case_entry_points_and_manifests(self):
        # 分案例迁移期间，新增清单和数据入口必须成对提交。
        root = Path(__file__).resolve().parent
        cases = {p.parents[1] for p in root.glob("case[1-9]/models/manifest.json")}
        self.assertIn(root / "case4", cases)
        self.assertEqual(cases, {p.parents[1] for p in root.glob("case[1-9]/scripts/download_datasets.py")})
        for case in cases:
            for kind in ("models", "datasets"):
                self.assertTrue((case / "scripts" / f"download_{kind}.py").is_file())
            manifest = json.loads((case / "models/manifest.json").read_bytes())
            self.assertEqual(manifest["repo"], models.REPO)
            self.assertEqual(manifest["revision"], "main")
            rows = manifest["files"]
            self.assertEqual(len(rows), len({r["path"].lower() for r in rows}))
            self.assertEqual({r["tier"] for r in rows if r["path"].endswith(".om")}, {"8T", "20T"})
            for row in rows:
                if row["path"].endswith(".om"):
                    self.assertTrue(row["path"].startswith("om/" + row["tier"] + "/"))
                if row["path"].endswith(".onnx"):
                    self.assertTrue(row["path"].startswith("onnx/"))
                self.assertRegex(row["sha256"], "^[a-f0-9]{64}$")
                self.assertGreater(row["bytes"], 0)
                for key in ("path", "remote"):
                    downloader.child(case / "models", row[key])

    def test_dataset_entry_and_offline_check(self):
        payload = io.BytesIO()
        with zipfile.ZipFile(payload, "w") as z:
            z.writestr("input/a.txt", b"demo")
        raw = payload.getvalue()
        fixture = (3, "ddsp-demo.zip", hashlib.sha256(raw).hexdigest())
        with tempfile.TemporaryDirectory() as folder, patch.dict(datasets.FILES, {"ddsp-demo": fixture}):
            case = Path(folder).resolve() / "case3"
            with patch.object(datasets, "fetch", return_value=raw) as fetch:
                run_dataset(case, ["--endpoint", "https://example.org"])
                fetch.assert_called_once_with(
                    f"https://example.org/datasets/{datasets.REPO}/resolve/{datasets.REVISION}/case3/ddsp-demo.zip")
            target = case / "data/input/a.txt"
            self.assertEqual(target.read_bytes(), b"demo")
            with patch.object(datasets, "fetch", side_effect=AssertionError):
                run_dataset(case, ["--check"])
                target.write_bytes(b"bad")
                with self.assertRaises(ValueError):
                    run_dataset(case, ["--check"])
                self.assertEqual(target.read_bytes(), b"bad")
                for option in ("--case=1", "--output=other", "--subset=coco500"):
                    with self.assertRaises(SystemExit):
                        run_dataset(case, [option])

    def test_coco500_separate_from_default_and_legacy_output(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(datasets, "checked") as read, \
                patch.object(datasets, "gallery"), patch.object(datasets, "unpack"):
            root = Path(folder).resolve()
            case = root / "case2"
            with patch.object(datasets, "__file__", str(root / "download_case_datasets.py")):
                datasets.main(["--case", "2", "--check"])
                self.assertEqual(read.call_args.args[0], case / "data/coco32.zip")
                run_dataset(case, ["--subset", "coco500", "--check"])
                self.assertEqual(read.call_args.args[0], case / "data/coco500/coco500.json")
                datasets.main(["--case", "2", "--subset", "coco500", "--output", folder, "--check"])
                self.assertEqual(read.call_args.args[0], root / "coco500.json")

    def test_palm_demo_keeps_case4_classroom_readme(self):
        payload = io.BytesIO()
        with zipfile.ZipFile(payload, "w") as archive:
            archive.writestr("README.md", b"classroom")
        raw = payload.getvalue()
        fixture = (4, "palm-demo.zip", hashlib.sha256(raw).hexdigest())
        with tempfile.TemporaryDirectory() as folder, patch.dict(datasets.FILES, {"palm-demo": fixture}):
            case = Path(folder).resolve() / "case4"
            with patch.object(datasets, "fetch", return_value=raw):
                run_dataset(case, [])
            self.assertEqual((case / "data/classroom-data.md").read_bytes(), b"classroom")
            with patch.object(datasets, "fetch", side_effect=AssertionError):
                run_dataset(case, ["--check"])
                run_dataset(Path(folder).resolve() / "case6", ["--list"])

    def test_legacy_model_cli_uses_case_manifest(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(downloader, "main") as install:
            root = Path(folder).resolve()
            case = root / "case5"
            target = case / "models"
            target.mkdir(parents=True)
            (target / "manifest.json").write_text("{}")
            with patch.object(models, "__file__", str(root / "download_case_models.py")):
                models.main(["--case", "5", "--tier", "20T", "--output", str(target),
                             "--check", "--profile", "torchsig", "--endpoint", "https://example.org"])
            install.assert_called_once_with(case, ["--tier", "20T", "--endpoint", "https://example.org",
                                                   "--check", "--profile", "torchsig"])

    def test_tiers(self):
        with patch("common.case_assets.subprocess.check_output") as probe:
            for label, tier in (("310B4", "8T"), ("Ascend310B1", "20T")):
                probe.return_value = label
                self.assertEqual(detect_tier(), tier)
            for label in ("310B1 310B4", "310B2", ""):
                probe.return_value = label
                with self.assertRaises(ValueError):
                    detect_tier()

    def test_local_mirror(self):
        with tempfile.TemporaryDirectory() as folder:
            case = Path(folder).resolve() / "case1"
            models = case / "models"
            models.mkdir(parents=True)
            repo, revision = "zhouxzh/Ascend310B-Models", "main"
            rows = []
            for tier in ("8T", "20T"):
                name = f"om/{tier}/model.om"
                payload = tier.encode()
                source = case / repo / "resolve" / revision / "case1" / name
                source.parent.mkdir(parents=True)
                source.write_bytes(payload)
                rows.append(dict(remote=name, path=name, role="runtime", tier=tier,
                                 bytes=len(payload), sha256=hashlib.sha256(payload).hexdigest()))
            (models / "manifest.json").write_text(json.dumps(dict(repo=repo, revision=revision, files=rows)))
            for tier in ("8T", "20T"):
                downloader.main(case, ["--tier", tier, "--endpoint", case.as_uri()])
                self.assertEqual(om_dir(case), models / "om" / tier)
            with patch.object(downloader, "urlopen", side_effect=AssertionError):
                downloader.main(case, ["--all", "--check"])
                bad = models / rows[0]["path"]
                bad.write_bytes(b"XX")
                with self.assertRaises(SystemExit):
                    downloader.main(case, ["--all", "--missing-only"])
                self.assertEqual(bad.read_bytes(), b"XX")
            for bad_name in ("../other", "/tmp/test", "om/../model", "D:/model"):
                with self.assertRaises(ValueError):
                    downloader.child(models, bad_name)
