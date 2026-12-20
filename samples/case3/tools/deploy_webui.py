"""在开发电脑构建前端，只向同版本的开发板传输校验过的页面资源。"""

import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess

CASE = Path(__file__).resolve().parents[1]
REMOTE = "/home/HwHiAiUser/Ascend310B/samples/case3"


def install():
    """在板端独立目录校验，原子切换，保留原版。"""
    import base64
    import ctypes
    import hashlib
    import json
    import os
    from pathlib import Path
    import re
    import subprocess
    import sys
    import tempfile

    request = json.load(sys.stdin)
    root = Path.cwd()
    web = root / "webui"
    current = web / "dist"

    def check():
        if str(root) != request["root"] or web.is_symlink() or current.is_symlink():
            sys.exit("Unexpected path or symlink")
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        if head != request["revision"]:
            sys.exit("Check out the same Git revision on both machines first")
        subprocess.run(
            ["git", "diff", "--quiet", "HEAD", "--", ".", "../common"], check=True
        )
        if subprocess.check_output(["ss", "-H", "-ltn", "sport = :8765"]).strip():
            sys.exit("Stop the current workstation before switching bundles")

    check()
    reports = root / "docs/evidence"
    if reports.is_symlink():
        sys.exit("Unexpected reports symlink")
    reports.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(dir=reports, prefix="frontend-"))
    candidate = staging / "dist"
    candidate.mkdir()
    for name, (digest, data) in request["files"].items():
        if not re.fullmatch(r"index\.html|assets/[A-Za-z0-9_.-]+\.(?:js|css)", name):
            sys.exit("Unexpected asset: " + name)
        path = candidate / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(base64.b64decode(data, validate=True))
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            sys.exit("SHA-256 mismatch: " + name)
    if not (candidate / "index.html").is_file():
        sys.exit("Missing index.html")
    check()
    if request["check_only"]:
        print("Verified without switching:", candidate)
    elif current.exists():
        if not current.is_dir():
            sys.exit("Expected a directory at webui/dist")
        exchange = ctypes.CDLL(None, use_errno=True).renameat2
        if exchange(-100, os.fsencode(candidate), -100, os.fsencode(current), 2):
            raise OSError(ctypes.get_errno(), "Cannot exchange directories")
        print("Previous bundle:", candidate)
    else:
        candidate.rename(current)
        print("Installed:", current)


def main():
    import inspect

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target")
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.@-]*", args.target):
        parser.error("Use a configured SSH alias or user@host")
    revision = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=CASE, text=True
    ).strip()
    web = CASE / "webui"
    npm = shutil.which("npm.cmd") or shutil.which("npm")
    if not npm:
        parser.error("Install Node.js and npm first")
    for command in (["ci"], ["run", "test"], ["run", "build"]):
        subprocess.run([npm, *command], cwd=web, check=True)
    dist = web / "dist"
    files = {}
    for path in dist.rglob("*"):
        if path.is_symlink():
            parser.error("Unexpected symlink in dist")
        if path.is_file():
            data = path.read_bytes()
            files[path.relative_to(dist).as_posix()] = [
                hashlib.sha256(data).hexdigest(),
                base64.b64encode(data).decode("ascii"),
            ]
    if "index.html" not in files or not any(name.endswith(".js") for name in files):
        parser.error("Incomplete Vite build")
    code = base64.b64encode(
        (inspect.getsource(install) + "\ninstall()").encode()
    ).decode()
    command = (
        f"cd {REMOTE} && source /usr/local/miniconda3/etc/profile.d/conda.sh && "
        "conda activate ascend && export PYTHONNOUSERSITE=1 && "
        f"python -c \"import base64; exec(base64.b64decode('{code}'))\""
    )
    request = dict(
        root=REMOTE, revision=revision, files=files, check_only=args.check_only
    )
    subprocess.run(
        ["ssh", args.target, command], input=json.dumps(request).encode(), check=True
    )


if __name__ == "__main__":
    main()
