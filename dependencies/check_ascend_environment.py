"""Audit the shared board environment; optionally install only absent packages."""
import argparse
import importlib.metadata as metadata
import importlib.util
import json
import os
from pathlib import Path
import site
import subprocess
import sys
import sysconfig


REQUIREMENTS = Path(__file__).with_name('requirements-ascend.txt')
CASES = {
    'case1': 'fastapi uvicorn python-multipart httpx numpy opencv-python-headless requests onnx pytest',
    'case2': 'numpy opencv-python-headless onnxruntime scipy fastapi uvicorn',
    'case3': 'numpy scipy mido python-rtmidi sounddevice fastapi pydantic uvicorn websockets pytest onnx ais-bench aclruntime',
    'case4': 'fastapi uvicorn python-multipart numpy pandas opencv-python-headless cryptography pytest httpx tomli',
    'case5': 'pyusb PySide6 pyqtgraph numpy onnx onnxruntime pytest',
    'case6': 'gradio numpy onnx opencv-python-headless Pillow torch torchvision pytest',
    'case7': 'fastapi python-multipart numpy opencv-python-headless Pillow tokenizers uvicorn faiss-cpu python-periphery',
    'case8': 'numpy opencv-python-headless aiohttp aiortc av',
    'case9': 'fastapi httpx pydantic python-dotenv uvicorn mindspore mindnlp numpy tokenizers sherpa-onnx sherpa-onnx-core huggingface-hub safetensors',
}
SHARED = 'decorator absl-py cloudpickle tornado'.split()
CASES = {case: ' '.join([*group.split(), *SHARED]) for case, group in CASES.items()}
IMPORTS = {'opencv-python-headless': 'cv2', 'python-rtmidi': 'rtmidi', 'python-multipart': 'python_multipart',
           'Pillow': 'PIL', 'faiss-cpu': 'faiss', 'python-periphery': 'periphery', 'pyusb': 'usb',
           'python-dotenv': 'dotenv', 'ais-bench': 'ais_bench.infer.interface', 'huggingface-hub': 'huggingface_hub',
           'sherpa-onnx': 'sherpa_onnx', 'sherpa-onnx-core': 'sherpa_onnx', 'absl-py': 'absl'}
VENDOR_VERSIONS = {'mindspore': '2.4.10', 'aclruntime': '0.0.2', 'ais-bench': '0.0.2'}
SYSTEM = {'libportaudio2': 'case3', 'v4l-utils': 'case1/2/4/6/8', 'alsa-utils': 'case3/9',
          'pulseaudio-utils': 'case3/9', 'libsigrok-dev': 'case5', 'gcc': 'case5', 'pkg-config': 'case5',
          'libfftw3-single3': 'case5', 'rtl-sdr': 'case5', 'sigrok-cli': 'case5', 'espeak-ng': 'case9'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repair', action='store_true', help='install missing distributions only')
    parser.add_argument('--candidate', action='store_true', help='audit an isolated ascend-next-* staging environment before migration')
    args = parser.parse_args()
    env_name = os.environ.get('CONDA_DEFAULT_ENV', '')
    expected_env = env_name.startswith('ascend-next-') if args.candidate else env_name == 'ascend'
    if (not expected_env or sys.version_info[:3] != (3, 9, 25)
            or sysconfig.get_config_var('SOABI') != 'cpython-39-aarch64-linux-gnu'
            or site.ENABLE_USER_SITE or os.environ.get('PYTHONNOUSERSITE') != '1'):
        parser.error('activate the board ascend environment, Python 3.9.25/aarch64, PYTHONNOUSERSITE=1')
    rows = {}
    for raw in REQUIREMENTS.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith('#'):
            continue
        if ' @ ' in line:
            name = line.split(' @ ', 1)[0]
            version = VENDOR_VERSIONS[name]
        else:
            name, version = line.split('==', 1)
        rows[name] = (version, line)
    assert set(rows) == {p for group in CASES.values() for p in group.split()}
    results = {}
    missing = []
    for name, (expected, spec) in rows.items():
        try:
            version = metadata.version(name)
        except metadata.PackageNotFoundError:
            version = None
            missing.append(spec)
        results[name] = {'expected': expected, 'version': version}
    if args.repair and missing:
        subprocess.run([sys.executable, '-m', 'pip', 'install', '--only-binary=:all:', '--no-deps', *missing],
                       stdout=sys.stderr, stderr=sys.stderr, check=True)
        for name in results:
            results[name]['version'] = metadata.version(name)
    for name in ['acl', *rows]:
        module = IMPORTS.get(name, name.replace('-', '_'))
        try:
            p = subprocess.run([sys.executable, '-c', 'import importlib,json,sys; m=importlib.import_module(sys.argv[1]); print("ENV_IMPORT_RESULT="+json.dumps({"origin":str(getattr(m,"__file__",None)),"module_version":str(getattr(m,"__version__",None))}))', module],
                               capture_output=True, text=True, timeout=60)
            results.setdefault(name, {}).update(import_ok=p.returncode == 0,
                                                detail=p.stdout.strip() if p.returncode == 0 else p.stderr.strip()[-1500:])
            if p.returncode == 0:
                payload = next((line.split('=', 1)[1] for line in p.stdout.splitlines()
                                if line.startswith('ENV_IMPORT_RESULT=')), None)
                if payload is not None:
                    results[name].update(json.loads(payload))
                else:
                    results[name]['import_ok'] = False
        except subprocess.TimeoutExpired:
            results.setdefault(name, {}).update(import_ok=False, detail='timeout')
    apt = {}
    for package, case in SYSTEM.items():
        p = subprocess.run(['dpkg-query', '-W', '-f=${Status} ${Version}', package], capture_output=True, text=True)
        apt[package] = {'cases': case, 'installed': p.stdout.startswith('install ok installed'), 'detail': p.stdout.strip()}
    check = subprocess.run([sys.executable, '-m', 'pip', 'check'], capture_output=True, text=True)
    # CANN's op-compile-tool metadata lists standard-library modules as distributions.
    # Verify the modules themselves and retain the original pip diagnostic.
    raw_check = (check.stdout + check.stderr).strip()
    standard_library = {'getopt', 'inspect', 'multiprocessing'}
    false_positive = []
    actionable = []
    for line in raw_check.splitlines():
        if line.startswith('op-compile-tool 0.1.0 requires '):
            name = line.split(' requires ', 1)[1].split(',', 1)[0]
            if name in standard_library and importlib.util.find_spec(name) is not None:
                false_positive.append(line)
                continue
        if line != 'No broken requirements found.':
            actionable.append(line)
    distributions = {}
    for dist in metadata.distributions():
        name = (dist.metadata.get('Name') or '').lower().replace('_', '-')
        if name:
            distributions.setdefault(name, set()).add(dist.version)
    duplicates = {name: sorted(versions) for name, versions in distributions.items() if len(versions) > 1}
    report = {'environment': env_name, 'candidate': args.candidate, 'python': sys.version.split()[0], 'abi': sysconfig.get_config_var('SOABI'), 'user_site': site.ENABLE_USER_SITE,
              'cases': {case: {p: results[p] for p in group.split()} for case, group in CASES.items()},
              'acl': results['acl'], 'system': apt, 'pip_check': raw_check,
              'pip_check_standard_library_metadata': false_positive, 'pip_check_actionable': actionable,
              'duplicate_distribution_versions': duplicates}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(bool(actionable) or bool(duplicates) or any(not r.get('import_ok') or (r.get('expected') and r.get('expected') != r.get('version'))
                                           for r in results.values()) or any(not p['installed'] for p in apt.values()))


if __name__ == '__main__':
    raise SystemExit(main())
