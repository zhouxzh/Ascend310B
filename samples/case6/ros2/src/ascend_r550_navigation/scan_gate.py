"""Subsample exploration SLAM only. Never filter obstacle observations."""
import math


class ScanGate:
    def __init__(self, interval=.17):
        self.interval = interval
        self.previous = None
        self.sent = None

    def accept(self, pose, initialized, stamp):
        # Humble stamps map -> odom with the last scan even while parked.
        if self.previous is not None and initialized and stamp-self.sent < self.interval:
            diff = math.remainder(pose[2]-self.previous[2],2*math.pi)
            if math.dist(pose[:2],self.previous[:2]) < .03 and abs(diff) < .08:
                return False
        self.previous = tuple(pose)
        self.sent = stamp
        return True
