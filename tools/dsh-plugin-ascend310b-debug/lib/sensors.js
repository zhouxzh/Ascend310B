/**
 * Fixed, bounded smoke tests for the R550 depth camera and 2D lidar.
 *
 * The regular V4L2 tab cannot see an Orbbec Astra S: it is a vendor USB device
 * rather than a UVC camera. The lidar is a USB CDC serial device, not a board
 * camera either. These helpers therefore use the device-specific stacks that
 * the case 6 handoff already validated:
 *
 * - Astra S: the ARM64 OpenNI2 SDK bundled by the fixed upstream ROS driver.
 *   A short ctypes program opens the depth stream, reads at most 60 frames and
 *   releases the USB device before returning.
 * - M10P: the already-built lslidar driver inside the case 6 lidar workspace.
 *   It runs in an isolated loopback-only ROS domain while a small subscriber
 *   reads `/scan`; the temporary driver is always stopped afterwards. This
 *   path never starts the chassis driver and never sends a motion command.
 *
 * Both tests return evidence, not just a boolean. A report includes what was
 * actually read (frame count, negotiated mode, range statistics, scan beams,
 * angular span) so the UI can separate "device enumerated" from "data arrived".
 *
 * @module dsh-plugin-ascend310b-debug/sensors
 */

import { shellQuote } from './shell.js';

/** Workspace inherited by discovered targets. */
export const SENSOR_WORKDIR = '/home/HwHiAiUser/Ascend310B';

/** Machine-readable result markers used by the remote scripts. */
export const SENSOR_RESULT_MARKER = '__ASC_SENSOR_RESULT__';
export const SENSOR_INVENTORY_MARKER = '__ASC_SENSOR_INVENTORY__';

/** Fixed identity and documented measurable range for the Astra S. */
export const ASTRA_S_USB = Object.freeze({ vendorId: 0x2bc5, productId: 0x0402 });
export const ASTRA_S_RANGE_MM = Object.freeze({ min: 400, max: 2000 });

/** Stable USB serial identity for the lidar; the chassis uses serial 0002. */
export const LIDAR_SERIAL_PATH = '/dev/serial/by-id/usb-WCH.CN_USB_Single_Serial_0001-if00';

/** ROS domain used only for the one-shot lidar smoke test. */
export const LIDAR_TEST_ROS_DOMAIN = 87;

function integerInRange(value, fallback, min, max, label) {
	const number = Number(value ?? fallback);
	if (!Number.isFinite(number) || !Number.isInteger(number) || number < min || number > max) {
		throw new Error(`${label} 必须是 ${min} 到 ${max} 之间的整数。`);
	}
	return number;
}

/**
 * Validate one fixed sensor request and resolve its bounded test options.
 *
 * @param {object} payload - request body.
 * @returns {{sensor: 'depth'|'lidar', action: 'inventory'|'test', options: object}}
 */
export function normalizeSensorRequest(payload = {}) {
	const sensor = String(payload.sensor ?? '');
	if (sensor !== 'depth' && sensor !== 'lidar') throw new Error('sensor 必须是 depth 或 lidar。');
	const action = String(payload.action ?? 'inventory');
	if (action !== 'inventory' && action !== 'test') throw new Error('action 必须是 inventory 或 test。');
	if (sensor === 'depth') {
		const width = integerInRange(payload.width, 640, 1, 1920, 'width');
		if (width !== 640 && width !== 320) throw new Error('Astra S 深度采样的 width 只允许 640 或 320（分别对应 640×480@30、320×240@30）。');
		return {
			sensor,
			action,
			options: {
				width,
				height: width === 640 ? 480 : 240,
				frameCount: integerInRange(payload.frameCount, 20, 5, 60, 'frameCount'),
				fps: 30,
				minMm: ASTRA_S_RANGE_MM.min,
				maxMm: ASTRA_S_RANGE_MM.max
			}
		};
	}
	return {
		sensor,
		action,
		options: {
			frameCount: integerInRange(payload.frameCount, 20, 10, 60, 'frameCount'),
			timeoutSec: integerInRange(payload.timeoutSec, 15, 5, 30, 'timeoutSec')
		}
	};
}

/** Parse one JSON line that follows a fixed marker. */
export function parseSensorMarker(stdout, marker) {
	const lines = String(stdout ?? '').split(/\r?\n/u);
	for (let index = lines.length - 1; index >= 0; index -= 1) {
		const line = lines[index].trim();
		if (!line.startsWith(marker)) continue;
		const body = line.slice(marker.length).trim();
		if (body === '') continue;
		try {
			const value = JSON.parse(body);
			if (value !== null && typeof value === 'object') return value;
		} catch {
			// Keep looking: a later marker may be the complete JSON record.
		}
	}
	return null;
}

/**
 * Build a read-only inventory probe for both sensors.
 *
 * It reads sysfs, `/dev` metadata, process command lines and the documented
 * SDK/ROS paths. It does not open the camera, open the lidar serial port, start
 * ROS or write to the device.
 */
export function buildSensorInventoryScript(workdir = SENSOR_WORKDIR) {
	const python = `
import glob, json, os, pwd, stat, sys
work = os.path.abspath(sys.argv[1])

def read(path):
    try:
        with open(path, 'r', errors='replace') as handle:
            return handle.read().strip()
    except Exception:
        return ''

def file_info(path):
    try:
        info = os.stat(path)
        return {
            'path': path,
            'exists': True,
            'realpath': os.path.realpath(path),
            'mode': oct(info.st_mode & 0o777),
            'owner': pwd.getpwuid(info.st_uid).pw_name,
            'readable': os.access(path, os.R_OK),
            'writable': os.access(path, os.W_OK),
            'isChar': stat.S_ISCHR(info.st_mode)
        }
    except Exception:
        return {'path': path, 'exists': False}

def processes():
    found = []
    for proc in glob.glob('/proc/[0-9]*'):
        try:
            with open(proc + '/cmdline', 'rb') as handle:
                command = handle.read().replace(bytes([0]), b' ').decode('utf-8', 'replace').strip()
        except Exception:
            continue
        if 'lslidar_driver_node' in command or 'astra_camera_node' in command:
            found.append({'pid': int(os.path.basename(proc)), 'cmdline': command[:240]})
    return found

usb = []
for device in glob.glob('/sys/bus/usb/devices/*'):
    if read(device + '/idVendor').lower() != '2bc5' or read(device + '/idProduct').lower() != '0402':
        continue
    bus = read(device + '/busnum')
    number = read(device + '/devnum')
    node = '/dev/bus/usb/%03d/%03d' % (int(bus), int(number)) if bus.isdigit() and number.isdigit() else None
    usb.append({
        'sysfs': device,
        'manual': read(device + '/manufacturer'),
        'product': read(device + '/product'),
        'serial': read(device + '/serial'),
        'speedMbps': read(device + '/speed'),
        'node': file_info(node) if node else None
    })

sdk = os.path.join(work, 'samples', 'case6', 'third_party', 'openni2-astra')
by_id = {}
for entry in sorted(glob.glob('/dev/serial/by-id/*')):
    by_id[os.path.basename(entry)] = os.path.realpath(entry)
lidar_port = '/dev/serial/by-id/usb-WCH.CN_USB_Single_Serial_0001-if00'
lidar_node = os.path.join(work, 'samples', 'case6', 'ros2', 'lidar_ws', 'install', 'lslidar_driver', 'lib', 'lslidar_driver', 'lslidar_driver_node')
lidar_config = os.path.join(work, 'samples', 'case6', 'ros2', 'src', 'ascend_r550_navigation', 'config', 'lidar_m10p_top.yaml')
running = processes()
depth = {
    'usbDevices': usb,
    'sdk': {
        'root': sdk,
        'library': file_info(os.path.join(sdk, 'libOpenNI2.so')),
        'driver': file_info(os.path.join(sdk, 'OpenNI2', 'Drivers', 'liborbbec.so')),
        'ini': file_info(os.path.join(sdk, 'OpenNI.ini'))
    },
    'busyProcesses': [item for item in running if 'astra_camera_node' in item['cmdline']]
}
lidar = {
    'port': lidar_port,
    'portNode': file_info(lidar_port) if os.path.exists(lidar_port) else {'path': lidar_port, 'exists': False},
    'serialById': by_id,
    'links': {
        'wheeltec_lidar': {'path': '/dev/wheeltec_lidar', 'realpath': os.path.realpath('/dev/wheeltec_lidar') if os.path.exists('/dev/wheeltec_lidar') else None},
        'wheeltec_controller': {'path': '/dev/wheeltec_controller', 'realpath': os.path.realpath('/dev/wheeltec_controller') if os.path.exists('/dev/wheeltec_controller') else None}
    },
    'driver': {'path': lidar_node, 'exists': os.path.exists(lidar_node), 'executable': os.access(lidar_node, os.X_OK)},
    'config': {'path': lidar_config, 'exists': os.path.exists(lidar_config)},
    'ros': {'setup': '/opt/ros/humble/setup.bash', 'exists': os.path.exists('/opt/ros/humble/setup.bash')},
    'busyProcesses': [item for item in running if 'lslidar_driver_node' in item['cmdline']]
}
print('${SENSOR_INVENTORY_MARKER}' + json.dumps({'ok': True, 'workdir': work, 'depth': depth, 'lidar': lidar, 'processes': running}, ensure_ascii=False, separators=(',', ':')))
`;
	return `#!/bin/sh\n/usr/bin/python3 - ${shellQuote(workdir)} <<'PY'\n${python}\nPY\n`;
}

/**
 * Build the one-shot Astra S depth smoke test.
 *
 * It opens the vendor USB device through the bundled OpenNI2 SDK, starts only
 * the depth stream (sensor type 3, DEPTH_1_MM = 100), reads a bounded number of
 * distinct frames, computes basic evidence and always releases the device.
 */
export function buildDepthTestScript(options = {}, workdir = SENSOR_WORKDIR) {
	const width = options.width === 320 ? 320 : 640;
	const height = width === 320 ? 240 : 480;
	const frameCount = integerInRange(options.frameCount, 20, 5, 60, 'frameCount');
	const minMm = integerInRange(options.minMm, ASTRA_S_RANGE_MM.min, 1, 60000, 'minMm');
	const maxMm = integerInRange(options.maxMm, ASTRA_S_RANGE_MM.max, minMm, 60000, 'maxMm');
	const sdk = `${workdir}/samples/case6/third_party/openni2-astra`;
	const python = `
import ctypes as c, json, statistics, sys, time

lib_path = sys.argv[1]
width = int(sys.argv[2])
height = int(sys.argv[3])
target = int(sys.argv[4])
fps = int(sys.argv[5])
min_mm = int(sys.argv[6])
max_mm = int(sys.argv[7])
MARKER = '${SENSOR_RESULT_MARKER}'

def text(value):
    if isinstance(value, bytes):
        return value.split(bytes([0]), 1)[0].decode('utf-8', 'replace')
    return str(value)

def main():
    result = {
        'ok': False,
        'sensor': 'depth',
        'device': 'Orbbec Astra S',
        'usb': '2bc5:0402',
        'requested': {'width': width, 'height': height, 'fps': fps, 'frames': target},
        'rangeMm': [min_mm, max_mm],
        'rangeNote': '0.4–2.0 m 是 Astra S 的标称测距范围；超出该范围的深度值只计入有效样本，不用于合格判定。'
    }
    lib = None
    initialized = False
    dev = c.c_void_p()
    stream = c.c_void_p()
    stream_started = False
    released_stream = False
    released_device = False
    shutdown_ok = False
    try:
        I = c.c_int
        P = c.c_void_p
        R = c.byref
        class Device(c.Structure):
            _fields_ = [('uri', c.c_char * 256), ('vendor', c.c_char * 256), ('name', c.c_char * 256), ('vid', c.c_ushort), ('pid', c.c_ushort)]
        class VideoMode(c.Structure):
            _fields_ = [('fmt', I), ('w', I), ('h', I), ('fps', I)]
        class Frame(c.Structure):
            _fields_ = [('size', I), ('data', P), ('sensor', I), ('ts', c.c_uint64), ('index', I), ('w', I), ('h', I),
                        ('fmt', I), ('modeW', I), ('modeH', I), ('modeFps', I), ('crop', I), ('cropX', I), ('cropY', I), ('stride', I)]
        lib = c.CDLL(lib_path)
        lib.oniGetExtendedError.restype = c.c_char_p
        def check(rc, step):
            if rc != 0:
                message = lib.oniGetExtendedError()
                detail = message.decode('utf-8', 'replace') if message else ('OpenNI2 code ' + str(rc))
                raise RuntimeError(step + ': ' + detail)
        check(lib.oniInitialize(2003), 'oniInitialize')
        initialized = True
        devices = c.POINTER(Device)()
        count = I()
        check(lib.oniGetDeviceList(R(devices), R(count)), 'oniGetDeviceList')
        try:
            matched = [i for i in range(count.value) if (devices[i].vid, devices[i].pid) == (0x2bc5, 0x0402)]
            result['deviceCount'] = count.value
            result['astraCount'] = len(matched)
            if len(matched) != 1:
                result['error'] = '没有发现唯一的 Astra S（2bc5:0402）：匹配 ' + str(len(matched)) + ' 个，总设备 ' + str(count.value) + ' 个。'
                return result
            picked = devices[matched[0]]
            result['found'] = {'vendor': text(picked.vendor), 'name': text(picked.name), 'uri': text(picked.uri)}
            uri = text(picked.uri).encode('utf-8')
        finally:
            lib.oniReleaseDeviceList(devices)
        check(lib.oniDeviceOpen(uri, R(dev)), 'oniDeviceOpen')
        check(lib.oniDeviceCreateStream(dev, 3, R(stream)), 'oniDeviceCreateStream(depth)')
        requested = VideoMode(100, width, height, fps)
        check(lib.oniStreamSetProperty(stream, 3, R(requested), c.sizeof(requested)), 'oniStreamSetProperty(video_mode)')
        actual = VideoMode()
        actual_size = I(c.sizeof(actual))
        check(lib.oniStreamGetProperty(stream, 3, R(actual), R(actual_size)), 'oniStreamGetProperty(video_mode)')
        result['negotiated'] = {'pixelFormat': int(actual.fmt), 'width': int(actual.w), 'height': int(actual.h), 'fps': int(actual.fps)}
        check(lib.oniStreamStart(stream), 'oniStreamStart')
        stream_started = True
        started = time.monotonic()
        deadline = started + 18.0
        unique = set()
        arrivals = []
        frames_read = 0
        raw = None
        stride = 0
        frame_size = 0
        timeouts = 0
        while len(unique) < target and time.monotonic() < deadline:
            ready = I()
            waited = lib.oniWaitForAnyStream(R(stream), 1, R(ready), 1000)
            if waited != 0:
                timeouts += 1
                continue
            pointer = c.POINTER(Frame)()
            check(lib.oniStreamReadFrame(stream, R(pointer)), 'oniStreamReadFrame')
            try:
                frame = pointer.contents
                frames_read += 1
                if frame.w != width or frame.h != height or frame.fmt != 100 or frame.sensor != 3:
                    raise RuntimeError('深度帧合同不符：sensor=%s fmt=%s %sx%s，期望 3/100/%sx%s' % (frame.sensor, frame.fmt, frame.w, frame.h, width, height))
                if frame.size < width * height * 2:
                    raise RuntimeError('深度载荷不足：dataSize=' + str(frame.size))
                if frame.stride < width * 2:
                    raise RuntimeError('深度 stride 异常：' + str(frame.stride))
                if frame.index not in unique:
                    unique.add(frame.index)
                    arrivals.append(time.monotonic())
                raw = c.string_at(frame.data, frame.size)
                stride = frame.stride
                frame_size = frame.size
            finally:
                lib.oniFrameRelease(pointer)
        elapsed = time.monotonic() - started
        result['framesRead'] = frames_read
        result['uniqueFrames'] = len(unique)
        result['waitTimeouts'] = timeouts
        result['elapsedSec'] = round(elapsed, 3)
        if len(arrivals) >= 2 and arrivals[-1] > arrivals[0]:
            result['measuredFps'] = round((len(arrivals) - 1) / (arrivals[-1] - arrivals[0]), 2)
        result['frameShape'] = {'width': width, 'height': height, 'dataSize': frame_size, 'stride': stride}
        if raw is None:
            result['error'] = '没有读取到深度帧。'
            return result
        samples = []
        usable_stride = stride if stride >= width * 2 else width * 2
        step_y = 4 if height >= 480 else 2
        step_x = 4 if width >= 640 else 2
        for y in range(0, height, step_y):
            row = raw[y * usable_stride:y * usable_stride + width * 2]
            values = memoryview(row).cast('H')
            samples.extend(values[x] for x in range(0, width, step_x))
        total = len(samples)
        valid = [value for value in samples if 0 < value < 65535]
        in_range = [value for value in valid if min_mm <= value <= max_mm]
        result['samples'] = {
            'total': total,
            'valid': len(valid),
            'validRatio': round(len(valid) / total, 4) if total else 0,
            'inRange': len(in_range),
            'inRangeRatio': round(len(in_range) / total, 4) if total else 0,
            'zero': sum(1 for value in samples if value == 0)
        }
        if valid:
            result['validMedianMm'] = round(float(statistics.median(valid)), 1)
        if in_range:
            result['inRangeMedianMm'] = round(float(statistics.median(in_range)), 1)
            result['inRangeMinMm'] = int(min(in_range))
            result['inRangeMaxMm'] = int(max(in_range))
        minimum = max(3, target - 2)
        if len(unique) < minimum:
            result['error'] = '只取得 ' + str(len(unique)) + ' 帧不同的深度数据，低于本次要求 ' + str(minimum) + ' 帧。'
        elif len(valid) == 0:
            result['error'] = '深度帧非空，但抽样范围内没有有效深度值（全部为 0 或 65535）。'
        else:
            result['ok'] = True
        return result
    except Exception as exc:
        result['error'] = str(exc)
        return result
    finally:
        if lib is not None:
            if stream_started:
                try:
                    lib.oniStreamStop(stream)
                except Exception:
                    pass
            if stream:
                try:
                    lib.oniStreamDestroy(stream)
                    released_stream = True
                except Exception:
                    pass
            if dev:
                try:
                    lib.oniDeviceClose(dev)
                    released_device = True
                except Exception:
                    pass
            if initialized:
                try:
                    lib.oniShutdown()
                    shutdown_ok = True
                except Exception:
                    pass
        result['released'] = bool(released_stream and (released_device or not dev) and (shutdown_ok or not initialized))

result = main()
print(MARKER + json.dumps(result, ensure_ascii=False, separators=(',', ':')))
sys.exit(0 if result.get('ok') else 1)
`;
	return `#!/bin/sh
sdk=${shellQuote(sdk)}
if pgrep -f '[a]stra_camera_node' >/dev/null 2>&1; then
  echo '已有 Astra 相机进程占用设备，请先停止后重试；本次未打开相机。' >&2
  exit 4
fi
cd "$sdk" || { echo "Astra SDK 目录不存在：$sdk" >&2; exit 3; }
export LD_LIBRARY_PATH="$sdk"
export PYTHONNOUSERSITE=1
export PYTHONDONTWRITEBYTECODE=1
export LANG=C.UTF-8
ulimit -c 0
timeout -k 2 25 /usr/bin/python3 -u - ${shellQuote(`${sdk}/libOpenNI2.so`)} ${width} ${height} ${frameCount} 30 ${minMm} ${maxMm} <<'PY'
${python}
PY
`;
}

/**
 * Build the one-shot M10P lidar smoke test.
 *
 * It starts the workspace's own lslidar driver for this request only in an
 * isolated ROS domain, subscribes to `/scan`, and stops the driver in a trap.
 */
export function buildLidarTestScript(options = {}, workdir = SENSOR_WORKDIR) {
	const frameCount = integerInRange(options.frameCount, 20, 10, 60, 'frameCount');
	const timeoutSec = integerInRange(options.timeoutSec, 15, 5, 30, 'timeoutSec');
	const caseDir = `${workdir}/samples/case6`;
	const python = `
import json, math, statistics, sys, time
import rclpy
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import LaserScan

target = int(sys.argv[1])
timeout_sec = float(sys.argv[2])
MARKER = '${SENSOR_RESULT_MARKER}'
result = {'ok': False, 'sensor': 'lidar', 'device': 'M10P (lslidar X10)', 'topic': '/scan', 'framesRequested': target, 'timeoutSec': timeout_sec}
node = None
scans = []
try:
    rclpy.init(args=['--ros-args', '-r', '__node:=ascend310b_debug_scan_probe'])
    node = rclpy.create_node('ascend310b_debug_scan_probe')
    def on_scan(message):
        scans.append((time.monotonic(), message))
    node.create_subscription(LaserScan, '/scan', on_scan, qos_profile_sensor_data)
    started = time.monotonic()
    deadline = started + timeout_sec
    while time.monotonic() < deadline:
        rclpy.spin_once(node, timeout_sec=0.2)
        if len(scans) >= target and (scans[-1][0] - scans[0][0]) >= 0.8:
            break
    result['elapsedSec'] = round(time.monotonic() - started, 3)
    result['framesReceived'] = len(scans)
    if len(scans) < 3:
        result['error'] = '只收到 ' + str(len(scans)) + ' 帧 /scan；未达到最小验收帧数 3。'
    else:
        scan = scans[-1][1]
        finite = []
        in_range = []
        zeros = 0
        for _, item in scans:
            for value in item.ranges:
                value = float(value)
                if not math.isfinite(value):
                    continue
                finite.append(value)
                if value == 0:
                    zeros += 1
                if item.range_min <= value <= item.range_max:
                    in_range.append(value)
        sectors = {'front': [], 'left': [], 'rear': [], 'right': []}
        for _, item in scans:
            for index, value in enumerate(item.ranges):
                value = float(value)
                if not math.isfinite(value) or not (item.range_min <= value <= item.range_max):
                    continue
                angle = math.remainder(item.angle_min + index * item.angle_increment, 2.0 * math.pi)
                if abs(angle) < math.pi / 12:
                    sectors['front'].append(value)
                if abs(angle - math.pi / 2) < math.pi / 12:
                    sectors['left'].append(value)
                if abs(angle) > 11 * math.pi / 12:
                    sectors['rear'].append(value)
                if abs(angle + math.pi / 2) < math.pi / 12:
                    sectors['right'].append(value)
        result['frameId'] = str(scan.header.frame_id)
        result['beams'] = len(scan.ranges)
        result['angularSpanDeg'] = round(math.degrees(float(scan.angle_max) - float(scan.angle_min)), 2)
        result['rangeMin'] = round(float(scan.range_min), 3)
        result['rangeMax'] = round(float(scan.range_max), 3)
        result['finiteValues'] = len(finite)
        result['inRangeValues'] = len(in_range)
        result['zeros'] = zeros
        if len(scans) >= 2 and scans[-1][0] > scans[0][0]:
            result['measuredHz'] = round((len(scans) - 1) / (scans[-1][0] - scans[0][0]), 2)
        if in_range:
            result['rangeMedianM'] = round(float(statistics.median(in_range)), 3)
        result['sectorMediansM'] = {key: (round(float(statistics.median(values)), 3) if values else None) for key, values in sectors.items()}
        if result['beams'] < 100:
            result['error'] = '扫描束数过少：' + str(result['beams']) + '，至少需要 100。'
        elif result['angularSpanDeg'] < 350:
            result['error'] = '扫描角度覆盖不足 350°：实际 ' + str(result['angularSpanDeg']) + '°。'
        elif result['inRangeValues'] == 0:
            result['error'] = '扫描消息非空，但没有任何有限距离值落在 range_min～range_max 内。'
        else:
            result['ok'] = True
except Exception as exc:
    result['error'] = str(exc)
finally:
    try:
        if node is not None:
            node.destroy_node()
    except Exception:
        pass
    try:
        if rclpy.ok():
            rclpy.shutdown()
    except Exception:
        pass
    result['released'] = True
    print(MARKER + json.dumps(result, ensure_ascii=False, separators=(',', ':')))
sys.exit(0 if result.get('ok') else 1)
`;
	return `#!/bin/bash
case_dir=${shellQuote(caseDir)}
config="$case_dir/ros2/src/ascend_r550_navigation/config/lidar_m10p_top.yaml"
setup="$case_dir/ros2/lidar_ws/install/local_setup.bash"
node="$case_dir/ros2/lidar_ws/install/lslidar_driver/lib/lslidar_driver/lslidar_driver_node"
serial=${shellQuote(LIDAR_SERIAL_PATH)}
[ -r /opt/ros/humble/setup.bash ] || { echo '缺少 /opt/ros/humble/setup.bash；未安装 ROS 2 Humble。' >&2; exit 3; }
[ -r "$config" ] || { echo "缺少 M10P 驱动配置：$config" >&2; exit 3; }
[ -r "$setup" ] || { echo "缺少雷达工作空间：$setup" >&2; exit 3; }
[ -x "$node" ] || { echo "缺少已构建的 lslidar 驱动：$node" >&2; exit 3; }
[ -c "$serial" ] || { echo "雷达稳定串口不存在或不是字符设备：$serial" >&2; exit 3; }
if pgrep -f '[l]slidar_driver_node' >/dev/null 2>&1; then
  echo '已有 lslidar 驱动进程占用雷达串口，请先停止后重试；本次未启动新驱动。' >&2
  exit 4
fi
log_dir="/tmp/ascend310b-debug/sensors"
stamp=$(date -u +%Y%m%dT%H%M%SZ)
mkdir -p "$log_dir"
log="$log_dir/lidar-driver-$stamp-$$.log"
ros_log="$log_dir/ros-log-$stamp-$$"
mkdir -p "$ros_log"
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
export LANG=C.UTF-8
export PYTHONNOUSERSITE=1
export PYTHONDONTWRITEBYTECODE=1
export ROS_DOMAIN_ID=${LIDAR_TEST_ROS_DOMAIN}
export ROS_LOCALHOST_ONLY=1
export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
export ROS_LOG_DIR="$ros_log"
source /opt/ros/humble/setup.bash
source "$setup"
"$node" --ros-args -r __ns:=/x10 -r __node:=lslidar_driver_node --params-file "$config" >"$log" 2>&1 &
driver=$!
cleanup() {
  kill -INT "$driver" 2>/dev/null || true
  for wait_round in 1 2 3 4 5; do
    kill -0 "$driver" 2>/dev/null || break
    sleep 0.2
  done
  kill -TERM "$driver" 2>/dev/null || true
  sleep 0.2
  kill -KILL "$driver" 2>/dev/null || true
  wait "$driver" 2>/dev/null || true
}
trap cleanup EXIT
sleep 1.2
/usr/bin/python3 -u - ${frameCount} ${timeoutSec} <<'PY'
${python}
PY
code=$?
if [ "$code" -ne 0 ]; then
  echo '--- 临时雷达驱动日志末尾 ---' >&2
  tail -30 "$log" >&2 || true
fi
exit "$code"
`;
}
