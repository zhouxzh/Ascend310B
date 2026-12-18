"""Synthetic paired-feedback checks. No ROS graph or hardware."""
import unittest

from chassis.r550_driver_bench import AXES, analyze, latency_report, serial_timing


def trace(direction):
    x, z = AXES[direction]
    return dict(odom=[[i/20, x*.5 if i < 1200 else 0., z*.5 if i < 1200 else 0.]
                      for i in range(1500)],
                ble_cm_s_pct_gz=[[i/5, 4 if 1 <= i < 303 else 0, 4 if 1 <= i < 303 else 0]
                                 for i in range(375)],
                volts=[[1, 11.2]], ros_commands=[])


class FeedbackTests(unittest.TestCase):
    def test_right_trial(self):
        from diagnostics.r550_onset import analyze as onset
        data = trace('right')
        data.update(reason='elapsed',direction='right',target=-.4,
                    sent=[[55+i/10,0,-.4] for i in range(50)]+[[60+i/20,0,0] for i in range(20)],
                    imu_counts=[[55+i/20,0,0,0] for i in range(380)])
        result = latency_report(data)
        self.assertTrue(result['ok'])
        self.assertEqual(onset(data)['overshoot_pct'],25)
        self.assertAlmostEqual(onset(data)['right']['peak_cm_s'],4.)
        self.assertAlmostEqual(onset(data)['left']['last_second_cm_s'],4.)
        tx = ['tx 55010000000 0 65136','tx 60020000000 0 0']
        self.assertTrue(serial_timing(tx,result)['ok'])
        data['target'] = .4
        self.assertFalse(latency_report(data)['ok'])
        self.assertFalse(serial_timing(tx,dict(result,target=.4))['ok'])

    def test_serial_timing(self):
        events = ['R550_READY','tx 1010000000 0 400','tx 6020000000 0 0']
        result = dict(first_publish=1.,zero_publish=6.)
        self.assertTrue(serial_timing(events,result)['ok'])
        self.assertFalse(serial_timing(events[:-1],result)['ok'])
        events.append('tx 6250000000 0 400')
        self.assertFalse(serial_timing(events,result)['ok'])

    def test_delayed_and_missing_feedback(self):
        data = trace('left')
        data['odom'][1252][2] = .79
        self.assertFalse(analyze(data,0,60,'left')['ok'])
        data = trace('left')
        for row in data['ble_cm_s_pct_gz'][300:318]:
            row[1:3] = [3,3]
        self.assertFalse(analyze(data,0,60,'left')['ok'])
        for row in data['ble_cm_s_pct_gz']:
            row[1:3] = [3,3]
        self.assertEqual(analyze(data,0,60,'left')['failure'],'no paired stop')
        data['ble_cm_s_pct_gz'] = []
        self.assertEqual(analyze(data,0,60,'left')['failure'],'no paired onset')

    def test_paired_trial(self):
        data = trace('left')
        data.update(reason='elapsed',sent=[[55+i/10,0,.4] for i in range(50)]+
                     [[60+i/20,0,0] for i in range(20)],
                    imu_counts=[[55+i/20,0,0,0] for i in range(380)])
        self.assertTrue(latency_report(data)['ok'])
        data['target'] = .5
        self.assertFalse(latency_report(data)['ok'])
        data['target'] = .4
        data['sent'].append([62,0,.4])
        self.assertFalse(latency_report(data)['ok'])
        data['sent'] = []
        self.assertFalse(latency_report(data)['ok'])

    def test_signs(self):
        for direction in AXES:
            data = trace(direction)
            self.assertTrue(analyze(data, 0, 60, direction)['ok'])
            data['odom'][400][1:] = [-value for value in data['odom'][400][1:]]
            self.assertFalse(analyze(data, 0, 60, direction)['ok'])

    def test_missed_wheel_and_restart(self):
        for i in (100, 330):
            data = trace('left')
            data['ble_cm_s_pct_gz'][i][1] = 0 if i == 100 else 3
            self.assertFalse(analyze(data, 0, 60, 'left')['ok'])

    def test_small_tail_recorded(self):
        data = trace('forward')
        data['odom'][1300][1:] = [-.002, .027]
        result = analyze(data, 0, 60, 'forward')
        self.assertTrue(result['ok'])
        self.assertEqual(result['last_odom'], 5)
        self.assertIsNone(result['last_wheel'])
        data['odom'][1300][1] = -.02
        self.assertFalse(analyze(data, 0, 60, 'forward')['ok'])

    def test_feedback_gap(self):
        data = trace('reverse')
        del data['odom'][300:310]
        self.assertFalse(analyze(data, 0, 60, 'reverse')['ok'])
