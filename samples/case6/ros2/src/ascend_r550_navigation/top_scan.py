"""Top X10: unchanged XY/yaw, full field of view, no chassis masks."""
import numpy as np


def distances(row, angles, minimum, maximum):
    r = np.asarray(row)
    if (len(r)<200 or len(angles)!=len(r) or angles[-1]-angles[0]<6.25
            or not 0<=minimum<maximum):
        raise RuntimeError('incomplete X10 scan')
    valid = np.isfinite(r)&(r>=minimum)&(r>0)&(r<=maximum)
    if valid.sum()<200:
        raise RuntimeError('insufficient X10 returns')
    x,y = r[valid]*np.cos(angles[valid]),r[valid]*np.sin(angles[valid])
    front = x[(x>0)&(abs(y)<=.30)]
    if len(front)<5:
        raise RuntimeError('no forward reference')
    return float(front.min()),float(np.min(np.hypot(.121+x,y)))


def feedback_window(samples,start,end):
    """Maximum age up to the next callback, including the two window edges."""
    limits = dict(imu=.15,odom=.15,odom_combined=.20,scan=.35)
    peaks = {}
    for key,limit in limits.items():
        rows = []
        for row in reversed(samples[key]):
            if row[0]>end:
                continue
            rows.append(row)
            if row[0]<=start:
                break
        rows.reverse()
        if len(rows)<11 or rows[0][0]>start or any(r[1]<-.05 for r in rows):
            peaks[key] = None
            continue
        peaks[key] = max(b[0]-a[0]+max(0.,a[1]) for a,b in zip(rows,rows[1:]+[[end]]))
    return peaks,all(peaks[k] is not None and peaks[k]<v for k,v in limits.items())
