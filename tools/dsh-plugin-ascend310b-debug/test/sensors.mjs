/**
 * Offline checks for the depth-camera / lidar helpers and the SSH-banner rule.
 *
 * Hardware capture is intentionally not run here: it belongs on the 310B board.
 * These tests pin the command contracts, safe option bounds, result parsing and
 * the distinction between a proxy-accepted TCP connection and a real SSH peer.
 */

import { createServer } from 'node:net';
import {
	buildDepthTestScript,
	buildLidarTestScript,
	buildSensorInventoryScript,
	normalizeSensorRequest,
	parseSensorMarker,
	SENSOR_INVENTORY_MARKER,
	SENSOR_RESULT_MARKER
} from '../lib/sensors.js';
import { sshBannerProbe, tcpProbe } from '../lib/discovery.js';

const failures = [];
const check = (condition, message) => {
	if (!condition) failures.push(message);
};
const thrown = (fn, message) => {
	try {
		fn();
		failures.push(message);
	} catch {
		// expected
	}
};

const depthDefaults = normalizeSensorRequest({ sensor: 'depth', action: 'inventory' });
check(depthDefaults.options.width === 640 && depthDefaults.options.height === 480, 'depth defaults must be 640×480@30');
check(depthDefaults.options.frameCount === 20 && depthDefaults.options.fps === 30, 'depth defaults must be 20 frames at 30 fps');
const depthSmall = normalizeSensorRequest({ sensor: 'depth', action: 'test', width: '320', frameCount: '10' });
check(depthSmall.options.width === 320 && depthSmall.options.height === 240, '320-wide depth mode must resolve to 320×240');
const lidarDefaults = normalizeSensorRequest({ sensor: 'lidar', action: 'test' });
check(lidarDefaults.options.frameCount === 20 && lidarDefaults.options.timeoutSec === 15, 'lidar defaults must be bounded to 20 frames / 15 s');
thrown(() => normalizeSensorRequest({ sensor: 'thermal', action: 'test' }), 'an unknown sensor must be rejected');
thrown(() => normalizeSensorRequest({ sensor: 'depth', action: 'test', width: 800 }), 'unsupported depth width must be rejected');
thrown(() => normalizeSensorRequest({ sensor: 'depth', action: 'test', frameCount: 100 }), 'frameCount above 60 must be rejected');
thrown(() => normalizeSensorRequest({ sensor: 'lidar', action: 'test', timeoutSec: 60 }), 'timeoutSec above 30 must be rejected');
thrown(() => normalizeSensorRequest({ sensor: 'lidar', action: 'erase' }), 'unknown sensor action must be rejected');

check(
	parseSensorMarker(`log line\n${SENSOR_RESULT_MARKER}{"ok":true,"value":42}\n`, SENSOR_RESULT_MARKER)?.value === 42,
	'a result marker line must parse even when preceded by driver output'
);
check(parseSensorMarker('no marker here', SENSOR_RESULT_MARKER) === null, 'missing marker must return null instead of guessing');
check(
	parseSensorMarker(`${SENSOR_RESULT_MARKER}{broken json\n${SENSOR_RESULT_MARKER}{"ok":false}`, SENSOR_RESULT_MARKER)?.ok === false,
	'a broken marker line must not hide a later complete record'
);

const inventory = buildSensorInventoryScript('/home/HwHiAiUser/Ascend310B');
check(inventory.includes(SENSOR_INVENTORY_MARKER), 'inventory script must emit its explicit marker');
check(inventory.includes("/idVendor').lower() != '2bc5'"), 'inventory must identify Astra S by USB VID');
check(inventory.includes("/idProduct').lower() != '0402'"), 'inventory must identify Astra S by USB PID');
check(inventory.includes('WCH.CN_USB_Single_Serial_0001-if00'), 'inventory must locate the lidar by USB serial 0001');
check(inventory.includes('openni2-astra') && inventory.includes('liborbbec.so'), 'inventory must report the bundled Astra SDK files');
check(inventory.includes('lslidar_driver_node') && inventory.includes('lidar_ws'), 'inventory must report the built lidar workspace');
check(!inventory.includes('oniDeviceOpen') && !inventory.includes('oniStreamStart'), 'inventory must remain read-only and never open the camera');

const depth = buildDepthTestScript({ width: 640, frameCount: 20 }, '/home/HwHiAiUser/Ascend310B');
check(depth.includes('oniInitialize(2003)'), 'depth test must use the bundled OpenNI2 2.3 API');
check(depth.includes('oniDeviceCreateStream(dev, 3') && depth.includes('VideoMode(100, width, height, fps)'), 'depth test must open sensor type 3 with DEPTH_1_MM format 100');
check(depth.includes('oniFrameRelease') && depth.includes('oniDeviceClose') && depth.includes('oniShutdown'), 'depth test must release frames, device and SDK runtime');
check(depth.includes('timeout -k 2 25'), 'depth test must have a hard process timeout');
check(depth.includes("pgrep -f '[a]stra_camera_node'"), 'depth test must refuse to contend with an existing Astra process');
check(depth.includes('framesRead') && depth.includes('measuredFps') && depth.includes('validMedianMm'), 'depth evidence must include frame, rate and depth statistics');

const lidar = buildLidarTestScript({ frameCount: 20, timeoutSec: 15 }, '/home/HwHiAiUser/Ascend310B');
check(lidar.includes('export ROS_DOMAIN_ID=87'), 'lidar test must use the fixed isolated ROS domain');
check(lidar.includes('export ROS_LOCALHOST_ONLY=1'), 'lidar test must keep ROS traffic on loopback');
check(lidar.includes('trap cleanup EXIT'), 'lidar test must stop its temporary driver on every exit path');
check(lidar.includes("pgrep -f '[l]slidar_driver_node'"), 'lidar test must refuse to steal a serial port held by an existing driver');
check(lidar.includes('/scan') && lidar.includes('framesReceived') && lidar.includes('angularSpanDeg'), 'lidar evidence must report real /scan frame and geometry fields');
check(lidar.includes('lslidar_driver_node') && !lidar.includes('ascend_r550_driver'), 'lidar test must not start the chassis driver');
check(!lidar.includes('wheeltec_controller'), 'lidar test must not open the chassis serial port');

const silentSockets = new Set();
const silentServer = createServer((socket) => {
	silentSockets.add(socket);
	socket.on('close', () => silentSockets.delete(socket));
	// Deliberately send no banner: a TUN-mode proxy behaves like this.
});
await new Promise((resolve, reject) => {
	silentServer.once('error', reject);
	silentServer.listen(0, '127.0.0.1', resolve);
});
try {
	const port = silentServer.address().port;
	const rawTcp = await tcpProbe('127.0.0.1', port, 500);
	check(rawTcp.open === true, 'plain TCP probe must still report a listening port');
	const silent = await sshBannerProbe('127.0.0.1', port, 350);
	check(silent.open === true && silent.ssh === false && silent.state === 'not-ssh', 'a silent TCP listener must not be reported as a reachable SSH board');
} finally {
	for (const socket of silentSockets) socket.destroy();
	await new Promise((resolve) => silentServer.close(resolve));
}

const sshServer = createServer((socket) => {
	socket.write('SSH-2.0-OpenSSH_8.9p1 Ubuntu-test\r\n');
});
await new Promise((resolve, reject) => {
	sshServer.once('error', reject);
	sshServer.listen(0, '127.0.0.1', resolve);
});
try {
	const ssh = await sshBannerProbe('127.0.0.1', sshServer.address().port, 500);
	check(ssh.open === true && ssh.ssh === true && ssh.state === 'ssh-open', 'an SSH identification line must be accepted as a real SSH peer');
	check(String(ssh.banner).startsWith('SSH-2.0-OpenSSH'), 'the SSH banner must be retained as evidence');
	check(ssh.remoteAddress === '127.0.0.1', 'the connected IPv4 address must be retained for endpoint deduplication');
} finally {
	await new Promise((resolve) => sshServer.close(resolve));
}

const httpServer = createServer((socket) => {
	socket.write('HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n');
});
await new Promise((resolve, reject) => {
	httpServer.once('error', reject);
	httpServer.listen(0, '127.0.0.1', resolve);
});
try {
	const http = await sshBannerProbe('127.0.0.1', httpServer.address().port, 500);
	check(http.open === true && http.ssh === false && http.state === 'not-ssh', 'a non-SSH banner on the port must not be reported as SSH online');
} finally {
	await new Promise((resolve) => httpServer.close(resolve));
}

if (failures.length > 0) {
	console.error('sensor tests FAILED:');
	for (const failure of failures) console.error(`  - ${failure}`);
	process.exit(1);
}
console.log('sensor tests passed');
console.log('  depth/lidar command contracts, result parsing and SSH banner proof verified offline');
