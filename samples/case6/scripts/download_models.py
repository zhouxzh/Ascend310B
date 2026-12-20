"""核对并下载教师授权的案例 6 语义模型。"""
import argparse
import json
from pathlib import Path
import shutil
import sys

CASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CASE.parent))
sys.path.insert(0, str(CASE))
from common.model_downloader import child, verified
from vision.semantic_models import MODELS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument('--model', choices=MODELS)
    scope.add_argument('--tier', choices=['8T', '20T'])
    scope.add_argument('--all', action='store_true')
    scope.add_argument('--onnx', action='store_true')
    parser.add_argument('--list', action='store_true')
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--missing-only', action='store_true')
    args = parser.parse_args()
    root = (CASE / 'models').resolve()
    manifest = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
    if args.onnx or args.tier == '20T':
        parser.error('车载语义入口使用 8T OM；其他实验产物见文档 15')
    names = (args.model,) if args.model else tuple(MODELS)
    for name in names:
        _, stem, size, digest = MODELS[name]
        relative = f'om/8T/{stem}.om'
        row = next((row for row in manifest['files'] if row['path'] == relative), None)
        if row is None or (row['bytes'], row['sha256']) != (size, digest):
            parser.error(f'模型清单与运行目录不一致：{name}')
        path = child(root, relative)
        if args.list:
            print(name, relative, size, digest)
            continue
        if verified(path, row):
            print('OK', relative)
            continue
        if args.check or path.exists():
            parser.error(f'缺失或校验失败，保留现有文件：{relative}')
        try:
            from huggingface_hub import hf_hub_download
        except ImportError:
            parser.error('下载需要 huggingface_hub 和教师授权的 Hugging Face 登录；离线校验无需安装')
        source = Path(hf_hub_download(repo_id=manifest['repo'], revision=manifest['revision'],
                                     filename=row['remote'], token=True))
        if not verified(source, row):
            parser.error(f'下载文件校验失败：{relative}')
        path.parent.mkdir(parents=True, exist_ok=True)
        part = child(path.parent, path.name + '.part')
        shutil.copyfile(source, part)
        if not verified(part, row):
            parser.error(f'复制文件校验失败：{relative}')
        part.replace(path)
        print('OK', relative)


if __name__ == "__main__":
    main()
