"""Bounded IMU loop. Inputs are signed relative to the requested turn."""
import math


class Heading:
    def __init__(self, target, *, right=False, adaptive=False):
        if target not in (90, 180) and not (right and target == 40):
            raise ValueError('expected 90, 180 or supervised right 40')
        self.target = target
        self.version = 'staged-8' if target == 90 else 'staged-3'
        self.right_short = right and target == 90
        if self.right_short:
            self.version = 'right-90-v1'
        if target == 40:
            self.version = 'right-40-experimental'
        self.adaptive = adaptive and target == 90
        if self.adaptive:
            self.version += '-rebound-1'
        self.entry_peak = 0.
        self.stopped = False
        self.filtered = 0.
        self.previous = None
        self.history = []
        self.command = .4
        self.progress = None

    def update(self, stamp, angle, rate):
        """angle in degrees, bias-corrected gyro and output in rad/s."""
        if self.stopped:
            return 0.
        if not all(map(math.isfinite, (stamp, angle, rate))) or not -.25 < rate < 1.65:
            self.stopped = True
            raise ValueError('invalid IMU feedback')
        if self.previous is not None:
            dt = stamp - self.previous
            if not 0 < dt <= .15:
                self.stopped = True
                raise ValueError('IMU sequence gap')
            self.filtered += (1-math.exp(-dt/.10))*(rate-self.filtered)
        self.previous = stamp
        remaining = self.target-angle
        # Keep startup torque, then lower the command before the stored
        # mechanical and controller response can carry the chassis past target.
        slowdown = {40: 30, 90: 28, 180: 36}[self.target]
        if remaining > slowdown:
            self.entry_peak = max(self.entry_peak, rate)
            stage, speed = 'cruise', .4
        elif remaining > (17 if self.target == 90 else 16):
            stage, speed = 'slow', .31
        else:
            stage, speed = 'approach', .29 if self.target in (40, 90) else .23
        if remaining <= slowdown:
            # Feedback damps fast entries and reduces stalling under floor load.
            speed += max(-.045, min(.075, .48*(speed-self.filtered)))
            speed = round(speed, 3)
            if self.progress is None or angle >= self.progress[1] + .4:
                self.progress = (stamp, angle)
            elif stamp-self.progress[0] >= .40:
                self.stopped = True
                self.history.append([stamp, angle, rate, self.filtered, remaining, 0., 'stall', 0.])
                return 0.
        estimate = max(0., .65*rate+.35*self.filtered)
        # Never keep requesting torque to close a small residual at rest.
        lead = min(13., max(3., 1.8 + math.degrees(estimate)*.33))
        if self.target == 90:
            # In the short-turn logs, faster starts left less run-on.
            # Freeze the peak at the first slowdown and bound its influence.
            trim = min(6., max(0., (self.entry_peak-.8)*18.))
            lead = min(17., 11.5 + math.degrees(estimate)*.21) - trim
            lead = max(6., lead)
            if self.right_short:
                # Observed 9.24-9.98 degrees after zero on the mirrored trials.
                lead = min(12., max(8., 10. + 6.*(estimate-.4)))
        if self.target == 40:
            lead = min(20., max(10., 6. + math.degrees(estimate)*.28))
        if self.adaptive:
            # Never raise the velocity setpoint during final deceleration.
            speed = min(speed,self.command)
            # 142650: 34 deg after zero at 0.792 rad/s, peaking ~0.18 s
            # later. Use that equivalent coast time only on a rising edge,
            # never subtract the cruise-peak trim from this prediction.
            if len(self.history)>=2:
                t0,_,w0 = self.history[-2][:3]
                w1 = self.history[-1][2]
                if rate>w1>w0 and rate>=.30 and rate-w0>=.08:
                    accel = (rate-w0)/(stamp-t0)
                    # The overshoot trace rose by 0.17 rad/s in 0.18 s.
                    # Exclude the gentler rise in the 213336 left-turn log.
                    if accel>=.17/.18:
                        projected = rate + min(.17, .18*accel)
                        # 151338: right turn coasted 50.81 deg at .784 rad/s.
                        # Do not wait for the old 28 deg slowdown boundary.
                        coast, reference = (50.81,.784) if self.right_short else (34.,.792)
                        lead = max(lead,coast*min(1.,projected/reference))
        if remaining <= lead:
            self.stopped = True
            stage, speed = 'stop', 0.
        self.command = speed
        self.history.append([stamp, angle, rate, self.filtered, remaining, lead, stage, self.command])
        return self.command
