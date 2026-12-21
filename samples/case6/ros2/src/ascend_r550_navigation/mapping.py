"""Bounded forward goal selection and Nav2 map export."""
import math
import numpy as np


def next_command(pending):
    """A terminal zero supersedes the entire batch. Never replay a backlog."""
    if pending[-1][2:] == [0., 0.]:
        return None
    if len(pending) != 1:
        raise RuntimeError('queued command')
    _, _, vx, wz = pending[0]
    if not (0. < vx <= .10 and abs(wz) < .08):
        raise RuntimeError('not a straight command')
    return vx


def cell(grid, x, y):
    info = grid.info
    origin = info.origin.position
    col = math.floor((x-origin.x)/info.resolution)
    row = math.floor((y-origin.y)/info.resolution)
    if 0 <= col < info.width and 0 <= row < info.height:
        return grid.data[row*info.width+col]
    return -1


def known_forward_corridor(grid, x, y, yaw):
    """Check the front swept strip against measured free occupancy cells."""
    stride = min(.025, grid.info.resolution / 2.)
    distances = np.linspace(.292, .452, math.ceil(.16 / stride)+1)
    sides = np.linspace(-.155, .155, math.ceil(.31 / stride)+1)
    c, s = math.cos(yaw), math.sin(yaw)
    return all(0 <= cell(grid, x+c*d-s*l, y+s*d+c*l) <= 19
               for d in distances for l in sides)


def choose(grid, costs, x, y, yaw, clearance):
    """Only select a mapped endpoint with a clear inflated approach."""
    c, s = math.cos(yaw), math.sin(yaw)
    for distance in (.25, .20, .15):
        if clearance < max(.95, distance+.75):
            continue
        if cell(grid, x+c*distance, y+s*distance) != 0:
            continue
        if all(0 <= cell(costs, x+c*d-s*l, y+s*d+c*l) < 99
               for d in np.linspace(0, distance, 26) for l in (-.03,0.,.03)):
            return distance
    raise RuntimeError('no safe mapped forward goal')


def save_grid(grid, folder, name):
    info = grid.info
    a = np.array(grid.data).reshape(info.height,info.width)
    pixels = np.full(a.shape,205,dtype=np.uint8)
    pixels[(a>=0)&(a<=19)] = 254
    pixels[a>=65] = 0
    origin = info.origin
    yaw = 2*math.atan2(origin.orientation.z, origin.orientation.w)
    header = f'P5\n{info.width} {info.height}\n255\n'.encode()
    (folder/(name+'.pgm')).write_bytes(header+pixels[::-1].tobytes())
    (folder/(name+'.yaml')).write_text(
        f'image: {name}.pgm\nmode: trinary\nresolution: {info.resolution}\n'
        f'origin: [{origin.position.x}, {origin.position.y}, {yaw}]\n'
        'negate: 0\noccupied_thresh: 0.65\nfree_thresh: 0.196\n')
    return dict(name=name, width=info.width, height=info.height,
                known=int(np.count_nonzero(pixels!=205)), free=int(np.count_nonzero(pixels==254)),
                occupied=int(np.count_nonzero(pixels==0)), resolution=info.resolution)


def merge_occupied_grid(base, projection):
    """Add height-filtered voxels to the SLAM grid without clearing SLAM cells."""
    if base.header.frame_id != projection.header.frame_id:
        raise ValueError('SLAM and OctoMap grid frames differ')
    for grid in (base, projection):
        info = grid.info
        q = info.origin.orientation
        if (info.resolution <= 0 or info.width * info.height != len(grid.data)
                or abs(q.x) + abs(q.y) + abs(q.z) > 1e-6 or abs(abs(q.w) - 1) > 1e-6):
            raise ValueError('expected axis-aligned occupancy grid with valid geometry')

    target = base.info
    source = projection.info
    fused = np.asarray(base.data, dtype=np.int8).reshape(target.height, target.width).copy()
    occupied_y, occupied_x = np.nonzero(np.asarray(projection.data).reshape(source.height, source.width) == 100)
    # A voxel projects as an area; mark all overlapping target cells even when
    # the SLAM and OctoMap resolutions or origins differ.
    x = (source.origin.position.x + occupied_x*source.resolution - target.origin.position.x)/target.resolution
    y = (source.origin.position.y + occupied_y*source.resolution - target.origin.position.y)/target.resolution
    size = source.resolution/target.resolution
    x0 = np.clip(np.floor(x + 1e-8).astype(int), 0, target.width)
    x1 = np.clip(np.ceil(x + size - 1e-8).astype(int), 0, target.width)
    y0 = np.clip(np.floor(y + 1e-8).astype(int), 0, target.height)
    y1 = np.clip(np.ceil(y + size - 1e-8).astype(int), 0, target.height)
    for left, right, bottom, top in zip(x0, x1, y0, y1):
        fused[bottom:top, left:right] = 100
    return fused.ravel().tolist()


def bounded_grid(grid, center_x, center_y, radius):
    """Virtual exploration boundary, leaving the measured map unchanged."""
    info = grid.info
    columns = info.origin.position.x + (np.arange(info.width)+.5)*info.resolution
    rows = info.origin.position.y + (np.arange(info.height)+.5)*info.resolution
    outside = (columns[None,:]-center_x)**2 + (rows[:,None]-center_y)**2 > radius**2
    data = np.asarray(grid.data,dtype=np.int8).reshape(info.height,info.width).copy()
    data[outside] = 100
    return data.ravel().tolist()


def bounded_strip(grid, center_x, center_y, yaw, rear_distance, front_distance, radius=None):
    """Mark wall-parallel limits and an optional local radius as occupied."""
    info = grid.info
    columns = info.origin.position.x + (np.arange(info.width)+.5)*info.resolution - center_x
    rows = info.origin.position.y + (np.arange(info.height)+.5)*info.resolution - center_y
    forward = np.cos(yaw)*columns[None,:] + np.sin(yaw)*rows[:,None]
    data = np.asarray(grid.data,dtype=np.int8).reshape(info.height,info.width).copy()
    outside = (forward < -rear_distance) | (forward > front_distance)
    if radius is not None:
        outside |= columns[None,:]**2+rows[:,None]**2 > radius**2
    data[outside] = 100
    return data.ravel().tolist()


def strip_viewpoints(grid, center_x, center_y, yaw, front_distance, quick=False):
    """Select camera viewpoints only from observed free cells in the strip."""
    info = grid.info
    data = np.asarray(grid.data).reshape(info.height,info.width)
    margin = max(1,int(np.ceil(.25/info.resolution)))
    blocked = np.pad((data < 0)|(data > 20),margin,constant_values=True)
    integral = np.pad(blocked.astype(np.int32),((1,0),(1,0))).cumsum(0).cumsum(1)
    window = 2*margin+1
    safe = integral[window:,window:]-integral[:-window,window:]-integral[window:,:-window]+integral[:-window,:-window] == 0
    rows, cols = np.nonzero(safe)
    xy = np.column_stack((info.origin.position.x+(cols+.5)*info.resolution,
                          info.origin.position.y+(rows+.5)*info.resolution))
    if not len(xy):
        return []
    origin = np.array([center_x,center_y])
    c,s = np.cos(yaw),np.sin(yaw)
    rotation = np.array([[c,-s],[s,c]])
    local = (xy-origin)@rotation
    targets = ([(min(.9,front_distance*.4),.8),(min(1.45,front_distance*.65),-.75)] if quick else
               [(min(.8,front_distance*.4),.8),(front_distance*.75,0.),(min(.8,front_distance*.4),-.8)])
    selected = []
    for target in targets:
        distance = np.linalg.norm(local-target,axis=1)
        index = int(distance.argmin())
        if distance[index]<=.55 and np.linalg.norm(xy[index]-origin)>.55 and all(np.linalg.norm(xy[index]-p)>.55 for p in selected):
            selected.append(xy[index])
    return [tuple(p) for p in selected]


def merge_depth_projection(base, projection, translation, yaw):
    """Resample odometry-frame depth evidence onto the map grid.

    Return an axis-aligned union. The graph-optimized SLAM map owns its
    observed cells; odometry-frame history fills only unobserved regions.
    Current obstacle detection remains in the live Nav2 sensor layers.
    """
    a, b = base.info, projection.info
    resolution = a.resolution
    c, s = math.cos(yaw), math.sin(yaw)
    rotation = np.array([[c, -s], [s, c]])
    offset = np.asarray(translation)
    bo = np.array([b.origin.position.x, b.origin.position.y])
    ao = np.array([a.origin.position.x, a.origin.position.y])
    corners = bo + np.array([[0, 0], [b.width*b.resolution, 0],
                             [0, b.height*b.resolution],
                             [b.width*b.resolution, b.height*b.resolution]])
    corners = corners @ rotation.T + offset
    lower = np.floor((np.minimum(ao, corners.min(axis=0))-ao)/resolution + 1e-6).astype(int)
    upper = np.ceil((np.maximum(ao + [a.width*resolution, a.height*resolution],
                                corners.max(axis=0))-ao)/resolution - 1e-6).astype(int)
    origin = ao + lower*resolution
    width, height = upper-lower
    merged = np.full((height, width), -1, dtype=np.int8)
    source = np.asarray(projection.data,dtype=np.int8).reshape(b.height,b.width)
    columns = origin[0]+(np.arange(width)+.5)*resolution-offset[0]
    rows = origin[1]+(np.arange(height)+.5)*resolution-offset[1]
    local_x = (c*columns[None,:]+s*rows[:,None]-bo[0])/b.resolution
    local_y = (-s*columns[None,:]+c*rows[:,None]-bo[1])/b.resolution
    x,y = np.floor(local_x).astype(int),np.floor(local_y).astype(int)
    valid = (x>=0)&(x<b.width)&(y>=0)&(y<b.height)
    merged[valid] = source[y[valid],x[valid]]
    # Preserve occupied evidence at rotated cell boundaries by also checking
    # adjacent source samples. Never turn an occupied cell into free space.
    for dx,dy in ((-.49,-.49),(-.49,.49),(.49,-.49),(.49,.49)):
        sx = np.floor(local_x+(c*dx+s*dy)*resolution/b.resolution).astype(int)
        sy = np.floor(local_y+(-s*dx+c*dy)*resolution/b.resolution).astype(int)
        inside = (sx>=0)&(sx<b.width)&(sy>=0)&(sy<b.height)
        occupied = np.zeros(merged.shape,dtype=bool)
        occupied[inside] = source[sy[inside],sx[inside]]>=65
        merged[occupied] = 100
    x0,y0 = -lower
    target = merged[y0:y0+a.height,x0:x0+a.width]
    primary = np.asarray(base.data,dtype=np.int8).reshape(a.height,a.width)
    observed = primary>=0
    target[observed] = primary[observed]
    return float(origin[0]),float(origin[1]),int(width),int(height),merged.ravel().tolist()


def return_checkpoints(poses, home, spacing=0.8):
    """Sample the traversed route backwards, ending at the most recent home vicinity.

    The samples are navigation goals only; Nav2 plans and checks every leg.
    Each pose has x, y and orientation; the start and exact home are excluded.
    """
    if not poses:
        return []
    last = poses[-1]
    checkpoints = []
    index = len(poses)-2
    while index >= 0:
        pose = poses[index]
        if math.hypot(pose[0]-home[0],pose[1]-home[1]) < spacing/2:
            break
        if math.hypot(pose[0]-last[0],pose[1]-last[1]) >= spacing:
            checkpoints.append(pose)
            last = pose
            # If exploration crossed an earlier portion of its own route,
            # resume that earlier portion rather than retracing the whole loop.
            earlier = next((i for i in range(index)
                            if math.hypot(poses[i][0]-pose[0],poses[i][1]-pose[1]) < spacing/4),None)
            if earlier is not None:
                index = earlier
        index -= 1
    return checkpoints
