"""Receding-horizon frontier search on a 22 cm, four-heading lattice."""
from collections import deque
import math
import numpy as np

STEP = .22
RADIUS = .25
# Distance from the drive axle midpoint, independent of the Nav2 footprint.
# Supervised R550 Diff only, see docs/06-r550-chassis-driver.md.
# 287 mm inspected body + 40 mm drift budget + 20 mm allowance, rounded up.
TURN_CLEARANCE_M = .35
TURN_DRIFT_M = .04
HALF_PI = math.pi / 2


def wrap(angle):
    return math.atan2(math.sin(angle), math.cos(angle))


def forward_clear(grid, pose, measured_width=False, *, conflicts=None):
    """Check the immediate straight translation in the current axle frame.

    A cell entirely behind the axle recedes throughout this translation.
    Never clear it in the map or apply this exception to a turn/future edge.
    """
    info = grid.info
    res = info.resolution
    o = info.origin.position
    x,y,yaw = pose
    if not .01<=res<=.10 or abs(info.origin.orientation.z)>1e-5:
        raise ValueError('expected an axis-aligned metric map')
    c,s = math.cos(yaw),math.sin(yaw)
    pad = .5*res*(abs(c)+abs(s))
    # Half width plus lateral error, yaw sweep and installation margin.
    half = .120+.045+.287*math.sin(.10)+.020 if measured_width else RADIUS
    span = math.ceil(1.25/res)+1
    i,j = math.floor((x-o.x)/res),math.floor((y-o.y)/res)
    col,row = np.meshgrid(np.arange(i-span,i+span+1),np.arange(j-span,j+span+1))
    dx,dy = o.x+(col+.5)*res-x,o.y+(row+.5)*res-y
    along,side = dx*c+dy*s,abs(dy*c-dx*s)
    def intersects(start,end,width):
        # Separating axes of both rectangles: rotated axle axes and map axes.
        mid = (start+end)/2
        extent = (end-start)/2
        return ((along+pad>=start)&(along-pad<=end)&(side-pad<=width)&
                (abs(dx-mid*c)<=extent*abs(c)+width*abs(s)+res/2+1e-10)&
                (abs(dy-mid*s)<=extent*abs(s)+width*abs(c)+res/2+1e-10))
    corridor = intersects(.12,1.08,.30)
    swept = intersects(0,STEP+.065+.287+.020,half)
    inside = (col>=0)&(row>=0)&(col<info.width)&(row<info.height)
    if np.any(swept&~inside):
        if conflicts is not None:
            conflicts.append(dict(reason='outside map'))
        return False
    a = np.asarray(grid.data).reshape(info.height,info.width)
    z = a[row.clip(0,info.height-1),col.clip(0,info.width-1)]
    # Preserve the original allowance for unknown cells already under
    # the starting footprint. Never apply it to an occupied cell.
    # For boundary cells only the intersection with the swept strip matters.
    # Bound it in both grid and axle frames; either bound can prove inclusion.
    under = ((np.hypot(abs(dx)+res/2,abs(dy)+res/2)<=RADIUS) |
             (np.hypot(np.maximum(0.,along+pad),np.minimum(side+pad,half))<=RADIUS))
    blocked = ((swept|corridor)&(z>0))|(swept&(z<0)&~under)
    if conflicts is not None:
        for k in zip(*np.nonzero(blocked)):
            conflicts.append(dict(col=int(col[k]),row=int(row[k]),value=int(z[k]),
                                  x=float(along[k]),y=float(dy[k]*c-dx[k]*s),
                                  swept=bool(swept[k]),corridor=bool(corridor[k])))
    return not blocked.any()


def select(grid, pose, visits, boundary, radius, max_nodes=900, forward_space=math.inf,
           required_action=None, measured_width=False):
    """Choose a reachable viewpoint, returning only its first primitive.

    Search in the current axle frame. Unknown cells can contribute to sensing
    gain but cannot be traversed. Costmap and live scan checks follow separately.
    """
    info = grid.info
    o = info.origin.position
    res = info.resolution
    if not .01 <= res <= .10 or abs(info.origin.orientation.z) > 1e-5:
        raise ValueError('expected an axis-aligned metric map')
    a = np.array(grid.data).reshape(info.height, info.width)
    x, y, yaw = pose
    c, s = math.cos(yaw), math.sin(yaw)

    def cells(px, py):
        col = np.floor((px-o.x)/res).astype(int)
        row = np.floor((py-o.y)/res).astype(int)
        valid = (row>=0)&(row<info.height)&(col>=0)&(col<info.width)
        return np.where(valid,a[row.clip(0,info.height-1),col.clip(0,info.width-1)],-1)

    # Sample each edge at sub-cell intervals, including the swept footprint.
    offsets = np.arange(-math.ceil(RADIUS/res),math.ceil(RADIUS/res)+1)*res
    xx,yy = np.meshgrid(offsets,offsets)
    disk = np.hypot(xx,yy)<=RADIUS+res*.5
    dx,dy = xx[disk],yy[disk]
    edges = {}

    def clear(src, dst):
        key = (src,dst)
        if key not in edges:
            # A stop must leave room to turn. Avoid routes that would
            # immediately trip the 0.95 m raw scan preflight.
            fx,fy = (dst[0]-src[0])/STEP,(dst[1]-src[1])/STEP
            ahead = np.arange(.12,1.08,res*.7)[:,None]
            side = np.arange(-.30,.31,res*.7)
            if np.any(cells(src[0]+fx*ahead-fy*side,src[1]+fy*ahead+fx*side)>0):
                edges[key] = False
                return False
            t = np.linspace(0,1,math.ceil(STEP/res)+1)[:,None]
            px = src[0]+(dst[0]-src[0])*t+dx
            py = src[1]+(dst[1]-src[1])*t+dy
            z = cells(px,py)
            # The occupied starting footprint may overlap the laser's blind arc.
            edges[key] = bool(np.all((z==0)|((z<0)&(np.hypot(px-x,py-y)<=RADIUS))))
        return edges[key]

    queue = deque([(0,0,0,None)])
    seen = {(0,0)}
    positions = []
    while queue and len(positions)<max_nodes:
        i,j,cost,first = queue.popleft()
        p = (x+STEP*(c*i-s*j),y+STEP*(s*i+c*j))
        positions.append((*p,cost,first))
        for k,(di,dj) in enumerate(((1,0),(0,1),(-1,0),(0,-1))):
            if not cost and not k and not forward_space>=.95:
                continue
            u,v = i+di,j+dj
            q = (x+STEP*(c*u-s*v),y+STEP*(s*u+c*v))
            if (u,v) in seen or math.dist(q,boundary)+RADIUS>radius:
                continue
            if not cost and not k:
                if not forward_clear(grid,pose,measured_width):
                    continue
            elif not clear(p,q):
                continue
            seen.add((u,v))
            queue.append((u,v,cost+1,k if first is None else first))

    # Count unknown bands directly visible beyond free space. Don't score
    # isolated pinholes, rays through walls, or directions just scanned.
    rays = np.linspace(-1.28,1.28,31)[:,None]
    ranges = np.arange(.10,3.5,res*.5)
    best = None
    for px,py,cost,first in positions:
        for k in range(4):
            angle = yaw+k*HALF_PI
            if any(math.hypot(px-vx,py-vy)<.32 and abs(wrap(angle-va))<.65
                   for vx,vy,va in visits):
                continue
            z = cells(px+np.cos(angle+rays)*ranges,py+np.sin(angle+rays)*ranges)
            un = z<0
            visible = np.maximum.accumulate(z>0, axis=1)==0
            useful = ((ranges[:-7]>.28)&un[:,:-7]&un[:,1:-6]&un[:,2:-5]&un[:,3:-4]
                      &un[:,4:-3]&un[:,5:-2]&un[:,6:-1]&un[:,7:]&visible[:,7:]).any(axis=1)
            gain = int(np.count_nonzero(useful))
            if gain<5 or not np.any(useful[:-2]&useful[1:-1]&useful[2:]):
                continue
            direction = k if first is None else first
            action = ('forward','left','left','right')[direction]
            if required_action and action != required_action:
                continue
            if not cost and not k:
                continue
            score = gain/(1+.16*cost+.12*min(direction,4-direction))
            if best is None or score>best['score']:
                best = dict(action=action, viewpoint=[px,py,wrap(angle)], score=score,
                            rays=gain, steps=cost, reachable=len(positions))
    return best


def verify_step(axis, before, after, measured):
    dx,dy = after[0]-before[0],after[1]-before[1]
    yaw = wrap(after[2]-before[2])
    if axis=='forward':
        along = dx*math.cos(before[2])+dy*math.sin(before[2])
        across = dy*math.cos(before[2])-dx*math.sin(before[2])
        return (abs(along-STEP)<.065 and abs(across)<.045 and abs(yaw)<.10
                and abs(measured-along)<.065)
    sign = {'left':1,'right':-1}[axis]
    return (abs(math.degrees(yaw)*sign-90)<5 and abs(measured-90)<5
            and math.hypot(dx,dy)<.08)


def permit(voltage, forward, rotation, axis):
    if not 10.8 < voltage < 12.7:
        raise RuntimeError('voltage')
    if axis=='forward':
        if not forward>=.95:
            raise RuntimeError('insufficient straight clearance')
    elif axis not in ('left','right') or not rotation>TURN_CLEARANCE_M:
        raise RuntimeError('insufficient rotation clearance')
