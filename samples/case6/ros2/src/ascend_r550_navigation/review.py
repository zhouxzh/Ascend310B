"""Offline review of a completed, supervised Nav2 straight run."""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

CASE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(CASE))
from chassis.r550_ground import check, register, signed_word


def review(folder):
    d = json.loads((folder/'report.json').read_text())
    check(d.get('ok') and d.get('stationary') and d['mode']=='forward'
          and d['status']==4, 'unfinished trial')
    s = d['samples']
    tx = [(int(t)*1e-9, signed_word(v), signed_word(w)) for _,t,v,w in
          (line.split() for line in (folder/'driver.log').read_text().splitlines()
           if line.startswith('tx '))]
    check(all(0<=v<=100 and w==0 for _,v,w in tx), 'command bounds')
    first = next(t for t,v,w in tx if v)
    zero = next(t for t,v,w in tx if t>first and not v)
    check(all(not v for t,v,w in tx if t>=zero), 'resumed after zero')
    od = s['odom']
    before = np.load(folder/'before.npz')
    end = np.load(folder/'after.npy')
    x0 = [r[2] for r in od if r[0]<=first][-1]
    xstop = [r[2] for r in od if r[0]<=zero][-1]
    fit = register(before['ranges'],end,before['angles'],[od[-1][2]-x0,0,0])
    return dict(laser=fit, odom_m=od[-1][2]-x0, extra_m=od[-1][2]-xstop,
                last_motion_s=max(r[0] for r in od if abs(r[5])>.005)-zero,
                min_volts=min(r[2] for r in s['v']),
                gaps={k:max(b[0]-a[0] for a,b in zip(s[k],s[k][1:]) if a[0]>=first)
                      for k in ['imu','odom','scan','odom_combined']})


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('run')
    root = CASE/'docs/evidence/8T/driver/nav'
    folder = (root/parser.parse_args().run).resolve(strict=True)
    check(folder.parent==root, 'invalid report directory')
    print(json.dumps(review(folder),allow_nan=False))
