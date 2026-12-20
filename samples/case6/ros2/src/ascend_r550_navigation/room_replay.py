"""Offline, single-session room reconstruction from stationary R550 scan windows."""
import argparse
import json
import math
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np
from scipy.spatial import cKDTree

from mapping import save_grid

ROOT = Path(__file__).resolve().parents[3]/'docs/evidence/8T/driver'
OFFSET = .121


def rot(yaw):
    c, s = math.cos(yaw), math.sin(yaw)
    return np.array([[c,s],[-s,c]])


def transform(xy, pose):
    return xy @ rot(pose[2])+pose[:2]


def cloud(angles, rows):
    r = np.median(rows, axis=0)
    # Do not raytrace missing beams, chassis reflections or rear blind sectors.
    good = (np.abs(angles)<math.radians(102)) & (r>.20) & (r<8.)
    good &= (np.abs(angles)<math.radians(78)) | (r>.50)
    with np.errstate(invalid='ignore'):
        good &= np.sum(np.abs(rows-r)<.05,axis=0)>=5
    return np.column_stack((OFFSET+r[good]*np.cos(angles[good]),r[good]*np.sin(angles[good])))


def align(ref, src, pose):
    tree = cKDTree(ref)
    for _ in range(60):
        q = transform(src,pose)
        dist,idx = tree.query(q)
        use = dist<min(.18,max(.035,np.quantile(dist,.72)))
        if use.sum()<120:
            raise RuntimeError('insufficient overlap')
        a,b = q[use],ref[idx[use]]
        u,v = a.mean(0),b.mean(0)
        m = (a-u).T@(b-v)
        angle = math.atan2(m[0,1]-m[1,0], m.trace())
        shift = (pose[:2]-u)@rot(angle)+v
        next_pose = np.r_[shift,pose[2]+angle]
        if np.linalg.norm(next_pose-pose)<1e-6:
            break
        pose = next_pose
    return pose, float(np.median(dist)), float(np.mean(dist<.05))


def windows():
    for folder in sorted(ROOT.glob('e-stage/20261217-*')):
        if not ('20261217-214253'<=folder.name<'20261217-215000'):
            continue
        if (folder/'summary.json').exists():
            yield from stage(folder)
    yield from nav('215600-forward')
    yield from stage(ROOT/'e-stage/20261217-215837-right40')
    for key in ('215935-forward','220432-mapping/leg1','220605-mapping/leg1','220605-mapping/leg2'):
        yield from nav(key)
    f = ROOT/'e-stage/20261217-220859-static'
    data = np.load(f/'scan.npz')
    yield 'stationary',cloud(data['angles'],data['ranges'][-9:]),[0,0,0]


def nav(name):
    f = ROOT/'nav'/('20261217-'+name)
    before = np.load(f/'before.npz')
    yield name+'-before',cloud(before['angles'],before['ranges']),[0,0,0]
    yield name+'-after',cloud(before['angles'],np.load(f/'after.npy')),[.24,0,0]


def stage(f):
    data = np.load(f/'scan.npz')
    s = json.loads((f/'summary.json').read_text())
    idx = json.loads((f/'trace.json').read_text())['initial_scans']
    yield f.name+'-before',cloud(data['angles'],data['ranges'][idx-9:idx]),[0,0,0]
    yield f.name+'-after',cloud(data['angles'],data['ranges'][-9:]),[
        s['odom_x'],s['odom_y'],math.radians(s['gyro_deg'])]


def reconstruct():
    scans = []
    pose = np.zeros(3)
    for name, src, step in windows():
        guess = np.r_[transform(np.array(step[:2]),pose),pose[2]+step[2]]
        err,overlap = 0.,1.
        if scans:
            ref = np.vstack([pts for _,pts,_ in scans[-8:]])
            # A quarter turn exposes unseen walls. Measure fit only within
            # the part of the scan already in view at the predicted pose.
            prior = cKDTree(ref).query(transform(src,guess))[0]
            shared = src[prior < .18]
            if len(shared)<max(150,.27*len(src)):
                raise RuntimeError('not enough common surface '+name)
            pose,err,overlap = align(ref,shared,guess)
            delta = pose-guess
            print(name, np.round(pose,3),round(err,3),round(overlap,2),flush=True)
            if (overlap<.43 or err>.08 or np.linalg.norm(delta[:2])>.12 or
                    abs(delta[2])>math.radians(8)):
                raise RuntimeError('review alignment '+name)
        scans.append((transform(np.array([OFFSET,0.]),pose),transform(src,pose),
                      dict(name=name,pose=pose.tolist(),median=err,overlap=overlap)))
    return scans


def earlier(scans):
    """Relocalize earlier stationary turns independently against the first station."""
    ref = np.vstack([p for _,p,_ in scans[:7]])
    tree = cKDTree(ref)
    def localize(src):
        def cost(angle):
            d = tree.query(src[::5] @ rot(math.radians(angle)))[0]
            return np.minimum(d,.15).mean()
        a = min(range(-180,180,2),key=cost)
        return align(ref,src,np.array([0.,0.,math.radians(a)]))

    def record(name,src,fit):
        p,err,overlap = fit
        if err>.025 or overlap<.75:
            return False
        scans.append((transform(np.array([OFFSET,0.]),p),transform(src,p),
                      dict(name=name,pose=p.tolist(),median=err,overlap=overlap)))
        return True

    for f in sorted(ROOT.glob('e-stage/20261217-21*')):
        if '210817'<=f.name[9:15]<'214253' and (f/'summary.json').exists():
            name,src,_ = list(stage(f))[-1]
            fit = localize(src)
            if np.linalg.norm(fit[0][:2])<.12:
                record(name,src,fit)

    # Walk backwards through the two earlier translations from a common pose.
    for key in ('210654-straight','210614-brake'):
        before,after = stage(ROOT/'e-stage'/('20261217-'+key))
        name,src,step = after
        step = np.array(step)
        fit = localize(src) if key.startswith('210654') else align(previous,src,p)
        if not record(name,src,fit):
            break
        p = fit[0].copy()
        p[2] -= step[2]
        p[:2] -= step[:2] @ rot(p[2])
        fit = align(scans[-1][1],before[1],p)
        if not record(before[0],before[1],fit):
            break
        previous,p = scans[-1][1],fit[0]


def raster(scans, res=.03):
    all_xy = np.vstack([np.vstack([origin,pts]) for origin,pts,_ in scans])
    low = np.floor(all_xy.min(0)/res)*res-3*res
    w,h = np.ceil((all_xy.max(0)-low)/res).astype(int)+4
    hit = np.zeros((h,w),int)
    free = np.zeros_like(hit)
    for origin,pts,_ in scans:
        rays = pts-origin
        n = int(np.ceil(np.max(np.linalg.norm(rays,axis=1))/res*1.5))
        coords = (origin-low+np.arange(n)[:,None,None]/n*rays)/res
        x,y = coords.astype(int).transpose(2,0,1)
        seen = np.zeros_like(hit,dtype=bool)
        seen[y,x] = True
        x,y = ((pts-low)/res).astype(int).T
        seen[y,x] = False
        hit[y,x] += 1
        free += seen
    cells = np.full_like(hit,-1)
    cells[(free>=2)&(free>3*hit)] = 0
    cells[(hit>=2)&(hit*3>=free)] = 100
    origin = NS(position=NS(x=float(low[0]),y=float(low[1])),orientation=NS(z=0.,w=1.))
    return NS(info=NS(width=int(w),height=int(h),resolution=res,origin=origin),data=cells.ravel())


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('output')
    target = (ROOT/'nav'/parser.parse_args().output).resolve()
    if target.parent != ROOT/'nav':
        raise ValueError('invalid output directory')
    frames = reconstruct()
    earlier(frames)
    grid = raster(frames)
    target.mkdir()
    result = save_grid(grid,target,'room')
    result['frames'] = [r for _,_,r in frames]
    (target/'alignments.json').write_text(json.dumps(result,indent=2))
    print({k:v for k,v in result.items() if k!='frames'})
