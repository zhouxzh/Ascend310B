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
