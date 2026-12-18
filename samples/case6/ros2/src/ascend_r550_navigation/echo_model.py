"""R550 X10 polar self-echo model, only for the inspected mounting."""
import json
from pathlib import Path

import numpy as np

ANGLES = -3.1415927410125732 + np.arange(1667)*.0037691574543714523
PROFILE = Path(__file__).with_name('config')/'x10_echo.json'

# Inspected mount, 20261218. Per-ray mm envelopes from both ends of
# 105604-straight and previews 104827/105642. Never fit obstacles online.
LEFT_MM = np.array([
    [490,479,466,450,444,442,441,429,418,385,358,341,331,311,298,285,
     275,268,256,244,238,232,231,228,223,225,241,275,293,307,320,335,
     356,370,393,422,440,454,461,462,463,460,471,474,484,496,499,509],
    [542,521,509,491,486,477,475,473,461,441,425,399,376,354,337,323,
     311,304,292,277,276,269,264,268,274,291,301,317,333,346,372,401,
     435,439,450,485,490,497,507,510,510,509,512,523,530,540,552,562]])
REAR_MM = np.array([[185,170,158,152,151,151,151],[223,209,192,178,166,164,167]])
# Second stationary profile (110112, 110150). Keep the two edge shapes
# separate so an arbitrary cluster cannot bridge both distance bands.
LEFT_EDGE_MM = np.array([
    [377,391,377,358,327,331,311,298,285,275,268,256,244,238,232,220,217],
    [427,425,437,425,365,376,370,354,323,311,304,292,277,276,269,245,248]])


# Only the three intermittent edges verified on the inspected mount.
# Values are mm, measured during 110401 and 110505. The two flanks
# exclude the candidate itself so it cannot supply its own evidence.
EDGE_WINDOWS = (
    (1501,429,489, (1498,1501,453,512), (1503,1506,365,439)),
    (1502,388,445, (1499,1502,429,501), (1503,1506,365,439)),
    (1530,427,469, (1527,1530,352,445), (1531,1534,437,497)),
)


def supported_edges(r, history, mask):
    if len(history)!=9:
        return
    for beam,low,high,left,right in EDGE_WINDOWS:
        current = r[beam]*1000
        if mask[beam] or not low-.01 <= current <= high+10.01:
            continue
        def flank(bounds):
            start,end,near,far = bounds
            mm = history[:,start:end]*1000
            return ((mm>=near-.01)&(mm<=far+.01)).any(axis=1)
        paired = flank(left)&flank(right)
        values = history[:,beam]*1000
        valid = (values>=low-.01)&(values<=high+.01)
        if current>high+.01:
            # With [inf, normal, far], the median selects the farther hit.
            # Only accept a single outward outlier bounded by the measured
            # adjacent surface, with at least three in-band returns.
            flanks = history[-3:,[beam-2,beam-1,beam+1,beam+2]]*1000
            outer = flanks[:,2:] if beam>1519 else flanks[:,:2]
            outer = outer[np.isfinite(outer)&(outer<=high+40)&(outer>=low)]
            if (len(outer)<3 or current>np.median(outer)+10 or
                    valid.sum()<3 or (np.isfinite(values)&~valid).sum()!=1 or
                    not np.isposinf(values[-3:]).any()):
                continue
        # Require an intermittent edge, both neighboring slopes in the
        # same scans, and no nearer return in the current guard window.
        if (paired.sum()>=5 and paired[-3:].sum()>=2 and
                np.isposinf(values).sum()>=2 and (valid&paired).sum()>=2 and
                not np.any(values[-3:]<low-.01)):
            mask[beam] = True


def supported_rear(mm, history, hit):
    # Only farther scatter (up to 10 mm) on the verified rear line.
    # Never extend toward a closer obstacle or beyond the traced rays.
    if len(history)!=9:
        return
    samples = history[:,44:51]*1000
    lo,hi = REAR_MM
    core = (samples>=lo-4)&(samples<=hi+4)
    for k in np.flatnonzero((mm>hi+4)&(mm<=hi+10)):
        neighbors = (abs(np.arange(7)-k)<=3)&(np.arange(7)!=k)
        support = core[:,neighbors].sum(axis=1)>=2
        if (support.sum()>=5 and support[-3:].sum()>=2 and
                core[:,k].sum()>=2 and not (samples[-3:,k]<lo[k]-4).any()):
            hit[k] = True


def inspected_contours(r, history=()):
    mask = np.zeros(r.shape,bool)
    for start,limits in ((1496,LEFT_MM),(44,REAR_MM)):
        sector = slice(start,start+limits.shape[1])
        mm = 1000.*r[sector]
        hit = (mm>=limits[0]-4)&(mm<=limits[1]+4)
        # Both slopes must be present. A single coincident ray is not enough.
        if start==1496:
            # Farther edge scatter measured with the chassis stationary.
            hit |= (mm>limits[1])&(mm<=limits[1]+11)
            edge = mm[7:24]
            variant = (edge>=LEFT_EDGE_MM[0]-4)&(edge<=LEFT_EDGE_MM[1]+4)
            if variant[:2].any() and variant.sum()>=7:
                hit[7:24] |= variant
                hit[6] |= 435<=mm[6]<=441
            supported = hit[:24].sum()>=10 and hit[24:].sum()>=10
        else:
            supported_rear(mm,history,hit)
            supported = hit.sum()>=2 and hit[1:5].any()
        if supported:
            mask[sector] = hit
            if start==1496:
                supported_edges(r,history,mask)
    return mask


def fit(files):
    votes = np.zeros((1667,60),int)
    for path in files:
        with np.load(path) as z:
            if not np.allclose(z['angles'],ANGLES,atol=1e-5,rtol=0):
                raise ValueError('unexpected X10 geometry')
            r = z['ranges']
        frame, beam = np.where((r>.15)&(r<.56))
        cm = np.rint(r[frame,beam]*100).astype(int)
        seen = np.zeros_like(votes)
        for offset in (-1,0,1):
            seen[beam,cm+offset] = 1
        votes += seen
    # Historical inspected sectors restrict the fit. No learning during motion.
    degrees = np.degrees(ANGLES)
    allowed = np.zeros_like(degrees,bool)
    for low,high in [(-181,-150),(-145,-125),(-121,-103),(79,97),
                     (103,117),(124,141),(150,180)]:
        allowed |= (degrees>=low)&(degrees<=high)
    keep = (votes>=3)&allowed[:,None]
    # Independently inspected post edges in axle coordinates.
    cm = np.arange(60)*.01
    radius = np.hypot(.121+cm*np.cos(ANGLES[:,None]),cm*np.sin(ANGLES[:,None]))
    for low,high,near,far in [(117,118.5,.28,.37),(-125,-124,0,.16),(-150,-149,0,.10)]:
        keep |= ((degrees[:,None]>low)&(degrees[:,None]<=high)&
                 (radius>=near)&(radius<=far)&(votes>=3))
    return {str(i):np.flatnonzero(row).tolist() for i,row in enumerate(keep) if row.any()}


def load_profile():
    bins = np.zeros((1667,60),bool)
    for beam,values in json.loads(PROFILE.read_text()).items():
        bins[int(beam),values] = True
    return bins


def inspected_right_wheel(i,d):
    # X10 transmits millimetres via float32. Preserve both measured endpoints
    # after conversion to float64 without admitting the next millimetre.
    return (i==257)&(d>=.160-1e-7)&(d<=.236+1e-7)


def _returns(rows, angles, bins, median):
    if len(rows)<(3 if median else 1) or angles.shape!=ANGLES.shape or not np.allclose(
            angles,ANGLES,atol=1e-5,rtol=0):
        raise RuntimeError('unverified X10 geometry')
    history = np.asarray(rows[-9:])
    if history.ndim!=2 or history.shape[1]!=len(angles):
        raise RuntimeError('unexpected scan length')
    r = np.median(history[-3:],axis=0) if median else history[-1]
    i = np.flatnonzero(np.isfinite(r)&(r>.15)&(r<20))
    if median and len(i)<200:
        raise RuntimeError('insufficient scan')
    d = r[i]
    x,y = .121+d*np.cos(angles[i]),d*np.sin(angles[i])
    if median and np.count_nonzero((x>.121)&(abs(y)<=.30))<5:
        raise RuntimeError('no forward reference')
    cm = np.rint(d*100).astype(int)
    body = (cm<60)&bins[i,np.minimum(cm,59)]
    body |= inspected_contours(r,history)[i]
    # Quantization must not expand the inspected post's axle-radius bounds.
    post = (np.degrees(angles[i])>117)&(np.degrees(angles[i])<=118.5)
    radius = np.hypot(x,y)
    body &= ~post | ((radius>=.28)&(radius<=.37))
    # Exact distance limits for the two separately confirmed wheel returns.
    body |= inspected_right_wheel(i,d) | ((i==1382)&(d>=.16)&(d<=.19))
    # Rear fitting verified around (-.17,-.04) m. Require the edge return
    # to be supported by the fitting's core in the same median scan.
    core = ((i==31)|(i==32))&(d>=.2825)&(d<=.33)
    body |= core
    if core.any():
        body |= (i==33)&(x>=-.185)&(x<=-.18)&(y>=-.039)&(y<=-.036)
    if len(history)==9:
        # Intermittent left bracket verified on the axle line at y=0.22 m.
        intermittent = np.count_nonzero(np.isposinf(history[:,i]),axis=0)>=2
        body |= intermittent&(abs(x)<=.010)&(y>=.205)&(y<=.233)&(i>=1380)&(i<=1383)
        # Intermittent returns at the inspected left post edge and rear shroud.
        # Persistent objects and returns outside the measured bands still stop.
        for beam,low,high in [(1380,.235,.28),(1381,.16,.19),
                              (1383,.285,.315),(1657,.525,.541)]:
            if np.count_nonzero(np.isposinf(history[:,beam]))>=2:
                body |= (i==beam)&(d>=low)&(d<=high)
        # Match calibration bins only for the intermittent left wheel/post seam.
        if np.count_nonzero(np.isposinf(history[:,1382]))>=2:
            body |= (i==1382)&(cm>=20)&(cm<=31)
    return i, radius, body


def filtered_scan(rows, angles, bins):
    # Never turn a blind ray into a free-space observation.
    indices, _, body = _returns(rows, angles, bins, False)
    result = np.array(rows[-1], dtype=np.float32, copy=True)
    result[indices[body]] = np.nan
    return result, int(body.sum())


def rotation_gap(rows, angles, bins):
    # Always operate on the raw scan history, never the mapping output.
    _, radius, body = _returns(rows, angles, bins, True)
    if body.all():
        raise RuntimeError('no external reference')
    return float(np.min(radius[~body]))


if __name__=='__main__':
    import sys
    paths = sorted(Path(sys.argv[1]).glob('*/scan.npz'))
    if len(paths)<3:
        raise SystemExit('insufficient calibration sessions')
    print(json.dumps(fit(paths),separators=(',',':')))
