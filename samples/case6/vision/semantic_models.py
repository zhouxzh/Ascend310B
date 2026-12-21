"""Verified 310B4 teaching model catalog shared by ROS and the ACL worker."""
import hashlib
from pathlib import Path


# These are the exact 8T artifacts evaluated in engineering report 15.
MODELS = {
    'esanet': ('rgbd', 'esanet_sunrgbd_480x640', 96474438, '98882516d455587fd6bf1c73885408474eef680e76d010e7ba13eb59b1ca31d5'),
    'emsanet': ('rgbd', 'emsanet_sunrgbd_480x640', 130595277, 'ca9e61a16fbd9fd764108fcbdb6d5772eddeb8925a58339f3a7bea10e7418bf6'),
    'dfnet': ('rgbd', 'dfnet', 4782157, '58815a1ac3d484f98c27ee413b034125abd443f5c0545107afdbb78427357de3'),
    'fdct': ('rgbd', 'fdct', 4825446, '5c2237b2ba3a6ae94ad7dc61b713e57147594b3c3bf80fa5726d20da1cb3dc99'),
    'drow3': ('radar', 'drow3', 3369459, 'b6e2c639e62ab5ff1b26092744c7183b1949d1a0f431c7f82e546a30fd460c17'),
    'dr-spaam': ('radar', 'dr_spaam', 9257318, '15f7fe517aec8b2640bb7d7260b0ad43a3cc3efb4b697d9706ae2712d9db13f9'),
    'pointnet': ('rgbd', 'pointnet', 7661255, '333406e8789c02d0b3414312d892407a12b182b7407de46226b82867cf9ecb9e'),
    'pointnet2': ('rgbd', 'pointnet2_split_elements', 2648412, '18a58456b8791033a9e72fa7f536791d7f68df3d1d54b72263df9ca7f77b6c1d'),
}


def model_path(case, name):
    _, stem, size, digest = MODELS[name]
    path = Path(case) / 'models' / 'om' / '8T' / (stem + '.om')
    if not path.is_file() or path.stat().st_size != size:
        raise ValueError(f'missing or wrong-sized model: {path}')
    sha = hashlib.sha256()
    with path.open('rb') as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b''):
            sha.update(chunk)
    if sha.hexdigest() != digest:
        raise ValueError(f'SHA-256 mismatch: {path}')
    return path


def validate_sensor(name, sensor, perception_rgbd=False):
    if name and ((MODELS[name][0] == 'rgbd' and sensor == 'lidar' and not perception_rgbd) or
                 (MODELS[name][0] == 'radar' and sensor == 'depth')):
        raise ValueError(f'{name} requires the corresponding physical sensor')
