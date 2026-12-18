"""Use explore_lite frontiers and Nav2 paths with the guarded R550 executor."""
import math
import copy
import numpy as np
from pathlib import Path

from chassis.r550_ground import check
from frontiers import STEP, TURN_CLEARANCE_M, forward_clear
from mapping import save_grid
from echo_model import ANGLES, filtered_scan, load_profile


def approach_point(grid,pose,xy):
    """Pick a known observation cell on the robot side of a frontier."""
    info = grid.info
    res = info.resolution
    origin = info.origin.position
    length = math.dist(pose[:2],xy)
    if length<=TURN_CLEARANCE_M:
        return xy
    data = np.asarray(grid.data).reshape(info.height,info.width)
    r = math.ceil(TURN_CLEARANCE_M/res)
    y,x = np.ogrid[-r:r+1,-r:r+1]
    disk = x*x+y*y <= (TURN_CLEARANCE_M/res)**2
    # Move the goal inward only. Nav2 still computes and validates the
    # entire route, including obstacles between the robot and this cell.
    for d in np.arange(0.,length-TURN_CLEARANCE_M,res):
        u,v = (a+(b-a)*d/length for a,b in zip(xy,pose))
        i,j = math.floor((u-origin.x)/res),math.floor((v-origin.y)/res)
        if not (r<=i<info.width-r and r<=j<info.height-r):
            continue
        cells = data[j-r:j+r+1,i-r:i+r+1][disk]
        if np.all((cells>=0)&(cells<99)):
            return [float(u),float(v)]
    return xy


def footprint_evidence(p,pose,record):
    grid = p.last['map']
    conflicts = []
    if forward_clear(grid,pose,True,conflicts=conflicts):
        return True
    record['conflicts'] = conflicts
    rows = np.asarray(p.raw_scans[-9:])
    np.save(Path(p.folder)/'footprint_scans.npy',rows)
    # Attribute current returns without changing map values or raw scan guards.
    origin = grid.info.origin.position
    bins = load_profile()
    x,y,yaw = pose
    for n in range(1,len(rows)+1):
        ranges = rows[n-1] if p.top else filtered_scan(rows[:n],ANGLES,bins)[0]
        i = np.flatnonzero(np.isfinite(ranges)&(ranges>.15)&(ranges<1.5))
        col = np.floor((x+.121*math.cos(yaw)+ranges[i]*np.cos(yaw+ANGLES[i])-origin.x)/grid.info.resolution)
        row = np.floor((y+.121*math.sin(yaw)+ranges[i]*np.sin(yaw+ANGLES[i])-origin.y)/grid.info.resolution)
        for cell in conflicts:
            if 'col' in cell:
                for beam in i[(col==cell['col'])&(row==cell['row'])]:
                    hits = cell.setdefault('beams',{})
                    hits[int(beam)] = hits.get(int(beam),0)+1
    print('blocked footprint',conflicts[:4],flush=True)
    return False


def next_axis(path, pose, origin, radius):
    """Quantize the initial path tangent, never drive a diagonal as a curve."""
    x, y, yaw = pose
    check(len(path) >= 2 and all(math.isfinite(v) for point in path for v in point),
          'invalid room path')
    check(math.dist(path[0], (x, y)) < .04, 'path start moved')
    check(all(math.dist(a,b) < .10 for a,b in zip(path,path[1:])), 'discontinuous path')
    look = next((pt for pt in path if math.dist(pt,(x,y)) >= STEP),path[-1])
    dx, dy = look[0]-x, look[1]-y
    check(math.hypot(dx,dy) >= STEP-.065, 'path too short')
    c,s = math.cos(yaw),math.sin(yaw)
    along, side = dx*c+dy*s, dy*c-dx*s
    turn = along < abs(side)
    end = (x,y) if turn else (x+c*STEP,y+s*STEP)
    check(math.dist(origin,end)+TURN_CLEARANCE_M <= radius,'room boundary')
    if turn:
        return 'left' if side>=0 else 'right'
    return 'forward'


class Room:
    def __init__(self,p):
        from explore_lite_msgs.msg import ExploreStatus
        from nav2_msgs.action import NavigateToPose
        from rclpy.action import ActionServer, CancelResponse
        from rclpy.task import Future

        self.p = p
        self.root = Path(p.folder)
        self.status = ''
        self.pending = []
        self.current = None
        self.attempts = p.report['room_plans'] = []
        self.status_topic = '/case6_room/explore/status'
        self.sub = p.n.create_subscription(ExploreStatus,self.status_topic,
                                           lambda m:setattr(self,'status',m.status),p.qmap)

        async def navigation(handle):
            result = Future()
            self.pending.append((handle,result))
            arrived = await result
            if handle.is_cancel_requested:
                handle.canceled()
            elif arrived:
                handle.succeed()
            else:
                handle.abort()
            return NavigateToPose.Result()

        self.server = ActionServer(p.n,NavigateToPose,'/case6_room/navigate_to_pose',
                                   navigation,cancel_callback=lambda _:CancelResponse.ACCEPT)

    def __enter__(self):
        # DDS endpoint creation can block callbacks. Refill the stationary
        # window on the read-only driver before the first freshness check.
        start = self.p.now()
        self.p.spin(5.,lambda: self.ended() or all(
            len(self.p.samples[key])>=40 and self.p.samples[key][-40][0]>start
            and self.p.samples[key][-40][0]-self.p.samples[key][-40][1]>start
            for key in ('odom','imu')))
        return self

    def __exit__(self,*exc):
        try:
            self.retire(False)
            for _,future in self.pending:
                future.set_result(False)
            self.p.spin(.15)
            self.p.report['explorer_status'] = self.status
            self.p.report['final_map'] = save_grid(self.p.last['map'],self.root,'final')
        finally:
            self.server.destroy()
            self.p.n.destroy_subscription(self.sub)

    def retire(self,arrived):
        if self.current:
            self.current[1].set_result(arrived)
            self.current = None

    def ended(self):
        return self.status in ('exploration_complete','exploration_paused') or (self.root/'STOP').exists()

    def guard(self):
        check(self.current and not self.current[0].is_cancel_requested and not self.ended()
              and self.status in ('exploration_started','exploration_in_progress')
              and self.p.n.count_publishers(self.status_topic)==1, 'room stopped or explorer lost')

    def plan(self,pose,origin,radius,tracking=False):
        p = self.p
        while True:
            p.spin(18.,lambda: self.ended() or (self.status and bool(self.pending or self.current)))
            if self.ended() or not (self.pending or self.current):
                p.report['termination'] = ('operator stop' if (self.root/'STOP').exists()
                    else self.status if self.ended() else 'no frontier received')
                return None
            while self.pending:
                self.retire(False)
                self.current = self.pending.pop(0)
            self.guard()
            target = self.current[0].request.pose
            xy = [target.pose.position.x,target.pose.position.y]
            check(target.header.frame_id=='map' and all(map(math.isfinite,xy)), 'bad goal')
            record = dict(target=xy)
            self.attempts.append(record)
            if math.dist(pose[:2],xy) <= .07:
                record['arrived'] = True
                self.retire(True)
                continue
            request = p.ComputePathToPose.Goal()
            request.goal = copy.deepcopy(target)
            if tracking:
                grid = p.last['global_costmap/costmap']
                check(grid.header.frame_id=='map','unexpected global costmap frame')
                xy = approach_point(grid,pose,xy)
                record['approach'] = xy
                request.goal.pose.position.x,request.goal.pose.position.y = xy
            request.goal.header.stamp = p.n.get_clock().now().to_msg()
            request.planner_id = 'GridBased'
            goal = p.action(p.ComputePathToPose,'compute_path_to_pose',request)
            response = p.wait(goal.get_result_async(),10.)
            self.guard()
            if self.pending:
                record['superseded'] = True
                continue
            path = response.result.path
            coords = [[pt.pose.position.x,pt.pose.position.y] for pt in path.poses]
            record.update(status=response.status,path=coords)
            if (response.status!=4 or path.header.frame_id!='map' or len(coords)<2
                    or math.dist(coords[-1],xy)>.35 or math.dist(coords[-1],pose[:2])<(.07 if tracking else STEP-.065)):
                self.retire(False)
                continue
            if tracking:
                from tracking import validate_path
                validate_path(coords,pose,origin,radius)
                return path
            axis = next_axis(coords,pose,origin,radius)
            if axis=='forward' and not footprint_evidence(p,pose,record):
                p.report['termination'] = 'room footprint blocked'
                return None
            return dict(action=axis,viewpoint=xy,plan=len(self.attempts)-1)
