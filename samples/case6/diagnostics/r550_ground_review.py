"""Offline wheel-axle laser registration. Never opens a ROS or serial interface."""
import argparse
import json
import math

import numpy as np
from scipy.spatial import cKDTree

from chassis.r550_ground import ROOT, points, register, check


def coarse(a, b, angles, right=False):
    def clean(r):
        p = points(np.median(r, axis=0), angles)
        return p[(np.linalg.norm(p, axis=1) > .54) & (np.linalg.norm(p, axis=1) < 6)]
    ref, src = clean(a), clean(b)[::3]
    check(min(len(ref), len(src)) > 60, 'insufficient returns')
    tree = cKDTree(ref)

    def cost(deg):
        theta = math.radians(deg)
        c, s = math.cos(theta), math.sin(theta)
        d, _ = tree.query(src @ np.array([[c, s], [-s, c]]))
        return np.minimum(d, .12).mean()
    return min(range(-99, 16, 2) if right else range(-15, 101, 2), key=cost)


def brake_projection(folder):
    """Apparent run-on at ROS scan arrival, conditional on the same flat front target."""
    raw = np.load(folder/'scan.npz')
    angles, scans, times = raw['angles'], raw['ranges'], raw['times'][:, 0]
    tx = [(int(t)*1e-9, int(v), int(w)) for _, t, v, w in
          (row.split() for row in (folder/'driver.log').read_text().splitlines()
           if row.startswith('tx '))]
    start = next(t for t, v, w in tx if v and not w)
    stop = next(t for t, v, w in tx if t > start and not (v or w))
    x, y = scans*np.cos(angles), scans*np.sin(angles)
    result = []
    for lo, hi in [(-.09, -.01), (-.04, .04), (-.15, -.05)]:
        mask = (y >= lo) & (y < hi) & (x > .3) & (x < 2.)
        trace = np.array([np.median(values[k]) if k.sum() > 2 else np.nan
                          for values, k in zip(x, mask)])
        end = np.nanmedian(trace[-15:])
        result.append(dict(band=[lo, hi], travel=np.nanmedian(trace[times < start])-end,
                           brake=np.interp(stop, times, trace)-end))
    return result


def review(folder, count, front=False):
    raw = np.load(folder/'scan.npz')
    data = json.loads((folder/'trace.json').read_text())
    angles, scans, times = raw['angles'], raw['ranges'], raw['times'][:, 0]
    if front:
        # Exclude the side supports and rear shadow. Avoid combining beams
        # from separate rotations into a synthetic scan while the base turns.
        keep = abs(angles) < math.radians(78)
        scans, angles = scans[:, keep], angles[keep]
    # Use body motion to identify the time window only, not the angular seed.
    active = [t for t, _, g in data['imu'] if t >= data['start'] and abs(g-data['bias']) > .035]
    check(len(active) >= 4, 'insufficient angular motion')
    check(count == 1 or (active[-1]-active[0])/count >= .25, 'overlapping scan windows')
    samples = [scans[:9]]
    for t in np.linspace(active[0], active[-1], count+1)[1:-1]:
        i = np.argmin(abs(times-t))
        samples.append(scans[i:i+1] if front else scans[i-1:i+2])
    samples.append(scans[-9:])
    fits = []
    for a, b in zip(samples, samples[1:]):
        seed = coarse(a, b, angles, data['action'].startswith('right'))
        fit = register(a, b, angles, [0, 0, math.radians(seed)])
        fits.append(dict(seed=seed, **fit))
    return dict(count=count, front=front, deg=sum(f['deg'] for f in fits),
                usable=all(f['usable'] for f in fits), segments=fits)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('run')
    parser.add_argument('--front', action='store_true')
    parser.add_argument('segments', type=int, nargs='*')
    args = parser.parse_args()
    folder = (ROOT / args.run).resolve(strict=True)
    check(folder.parent == ROOT, 'invalid report directory')
    if not args.segments:
        result = json.dumps(brake_projection(folder), allow_nan=False)
        print(result)
        if not (folder/'projection.json').exists():
            (folder/'projection.json').write_text(result)
    for n in args.segments:
        check(1 <= n <= 18, 'invalid segment count')
        result = review(folder, n, args.front)
        print(n, round(result['deg'], 3), result['usable'],
              [(f['seed'], round(f['deg'], 2), round(f['median_m'], 3), f['usable'])
               for f in result['segments']], flush=True)
        path = folder / (f'front-{n}.json' if args.front else f'laser-{n}.json')
        if not path.exists():
            path.write_text(json.dumps(result, allow_nan=False))
