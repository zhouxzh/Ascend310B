/**
 * Explicit, serial-console Wi-Fi configuration for Ascend 310B boards.
 *
 * The existing `ascend_serial_exec` tool stays read-only. This module is the
 * separate, explicit state-changing path: it scans Wi-Fi through nmcli, creates
 * one plugin-owned NetworkManager profile, activates it, and reports the
 * resulting wlan0 IPv4 address. It never returns or persists the Wi-Fi or sudo
 * password, and it never sends a password to any target other than the selected
 * serial console.
 *
 * @module dsh-plugin-ascend310b-debug/serial-network
 */

import { execFileCapture } from './shell.js';
import { runSerialSession, withAutoPort } from './serial.js';

/** The only NetworkManager profile this module creates or deletes. */
export const SERIAL_WIFI_PROFILE = 'ascend310b-debug-wifi';

/** Default Wi-Fi interface on the documented R550 / Orange Pi boards. */
export const SERIAL_WIFI_INTERFACE = 'wlan0';

const WIFI_CONNECT_TIMEOUT_MS = 45000;

function shellQuote(value) {
	return `'${String(value).replaceAll("'", `'"'"'`)}'`;
}

/** Split one `nmcli -t` line, honoring its backslash-escaped colons. */
export function splitNmcliTerse(line) {
	const fields = [];
	let current = '';
	let escaped = false;
	for (const character of String(line ?? '')) {
		if (escaped) {
			current += character;
			escaped = false;
		} else if (character === '\\') {
			escaped = true;
		} else if (character === ':') {
			fields.push(current);
			current = '';
		} else {
			current += character;
		}
	}
	if (escaped) current += '\\';
	fields.push(current);
	return fields;
}

/**
 * Parse `nmcli -t -f SSID,SIGNAL,SECURITY device wifi list`.
 * Duplicate BSSIDs are folded to one row with the strongest signal. Hidden
 * networks (empty SSID) are omitted; the panel can still type a hidden SSID.
 */
export function parseWifiList(text) {
	const bySsid = new Map();
	for (const rawLine of String(text ?? '').split(/\r?\n/u)) {
		const line = rawLine.replace(/\r$/u, '');
		if (line.trim() === '') continue;
		const fields = splitNmcliTerse(line);
		if (fields.length < 3) continue;
		const ssid = fields[0];
		if (ssid === '') continue;
		const signalValue = Number.parseInt(fields[1], 10);
		const securityText = fields[2].trim();
		const security = securityText === '' || securityText === '--' ? '' : securityText;
		const signalValueSafe = Number.isFinite(signalValue) ? Math.max(0, Math.min(100, signalValue)) : 0;
		const previous = bySsid.get(ssid);
		if (previous === undefined) {
			bySsid.set(ssid, { ssid, signal: signalValueSafe, security, open: security === '' });
		} else {
			if (signalValueSafe > previous.signal) previous.signal = signalValueSafe;
			if (previous.security === '' && security !== '') {
				previous.security = security;
				previous.open = false;
			}
		}
	}
	return [...bySsid.values()].sort((left, right) => right.signal - left.signal || left.ssid.localeCompare(right.ssid));
}

function hasControlCharacter(value) {
	return /[\u0000-\u001f\u007f]/u.test(value);
}

/**
 * Validate one serial Wi-Fi request. The password remains in the returned
 * object only for the duration of the request and is never serialized back.
 */
export function normalizeSerialNetworkRequest(payload = {}) {
	const action = String(payload?.action ?? 'scan');
	if (action !== 'scan' && action !== 'connect') throw new Error('action 必须是 scan 或 connect。');
	if (action === 'scan') return { action };
	const ssid = typeof payload?.ssid === 'string' ? payload.ssid : '';
	if (ssid === '') throw new Error('请选择或输入 Wi-Fi SSID。');
	if (hasControlCharacter(ssid)) throw new Error('SSID 不能包含控制字符。');
	if (Buffer.byteLength(ssid, 'utf8') > 32) throw new Error('SSID 的 UTF-8 字节长度不能超过 32。');
	const password = payload?.password === undefined || payload?.password === null ? '' : String(payload.password);
	if (password !== '') {
		if (hasControlCharacter(password)) throw new Error('Wi-Fi 密码不能包含控制字符。');
		const hexPsk = /^[0-9a-fA-F]{64}$/u.test(password);
		if (!hexPsk && (password.length < 8 || password.length > 63)) {
			throw new Error('Wi-Fi 密码需为 8–63 个字符，或 64 位十六进制 PSK；开放网络可留空。');
		}
	}
	return { action, ssid, password };
}

/** Build one sudo command whose password travels through stdin, not argv. */
export function sudoWrappedCommand(innerCommand, sudoPassword) {
	if (typeof sudoPassword !== 'string' || sudoPassword === '') {
		throw new Error('profile 未配置 sudoPassword 或 serial.password，无法通过 sudo 配置网络。');
	}
	const encoded = Buffer.from(`${sudoPassword}\n`, 'utf8').toString('base64');
	return `printf '%s' '${encoded}' | base64 -d | sudo -S -p '' bash -c ${shellQuote(innerCommand)}`;
}

/**
 * Build the fixed command sequence used by the connection test.
 * The visible command text contains only a base64-wrapped sudo password; it
 * never contains the Wi-Fi passphrase in plaintext.
 */
export function buildWifiConnectCommands({ ssid, password = '', sudoPassword, interfaceName = SERIAL_WIFI_INTERFACE, profile = SERIAL_WIFI_PROFILE }) {
	const parts = [
		'nmcli',
		'--wait',
		String(WIFI_CONNECT_TIMEOUT_MS / 1000),
		'device',
		'wifi',
		'connect',
		shellQuote(ssid)
	];
	if (password !== '') {
		// Decode inside the remote bash so the serial transcript and the outer
		// command line carry only a base64 token, not the Wi-Fi passphrase.
		const encoded = Buffer.from(password, 'utf8').toString('base64');
		parts.push('password', `"$(printf '%s' '${encoded}' | base64 -d)"`);
	}
	parts.push('ifname', shellQuote(interfaceName), 'name', shellQuote(profile));
	return [
		'set +o history',
		sudoWrappedCommand(`nmcli --wait 20 connection delete id ${shellQuote(profile)}`, sudoPassword),
		sudoWrappedCommand(parts.join(' '), sudoPassword)
	];
}

/** Return the IPv4 address reported for one interface by `ip -4 -br addr`. */
export function parseWifiAddress(text, interfaceName = SERIAL_WIFI_INTERFACE) {
	for (const line of String(text ?? '').split(/\r?\n/u)) {
		if (!line.startsWith(interfaceName)) continue;
		const match = /\b(\d{1,3}(?:\.\d{1,3}){3})\/(\d{1,2})\b/u.exec(line);
		if (match) return { ipv4: match[1], prefix: Number(match[2]), address: `${match[1]}/${match[2]}` };
	}
	return { ipv4: null, prefix: null, address: null };
}

/** Return the default gateway on one interface from `ip -4 route show default`. */
export function parseDefaultGateway(text, interfaceName = SERIAL_WIFI_INTERFACE) {
	for (const line of String(text ?? '').split(/\r?\n/u)) {
		const match = /^default via (\d{1,3}(?:\.\d{1,3}){3}) dev (\S+)/u.exec(line.trim());
		if (match && match[2] === interfaceName) return match[1];
	}
	return null;
}

/** Read whether nmcli reports the chosen Wi-Fi interface as connected. */
export function parseNmcliDeviceState(text, interfaceName = SERIAL_WIFI_INTERFACE) {
	for (const line of String(text ?? '').split(/\r?\n/u)) {
		const fields = splitNmcliTerse(line);
		if (fields[0] === interfaceName) {
			return { state: fields[2] || null, connection: fields[3] || null };
		}
	}
	return null;
}

function sanitize(text, secrets) {
	let value = String(text ?? '');
	for (const secret of secrets) {
		if (typeof secret === 'string' && secret !== '') value = value.split(secret).join('***');
	}
	return value;
}

/** Recover output when the serial helper cannot find its status marker. */
function recoverFromTranscript(transcript) {
	const lines = String(transcript ?? '').split(/\r?\n/u);
	let statusIndex = -1;
	let exitCode = null;
	for (let index = 0; index < lines.length; index += 1) {
		const match = /^[A-Z0-9][A-Z0-9_]*_STATUS_1=(\d+)\s*$/u.exec(lines[index]);
		if (match) {
			statusIndex = index;
			exitCode = Number(match[1]);
		}
	}
	if (statusIndex < 0 || exitCode === null) return null;
	let beginIndex = -1;
	for (let index = statusIndex - 1; index >= 0; index -= 1) {
		if (/^[A-Z0-9][A-Z0-9_]*_BEGIN_1\s*$/u.test(lines[index])) {
			beginIndex = index;
			break;
		}
	}
	if (beginIndex < 0) return null;
	return { exitCode, stdout: lines.slice(beginIndex + 1, statusIndex).join('\n') };
}

/** Run one bounded command over the selected serial console, never logging secrets. */
async function runSerialOnce(settings, command, { secrets = [], timeoutMs = settings.timeoutMs, signal } = {}) {
	const boundedSettings = { ...settings, timeoutMs };
	try {
		const result = await runSerialSession({ settings: boundedSettings, commands: [command], signal });
		const exitCode = Number(result.sections?.status1);
		return {
			ok: exitCode === 0,
			exitCode: Number.isInteger(exitCode) ? exitCode : null,
			stdout: sanitize(result.sections?.command1 ?? '', secrets),
			error: null
		};
	} catch (error) {
		const recovered = recoverFromTranscript(error?.serialTranscript);
		if (recovered !== null) {
			return {
				ok: recovered.exitCode === 0,
				exitCode: recovered.exitCode,
				stdout: sanitize(recovered.stdout, secrets),
				error: null
			};
		}
		return {
			ok: false,
			exitCode: null,
			stdout: '',
			error: sanitize(error?.message ?? String(error), secrets)
		};
	}
}

/** Find the Wi-Fi SSID this controller is currently using (default selection only). */
export async function detectLocalWifiSsid() {
	try {
		if (process.platform === 'win32') {
			const result = await execFileCapture({ file: 'netsh', args: ['wlan', 'show', 'interfaces'], timeoutMs: 5000 });
			for (const line of String(result.stdout ?? '').split(/\r?\n/u)) {
				const match = /^\s*SSID\s*[:：]\s*(.+?)\s*$/iu.exec(line);
				if (match) return match[1];
			}
			return null;
		}
		if (process.platform === 'linux') {
			const result = await execFileCapture({ file: 'nmcli', args: ['-t', '-f', 'active,ssid', 'device', 'wifi'], timeoutMs: 5000 });
			for (const line of String(result.stdout ?? '').split(/\r?\n/u)) {
				const fields = splitNmcliTerse(line);
				if (fields[0] === 'yes' && fields[1]) return fields[1];
			}
		}
	} catch {
		// Optional convenience only; a host without Wi-Fi must still allow manual SSID input.
	}
	return null;
}

/** Scan Wi-Fi networks visible from the board's serial-attached wireless interface. */
export async function scanSerialWifi({ settings, signal } = {}) {
	if (!settings || typeof settings !== 'object') return { ok: false, action: 'scan', error: '缺少串口配置。', networks: [] };
	try {
		return await withAutoPort(settings, async (concrete) => {
			const run = await runSerialOnce(concrete, 'nmcli -t -f SSID,SIGNAL,SECURITY device wifi list --rescan yes', {
				secrets: [concrete.password],
				timeoutMs: Math.max(concrete.timeoutMs ?? 0, 45000),
				signal
			});
			if (!run.ok) {
				return {
					ok: false,
					action: 'scan',
					port: concrete.port,
					networks: [],
					error: run.error || sanitize(run.stdout, [concrete.password]) || `Wi-Fi 扫描失败（退出码 ${run.exitCode ?? '未知'}）。`
				};
			}
			return { ok: true, action: 'scan', port: concrete.port, networks: parseWifiList(run.stdout) };
		}, { signal });
	} catch (error) {
		return { ok: false, action: 'scan', networks: [], error: sanitize(error?.message ?? String(error), [settings.password]) };
	}
}

/**
 * Connect the board to one Wi-Fi network and return verified wlan0 evidence.
 * The fixed plugin profile is the only NetworkManager profile this function
 * creates or deletes.
 */
export async function connectSerialWifi({
	settings,
	sudoPassword,
	ssid,
	password = '',
	interfaceName = SERIAL_WIFI_INTERFACE,
	signal
} = {}) {
	if (!settings || typeof settings !== 'object') return { ok: false, action: 'connect', error: '缺少串口配置。' };
	if (typeof sudoPassword !== 'string' || sudoPassword === '') {
		return { ok: false, action: 'connect', error: 'profile 未配置 sudoPassword 或 serial.password，无法配置 Wi-Fi。' };
	}
	try {
		return await withAutoPort(settings, async (concrete) => {
			const secrets = [
				concrete.password,
				sudoPassword,
				password,
				Buffer.from(`${sudoPassword}\n`, 'utf8').toString('base64'),
				Buffer.from(password, 'utf8').toString('base64')
			].filter(Boolean);
			await runSerialOnce(concrete, 'set +o history', { secrets, signal });
			const commands = buildWifiConnectCommands({ ssid, password, sudoPassword, interfaceName });
			const cleanup = await runSerialOnce(concrete, commands[1], { secrets, timeoutMs: Math.max(concrete.timeoutMs ?? 0, 30000), signal });
			// Absence of the plugin-owned profile makes `connection delete` exit nonzero.
			// That is expected on first use, so only the subsequent connect result gates success.
			void cleanup;
			const connected = await runSerialOnce(concrete, commands[2], {
				secrets,
				timeoutMs: Math.max(concrete.timeoutMs ?? 0, 110000),
				signal
			});
			if (!connected.ok) {
				const detail = sanitize(connected.stdout || connected.error || '', secrets).trim().split(/\r?\n/u).slice(-4).join(' ').slice(0, 500);
				return {
					ok: false,
					action: 'connect',
					port: concrete.port,
					stage: 'connect',
					exitCode: connected.exitCode,
					error: detail || `nmcli Wi-Fi 连接失败（退出码 ${connected.exitCode ?? '未知'}）。`
				};
			}
			let address = { ipv4: null, prefix: null, address: null };
			for (let attempt = 0; attempt < 5; attempt += 1) {
				const run = await runSerialOnce(concrete, `ip -4 -br addr show ${shellQuote(interfaceName)}`, { secrets, signal });
				address = parseWifiAddress(run.stdout, interfaceName);
				if (address.ipv4 !== null) break;
				await new Promise((resolve) => setTimeout(resolve, 800));
			}
			const route = await runSerialOnce(concrete, `ip -4 route show default`, { secrets, signal });
			const stateRun = await runSerialOnce(concrete, 'nmcli -t -f DEVICE,STATE,CONNECTION device status', { secrets, signal });
			const state = parseNmcliDeviceState(stateRun.stdout, interfaceName);
			return {
				ok: true,
				action: 'connect',
				port: concrete.port,
				ssid,
				interfaceName,
				profile: SERIAL_WIFI_PROFILE,
				ipv4: address.ipv4,
				prefix: address.prefix,
				address: address.address,
				gateway: parseDefaultGateway(route.stdout, interfaceName),
				state: state?.state ?? null,
				connection: state?.connection ?? SERIAL_WIFI_PROFILE,
				verified: address.ipv4 !== null
			};
		}, { signal });
	} catch (error) {
		return {
			ok: false,
			action: 'connect',
			error: sanitize(error?.message ?? String(error), [settings.password, sudoPassword, password])
		};
	}
}
