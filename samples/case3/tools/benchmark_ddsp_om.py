"""在板端按清单顺序测量一组 OM，模型只加载一次，输入与输出均留在设备。"""

import sys
import hashlib
import time
import json
from pathlib import Path


def check(rc):
    if rc != 0:
        raise RuntimeError(f"ACL {rc}")


def value(pair):
    v, rc = pair
    check(rc)
    return v


def run(path, profile):
    model = value(acl.mdl.load_from_file(str(path)))
    desc = acl.mdl.create_desc()
    check(acl.mdl.get_desc(desc, model))
    buffers = []
    datasets = []
    sizes = []
    for name in ("input", "output"):
        dataset = acl.mdl.create_dataset()
        datasets.append(dataset)
        sizes.append([])
        for i in range(getattr(acl.mdl, "get_num_" + name + "s")(desc)):
            n = getattr(acl.mdl, "get_" + name + "_size_by_index")(desc, i)
            assert n > 0
            sizes[-1].append(n)
            ptr = value(acl.rt.malloc(n, 2))
            check(acl.rt.memset(ptr, n, 0, n))
            buf = acl.create_data_buffer(ptr, n)
            value(acl.mdl.add_dataset_buffer(dataset, buf))
            buffers.append((buf, ptr, n))
    times = []
    for _ in range(10 + (5 if profile else 150)):
        t = time.perf_counter_ns()
        check(acl.mdl.execute(model, *datasets))
        check(acl.rt.synchronize_device())
        times.append((time.perf_counter_ns() - t) / 1e6)

    for buf, ptr, n in buffers:
        check(acl.destroy_data_buffer(buf))
        check(acl.rt.free(ptr))
    for ds in datasets:
        check(acl.mdl.destroy_dataset(ds))
    check(acl.mdl.destroy_desc(desc))
    check(acl.mdl.unload(model))
    return dict(model=model, times=times[10:], warm=times[:10])


if __name__ == "__main__":
    import acl

    if len(sys.argv) != 5 or sys.argv[1] not in {"base", "prof"} or not __debug__:
        sys.exit("python tools/benchmark_ddsp_om.py base|prof START STOP REPORT")
    # msprof 会把数字参数展开为绝对路径，取末段还原清单下标。
    profile = sys.argv[1] == "prof"
    root = Path(__file__).resolve().parents[1]
    tier = (root / "models/.active-tier").read_text().strip()
    manifest = json.loads((root / "models/manifest.json").read_bytes())
    rows = sorted(
        [
            r
            for r in manifest["files"]
            if r.get("tier") == tier and r["path"].endswith(".om")
        ],
        key=lambda x: x["path"],
    )
    assert len(rows) == {"8T": 40, "20T": 24}[tier]
    check(acl.init())
    check(acl.rt.set_device(0))
    ctx = value(acl.rt.create_context(0))
    for r in rows[int(Path(sys.argv[2]).name) : int(Path(sys.argv[3]).name)]:
        f = root / "models" / r["path"]
        assert (
            f.stat().st_size == r["bytes"]
            and hashlib.sha256(f.read_bytes()).hexdigest() == r["sha256"]
        )
        j = run(f, profile)
        with open(sys.argv[4], "a") as out:
            print(json.dumps(dict(**j, path=r["path"], sha=r["sha256"])), file=out)
    check(acl.rt.destroy_context(ctx))
    check(acl.rt.reset_device(0))
    check(acl.finalize())
