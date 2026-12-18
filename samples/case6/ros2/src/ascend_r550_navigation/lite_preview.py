"""Observe explore_lite targets on a private action, without executing them."""
import math
import os
from pathlib import Path

from nav2_msgs.action import NavigateToPose, ComputePathToPose, FollowPath
from rclpy.action import ActionServer

from chassis.r550_ground import check
from mapping import save_grid


def check_controller(p, path):
    def isolated():
        check(p.mode=='lite-preview' and p.topic!='/nav_candidate' and
              p.n.count_publishers(p.topic)==0 and
              [e.node_name for e in p.n.get_subscriptions_info_by_topic('/nav_candidate')]
              ==[p.n.get_name()], 'controller output not isolated')
    isolated()
    goal = FollowPath.Goal()
    goal.controller_id = 'FollowPath'
    goal.goal_checker_id = 'goal_checker'
    goal.path = path
    handle = p.action(FollowPath,'follow_path',goal)
    done = handle.get_result_async()
    try:
        for _ in range(10):
            p.spin(.1)
            isolated()
            p.ready()
            check(not done.done(),'controller exited early')
    finally:
        cancel_time = p.now()
        cancel = p.wait(handle.cancel_goal_async())
    status = p.wait(done).status
    p.spin(.6)
    isolated()
    p.ready()
    rows = p.samples['cmd']
    moving = [r for r in rows if any(r[2:])]
    zeros = [r for r in rows if r[0]>=cancel_time and not any(r[2:])]
    summary = dict(status=status,cancel_time=cancel_time,count=len(rows),
                   mixed=sum(bool(r[2] and r[3]) for r in rows),
                   zero_delay=zeros[0][0]-cancel_time if zeros else None)
    p.report['controller'] = summary
    print('isolated controller',summary,rows[:1],rows[-1:],flush=True)
    check(cancel.goals_canceling and status==5 and moving and zeros and
          moving[-1][0]<zeros[0][0], 'missing command or cancellation zero')
    check(all(0<=r[2]<=.10001 and abs(r[3])<=.40001 for r in rows),'velocity bounds')
    check(not summary['mixed'],'mixed command incompatible with driver')


def preview(p):
    check(p.mode=='lite-preview','read-only mode required')
    goals = []

    def close_preview(handle):
        # Never report arrival to the explorer during a static test.
        handle.abort()
        return NavigateToPose.Result()

    server = ActionServer(p.n,NavigateToPose,'/case6_preview/navigate_to_pose',
                          close_preview,handle_accepted_callback=goals.append)
    try:
        p.spin(18.,lambda: bool(goals))
        p.ready()
        folder = Path(p.folder)
        p.report['maps'] = [save_grid(p.last['map'],folder,'room000')]
        check(goals,'no explore_lite goal')
        attempts = p.report['frontiers'] = []
        for _ in range(6):
            p.spin(6.,lambda: bool(goals))
            if not goals:
                break
            handle = goals.pop(0)
            target = handle.request.pose
            point = target.pose.position
            check(target.header.frame_id=='map' and math.isfinite(point.x) and
                  math.isfinite(point.y),'invalid frontier')
            xy = [point.x,point.y]
            request = ComputePathToPose.Goal()
            request.planner_id = 'GridBased'
            request.goal = target
            response = p.wait(p.action(ComputePathToPose,'compute_path_to_pose',request).get_result_async(),10.)
            path = [[pose.pose.position.x,pose.pose.position.y] for pose in response.result.path.poses]
            attempts.append(dict(target=xy,status=response.status,poses=len(path)))
            print('explore_lite target',xy,'planner status',response.status,'poses',len(path),flush=True)
            handle.execute()
            p.spin(.25)
            p.ready()
            check(not p.samples['cmd'] and not p.n.count_publishers(p.topic),'unexpected velocity source')
            if response.status==4 and len(path)>1 and math.dist(path[-1],xy)<=.35:
                p.report.update(path=path,endpoint_error=math.dist(path[-1],xy))
                if os.getenv('R550_CHECK_CONTROLLER')=='1':
                    check_controller(p,response.result.path)
                return
        raise RuntimeError('no validated path to frontier')
    finally:
        server.destroy()
