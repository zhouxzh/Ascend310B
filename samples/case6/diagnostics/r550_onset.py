"""离线比较悬空转向的起步及超调。积分估计不代表实测 PWM。"""
import argparse
import json
from pathlib import Path


def analyze(data):
    sent = data['sent']
    t0, _, rate = next(row for row in sent if row[2])
    end = next(t for t,v,w in sent if t>t0 and not v and not w)
    if not 0 < abs(rate) <= .5 or any(v or w!=rate for t,v,w in sent if t0<=t<end):
        raise ValueError('需要单一恒定目标的悬空转向')
    direction = 1 if rate>0 else -1
    rows = [(t-t0,v,w) for t,v,w in data['odom'] if t0<=t<end]
    if (len(rows)<3 or rows[0][0]>.15 or end-t0-rows[-1][0]>.15
            or any(not 0<b[0]-a[0]<.15 for a,b in zip(rows,rows[1:]))):
        raise ValueError('里程计采样不连续')
    peak_t,_,peak = max(rows,key=lambda row:direction*row[2])
    result = dict(rate=rate,peak=peak,peak_s=peak_t,overshoot_pct=100*(peak/rate-1))
    for name,sign in [('left',-1),('right',1)]:
        # Project signed wheel speed onto the commanded direction.
        speed = [direction*(.08*w+sign*v) for t,v,w in rows]
        k = next((i for i in range(len(speed)-2) if min(speed[i:i+3])>.005),None)
        if k is None:
            result[name] = None
            continue
        t = rows[k][0]
        travel = sum(speed[i]*(rows[i+1][0]-rows[i][0]) for i in range(k))
        wheel_peak = max(range(k,len(speed)),key=speed.__getitem__)
        tail = [s for (stamp,_,_),s in zip(rows,speed) if stamp>=end-t0-1.]
        result[name] = dict(onset_s=t,integral_estimate=300*100*(.08*abs(rate)*t-travel),
                            peak_cm_s=100*speed[wheel_peak],peak_s=rows[wheel_peak][0],
                            last_second_cm_s=100*sum(tail)/len(tail))
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reports',type=Path,nargs='+')
    for path in parser.parse_args().reports:
        print(path.parent.name,json.dumps(analyze(json.loads(path.read_text())),allow_nan=False))
