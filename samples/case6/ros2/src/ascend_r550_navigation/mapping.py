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
