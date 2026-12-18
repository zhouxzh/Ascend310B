"""Summarize explicitly selected independent heading trials from board reports."""
import argparse
import hashlib
import json
from pathlib import Path
from statistics import mean

from chassis.r550_ground import ROOT, check


def trial(folder):
    raw = (folder/'summary.json').read_bytes()
    summary = json.loads(raw)
    data = json.loads((folder/'trace.json').read_text())
    target = summary['target']
    check(target in (90, 180) and summary['profile'] == data['profile'], 'heading report')
    check(not data['advance'] and not data['already'], 'not an independent trial')
    scans = [json.loads(p.read_text()) for p in sorted(folder.glob('front-*.json'))]
    angles = [r['deg'] for r in scans if r['usable']]
    direction = 'right' if summary['action'].startswith('right') else 'left'
    sign = -1 if direction == 'right' else 1
    error = sign*summary['gyro_deg']-target
    valid = (data['heading'][-1][6] == 'stop' and
             not summary['fault'] and summary['stationary'] and
             summary['max_gap'] <= .15 and summary['scan_gap'] <= .35 and
             not summary['rejects'])
    return dict(run=folder.name, direction=direction, profile=data['profile'], target=target, error=error,
                yaw=summary['gyro_deg'], tail=summary['gyro_tail'], laser=angles,
                finish=data['heading'][-1][6], valid=valid,
                in_band=valid and abs(error) < 5,
                corroborated=bool(angles) and all(abs(sign*a-target) < 5 for a in angles),
                sha256=hashlib.sha256(raw).hexdigest())


def group(rows):
    check(len({row['run'] for row in rows}) == len(rows), 'duplicate run')
    check(len({(row['direction'], row['target'], row['profile']) for row in rows}) == 1, 'mixed target or profile')
    return dict(count=len(rows), mean_abs=mean(abs(r['error']) for r in rows),
                max_abs=max(abs(r['error']) for r in rows),
                imu_pass=len(rows) >= 3 and all(r['in_band'] for r in rows),
                laser_confirmed=all(r['corroborated'] for r in rows))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('runs', nargs='+')
    paths = [(ROOT / name).resolve(strict=True) for name in parser.parse_args().runs]
    check(all(p.parent == ROOT for p in paths), 'invalid report directory')
    results = [trial(Path(p)) for p in paths]
    print(json.dumps(dict(trials=results, stats=group(results)), allow_nan=False))
