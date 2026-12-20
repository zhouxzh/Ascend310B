/**
 * Offline checks for serial-console Wi-Fi configuration.
 *
 * The real nmcli write needs an attached board and a real Wi-Fi password, so
 * this test pins parsing, request bounds and command construction without
 * touching a serial port or logging a secret.
 */

import {
	buildWifiConnectCommands,
	normalizeSerialNetworkRequest,
	parseDefaultGateway,
	parseNmcliDeviceState,
	parseWifiAddress,
	parseWifiList,
	splitNmcliTerse,
	sudoWrappedCommand
} from '../lib/serial-network.js';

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

const escaped = splitNmcliTerse('Cafe\\:Home:72:WPA2');
check(escaped.length === 3 && escaped[0] === 'Cafe:Home' && escaped[1] === '72', 'nmcli output must decode escaped colons in an SSID');
check(splitNmcliTerse('A:1:WPA1 WPA2')[2] === 'WPA1 WPA2', 'security text must keep its spaces');

const networks = parseWifiList([
	'Zhong:62:WPA2',
	':55:WPA2',
	'HiddenLab:40:WPA2',
	'Zhong:86:WPA2',
	'Guest:30:',
	'Guest:70:--'
].join('\n'));
check(networks.length === 3, 'hidden and empty SSIDs must be omitted and duplicate SSIDs folded');
check(networks[0]?.ssid === 'Zhong' && networks[0]?.signal === 86, 'duplicate SSIDs must keep the strongest signal');
check(networks[0]?.open === false && networks[0]?.security === 'WPA2', 'secured networks must keep security text');
check(networks.find((item) => item.ssid === 'Guest')?.open === true, 'an empty nmcli security field must be treated as open');
check(networks.findIndex((item) => item.ssid === 'Zhong') < networks.findIndex((item) => item.ssid === 'Guest'), 'networks must be sorted by descending signal');

check(normalizeSerialNetworkRequest({ action: 'scan' }).action === 'scan', 'scan action must be accepted without a password');
const valid = normalizeSerialNetworkRequest({ action: 'connect', ssid: 'Zhong', password: '12345678' });
check(valid.ssid === 'Zhong' && valid.password === '12345678', 'valid Wi-Fi credentials must be preserved for the request only');
check(normalizeSerialNetworkRequest({ action: 'connect', ssid: 'OpenLan', password: '' }).password === '', 'an open network may omit a password');
check(normalizeSerialNetworkRequest({ action: 'connect', ssid: 'HexLan', password: 'a'.repeat(64) }).password.length === 64, 'a 64-hex PSK must be accepted');
thrown(() => normalizeSerialNetworkRequest({ action: 'connect', ssid: '', password: '12345678' }), 'empty SSID must be rejected');
thrown(() => normalizeSerialNetworkRequest({ action: 'connect', ssid: 'bad\nname', password: '12345678' }), 'control characters in SSID must be rejected');
thrown(() => normalizeSerialNetworkRequest({ action: 'connect', ssid: 'a'.repeat(33), password: '12345678' }), 'SSID longer than 32 UTF-8 bytes must be rejected');
thrown(() => normalizeSerialNetworkRequest({ action: 'connect', ssid: 'Zhong', password: '1234567' }), 'a passphrase shorter than 8 characters must be rejected');
thrown(() => normalizeSerialNetworkRequest({ action: 'connect', ssid: 'Zhong', password: 'x'.repeat(64) }), 'a 64-character non-hex value must be rejected as a PSK');
thrown(() => normalizeSerialNetworkRequest({ action: 'erase' }), 'unknown serial network actions must be rejected');

const commands = buildWifiConnectCommands({
	ssid: "Zhong's Wi-Fi",
	password: 's3cr3t-pass',
	sudoPassword: 'sudo-pass'
});
check(commands.length === 3 && commands[0] === 'set +o history', 'the network session must disable shell history first');
check(commands.join('\n').includes('connection delete id') && commands[2].includes('device wifi connect'), 'the fixed sequence must replace the plugin-owned profile and connect Wi-Fi');
check(!commands[2].includes('--ask'), 'the nmcli command must not use the unsupported --ask argument on this board');
check(!commands.join('\n').includes('s3cr3t-pass'), 'the Wi-Fi passphrase must not appear in plaintext in the serial command');
check(!commands.join('\n').includes('sudo-pass'), 'the sudo password must not appear in plaintext in the serial command');
check(commands[2].includes(Buffer.from('s3cr3t-pass', 'utf8').toString('base64')), 'the Wi-Fi passphrase must travel only as an encoded token');
check(commands[1].includes('ascend310b-debug-wifi'), 'the module must only manage its plugin-owned NetworkManager profile');
thrown(() => sudoWrappedCommand('true', ''), 'an empty sudo password must be rejected rather than attempting an interactive prompt');

check(parseWifiAddress('wlan0            UP             198.51.100.116/24\n', 'wlan0').ipv4 === '198.51.100.116', 'wlan0 IPv4 parsing must use the assigned address');
check(parseWifiAddress('eth0 UP 198.51.100.50/24\n', 'wlan0').ipv4 === null, 'IPv4 parsing must not mix eth0 into wlan0 evidence');
check(parseDefaultGateway('default via 198.51.100.1 dev wlan0 proto dhcp metric 600\n', 'wlan0') === '198.51.100.1', 'default gateway must be scoped to wlan0');
check(parseDefaultGateway('default via 198.51.100.1 dev eth0\n', 'wlan0') === null, 'a gateway on another interface must not be reported');
const state = parseNmcliDeviceState('wlan0:wifi:connected:ascend310b-debug-wifi\neth0:ethernet:unavailable:\n', 'wlan0');
check(state?.state === 'connected' && state?.connection === 'ascend310b-debug-wifi', 'nmcli state must report the selected interface and plugin profile');

if (failures.length > 0) {
	console.error('serial network tests FAILED:');
	for (const failure of failures) console.error(`  - ${failure}`);
	process.exit(1);
}
console.log('serial network tests passed');
console.log('  nmcli parsing, bounded requests, plugin-owned profile and secret-free command construction verified offline');
