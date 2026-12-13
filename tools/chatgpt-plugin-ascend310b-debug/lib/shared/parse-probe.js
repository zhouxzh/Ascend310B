// Pure transcript parsing shared by the two hosts. No board commands.
import { TIERS, assessBoardScope } from './compat.js';

export const SECTION_PREFIX = 'ABS';

/**
 * Parse section-marked probe output into a raw section map.
 *
 * @param {string} text - probe stdout, a saved snapshot, or a transcript.
 * @returns {object} map of section name to unparsed text.
 */
export function parseSections(text) {
	const sections = {};
	if (typeof text !== 'string') return sections;
	const pattern = new RegExp(`===${SECTION_PREFIX}_BEGIN:([A-Za-z0-9_]+)===([\\s\\S]*?)===${SECTION_PREFIX}_END:\\1===`, 'g');
	let match;
	while ((match = pattern.exec(text)) !== null) {
		sections[match[1]] = match[2].replace(/^\r?\n/, '').replace(/\r?\n[ \t]*$/, '');
	}
	// A plain transcript without markers still yields the two most useful
	// sections, so pasting a terminal session is a supported input.
	if (Object.keys(sections).length === 0 && text.trim() !== '') {
		sections.__raw__ = text.trim();
		if (/npu-smi|310B[14]/i.test(text)) sections.npu_smi_info = text.trim();
	}
	return sections;
}

/** Read one `key=value` line out of a section. */
function envValue(sections, name, key) {
	const text = sections[name];
	if (typeof text !== 'string') return null;
	const match = new RegExp(`^${key}=(.*)$`, 'm').exec(text);
	const value = match?.[1]?.trim() ?? '';
	return value === '' ? null : value;
}

/** Parse `/etc/os-release` into a small object. */
export function parseOsRelease(text) {
	const result = {};
	if (typeof text !== 'string') return result;
	for (const line of text.split(/\r?\n/)) {
		const match = /^([A-Z_]+)=(.*)$/.exec(line.trim());
		if (match === null) continue;
		result[match[1]] = match[2].replace(/^"(.*)"$/, '$1');
	}
	return result;
}

/**
 * Parse the Ascend 310B device rows out of `npu-smi info`.
 *
 * The tool prints device facts on two lines: the first carries the chip name,
 * health, power and temperature, and the continuation line carries the
 * memory usage (and the AICore percentage). The column layout also differs
 * between driver versions, and some boards print only `310B4`. Both the
 * two-line pairing and a single-line layout are handled.
 *
 * @param {string} text - `npu-smi info` output.
 * @returns {object[]} one entry per device row.
 */
export function parseNpuSmiInfo(text) {
	const devices = [];
	if (typeof text !== 'string') return devices;
	const seen = new Set();
	const lines = text.split(/\r?\n/);
	let pending = null;
	for (const line of lines) {
		const chipMatch = /\b(?:Ascend)?(310B[0-9A-Za-z]*)\b/.exec(line);
		if (chipMatch === null) {
			if (pending === null) continue;
			// Memory usage is printed on the row after the device row. A `0 / 0`
			// pair on the device row itself is the hugepages counter, not memory.
			const memory = /(\d+)\s*\/\s*(\d+)/.exec(line);
			if (memory === null) continue;
			pending.memoryUsedMb = Number(memory[1]);
			pending.memoryTotalMb = Number(memory[2]);
			pending.rawLine = `${pending.rawLine} || ${line.trim()}`;
			pending = null;
			continue;
		}
		const chip = chipMatch[1];
		pending = null;
		if (seen.has(chip)) continue;
		seen.add(chip);
		const healthMatch = /\b(OK|Alarm|Warning|Critical)\b/.exec(line);
		// The 310B `npu-smi info` device table prints bare numbers in fixed
		// columns (`| 0  310B4 | OK | 12.8  45  0 / 0 |`), so unit suffixes
		// cannot be relied on. Power and temperature are the two single-decimal
		// numbers in the metrics column; driver versions there carry three
		// segments and are therefore not mistaken for measurements.
		const metricsCell = line
			.split('|')
			.map((cell) => cell.trim())
			.filter((cell) => cell !== '')[2];
		const measurements = (metricsCell ?? '')
			.match(/\d+(?:\.\d+)?(?![\d./])/g)
			?.map((value) => Number(value))
			.filter((value) => Number.isFinite(value));
		const tempMatch =
			/\b(\d{1,3}(?:\.\d+)?)\s*C\b/.exec(line) ??
			(measurements !== undefined && measurements.length >= 2 ? [`${measurements[1]}`, `${measurements[1]}`] : null);
		const powerMatch =
			/\b(\d+(?:\.\d+)?)\s*W\b/.exec(line) ??
			(measurements !== undefined && measurements.length >= 1 ? [`${measurements[0]}`, `${measurements[0]}`] : null);
		const indexMatch = /^\s*(\d+)\s*\|/.exec(line) ?? /^\|\s*(\d+)\s/.exec(line);
		const socVersion = chip.startsWith('Ascend') ? chip : `Ascend${chip}`;
		const memory = /(\d+)\s*\/\s*(\d+)/.exec(line);
		const device = {
			chip,
			socVersion,
			index: indexMatch === null ? devices.length : Number(indexMatch[1]),
			health: healthMatch === null ? null : healthMatch[1],
			temperatureC: tempMatch === null ? null : Number(tempMatch[1]),
			powerW: powerMatch === null ? null : Number(powerMatch[1]),
			memoryUsedMb: memory === null || `${memory[1]} / ${memory[2]}` === '0 / 0' ? null : Number(memory[1]),
			memoryTotalMb: memory === null || `${memory[1]} / ${memory[2]}` === '0 / 0' ? null : Number(memory[2]),
			rawLine: line.trim()
		};
		devices.push(device);
		pending = device;
	}
	return devices;
}

/** First non-empty value matching a regular expression across sections. */
function findVersion(sections, names, pattern) {
	for (const name of names) {
		const text = sections[name];
		if (typeof text !== 'string') continue;
		const match = pattern.exec(text);
		if (match !== null) {
			const value = (match[1] ?? match[0]).trim();
			if (value !== '') return { value, section: name, evidence: match[0].trim() };
		}
	}
	return null;
}

/** Extract the first non-loopback IPv4 address from `hostname -I`. */
export function parseIpAddress(text) {
	if (typeof text !== 'string') return null;
	const addresses = text.match(/\b(?:\d{1,3}\.){3}\d{1,3}\b/g) ?? [];
	return addresses.find((address) => !address.startsWith('127.') && !address.startsWith('169.254.')) ?? addresses[0] ?? null;
}

/** Whether an interface name can identify the physical board, not a container/bond. */
export function isIdentityMacInterface(iface) {
	const name = String(iface ?? '').trim().toLowerCase();
	if (name === '') return false;
	if (/^(?:lo|docker|veth|virbr|br-|bond|dummy|tun|tap|can|bluetooth|usb|enx|wlx)/.test(name)) return false;
	// Board-integrated Ethernet/Wi-Fi remain stable aliases. USB NIC names
	// (`usb*`, `enx*`, `wlx*`) are movable evidence, not physical identity.
	return /^(?:eth\d+|en[odps][A-Za-z0-9_.-]*|wlan\d+)$/.test(name);
}

/** Parse every non-loopback interface MAC reported by the board. */
export function parseMacEntries(text) {
	if (typeof text !== 'string') return [];
	const found = new Map();
	for (const rawLine of text.split(/\r?\n/)) {
		const match = /^([A-Za-z0-9_.:-]+)=([0-9a-f]{2}(?::[0-9a-f]{2}){5})$/i.exec(rawLine.trim());
		if (match === null) continue;
		const iface = match[1].toLowerCase();
		const mac = match[2].toLowerCase();
		found.set(`${iface}:${mac}`, { iface, mac });
	}
	return [...found.values()];
}

/** Extract one canonical physical MAC, preferring eth0 for compatibility. */
export function parseMacSection(text) {
	const found = parseMacEntries(text).filter((item) => isIdentityMacInterface(item.iface));
	return (found.find((item) => item.iface === 'eth0') ?? found[0])?.mac ?? null;
}

/** Parse `lsblk -P` key/value records. */
export function parseLsblkRecords(text) {
	if (typeof text !== 'string') return [];
	const records = [];
	for (const line of text.split(/\r?\n/)) {
		if (!/\bNAME="[^"]*"/u.test(line)) continue;
		const record = {};
		for (const match of line.matchAll(/([A-Z_]+)="((?:\\.|[^"])*)"/gu)) {
			record[match[1]] = match[2]
				.replace(/\\x0a/giu, '\n')
				.replace(/\\x20/giu, ' ')
				.replace(/\\"/gu, '"')
				.trim();
		}
		if (typeof record.NAME === 'string' && record.NAME !== '') records.push(record);
	}
	return records;
}

/** Resolve a partition name to the parent whole-disk name. */
export function parentDiskName(name) {
	const value = String(name ?? '').trim();
	const nvme = /^(nvme\d+n\d+)(?:p\d+)?$/u.exec(value);
	if (nvme !== null) return nvme[1];
	const mmc = /^(mmcblk\d+)(?:p\d+)?$/u.exec(value);
	if (mmc !== null) return mmc[1];
	const sd = /^(sd[a-z]+)\d*$/u.exec(value);
	if (sd !== null) return sd[1];
	const virt = /^(vd[a-z]+|xvd[a-z]+)\d*$/u.exec(value);
	if (virt !== null) return virt[1];
	return value.replace(/\d+$/u, '');
}

/** Classify the physical storage medium shown by `df` and `lsblk`. */
function storageKind(source, disk, mmcType, filesystem) {
	const device = String(source ?? '').toLowerCase();
	const transport = String(disk?.TRAN ?? '').toLowerCase();
	const name = String(disk?.NAME ?? '').toLowerCase();
	if (/^(?:nfs\d*|cifs|smb\d*|(?:fuse\.)?sshfs|ceph|glusterfs)$/iu.test(filesystem ?? '') ||
		(!device.startsWith('/dev/') && (device.includes(':') || device.startsWith('//')))) return '网络文件系统';
	if (device.startsWith('overlay') || device === '/dev/root') return '系统根文件系统';
	if (name.startsWith('nvme') || device.includes('/nvme')) return 'NVMe固态硬盘';
	if (name.startsWith('mmcblk') || device.includes('/mmcblk')) {
		if (/^(?:sd|sdio)$/iu.test(mmcType ?? '')) return 'SD卡';
		if (/^mmc$/iu.test(mmcType ?? '')) return 'eMMC';
		return 'MMC存储（类型未知）';
	}
	if (transport === 'usb') return 'USB存储';
	if (transport === 'sata') {
		if (String(disk?.ROTA) === '0') return 'SATA固态硬盘';
		if (String(disk?.ROTA) === '1') return 'SATA硬盘';
		return 'SATA存储（类型未知）';
	}
	if (transport === 'virtio' || name.startsWith('vd')) return '虚拟磁盘';
	if (device.startsWith('/dev/mapper/') || device.startsWith('/dev/dm-')) return '逻辑卷';
	return '块设备';
}

/**
 * Parse physical/root filesystems and their real capacity from `df` plus the
 * block-device topology from `lsblk`.
 */
export function parseStorageFacts(devicesText, usageText, mmcText = '') {
	const blockDevices = parseLsblkRecords(devicesText);
	const byName = new Map(blockDevices.map((record) => [record.NAME, record]));
	const byMount = new Map();
	for (const record of blockDevices) {
		for (const mount of String(record.MOUNTPOINTS ?? record.MOUNTPOINT ?? '').split(/\r?\n/u)) {
			if (mount !== '') byMount.set(mount, record);
		}
	}
	const mmcTypes = new Map();
	const mmcNames = new Map();
	for (const line of String(mmcText ?? '').split(/\r?\n/u)) {
		const name = /\bNAME=([^\s]+)/u.exec(line)?.[1];
		const type = /\bTYPE=([^\s]+)/u.exec(line)?.[1];
		const deviceName = /\bDEVICE_NAME=(.+)$/u.exec(line)?.[1]?.trim();
		if (name !== undefined && type !== undefined) mmcTypes.set(name, type);
		if (name !== undefined && deviceName) mmcNames.set(name, deviceName);
	}
	const ignoredFilesystems = new Set([
		'tmpfs', 'devtmpfs', 'devfs', 'proc', 'sysfs', 'cgroup', 'cgroup2', 'pstore',
		'securityfs', 'debugfs', 'tracefs', 'configfs', 'fusectl', 'mqueue', 'hugetlbfs',
		'ramfs', 'autofs', 'binfmt_misc', 'squashfs'
	]);
	const storage = [];
	const seen = new Set();
	for (const line of String(usageText ?? '').split(/\r?\n/u)) {
		const match = /^(\S+)\s+(\S+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)%\s+(.+)$/u.exec(line.trim());
		if (match === null) continue;
		const [, source, filesystem, totalText, usedText, availableText, percentText, mount] = match;
		if (ignoredFilesystems.has(filesystem.toLowerCase())) continue;
		if (source.startsWith('/dev/loop') || Number(totalText) <= 0) continue;
		const mountRecord = byMount.get(mount) ?? null;
		const sourceName = source.replace(/^\/dev\//u, '');
		const deviceName = mountRecord?.NAME ?? sourceName;
		const diskName = parentDiskName(deviceName);
		const disk = byName.get(diskName) ?? byName.get(deviceName) ?? null;
		const resolvedSource = mountRecord?.NAME ? `/dev/${mountRecord.NAME}` : source;
		const kind = storageKind(resolvedSource, disk, mmcTypes.get(diskName), filesystem);
		const key = `${resolvedSource}:${mount}`;
		if (seen.has(key)) continue;
		seen.add(key);
		storage.push({
			id: key,
			source: resolvedSource,
			dfSource: source,
			disk: kind === '网络文件系统' ? null : diskName || null,
			mount,
			filesystem,
			kind,
			transport: disk?.TRAN || (diskName.startsWith('mmcblk') ? 'mmc' : null),
			removable: String(disk?.RM ?? '0') === '1',
			model: disk?.MODEL || mmcNames.get(diskName) || null,
			totalBytes: Number(totalText),
			usedBytes: Number(usedText),
			availableBytes: Number(availableText),
			usePercent: Number(percentText)
		});
	}
	return storage;
}

/** Read `key=value` from the CANN `version.cfg` content. */
export function parseVersionCfg(text) {
	const result = {};
	if (typeof text !== 'string') return result;
	for (const line of text.split(/\r?\n/)) {
		const match = /^([A-Za-z0-9_]+)\s*=\s*\[(.*)\]$/.exec(line.trim());
		if (match === null) continue;
		result[match[1]] = match[2].trim();
	}
	return result;
}

/** Extract `Version=...` style values from a driver/firmware version file. */
export function parseInfoFile(text) {
	const result = {};
	if (typeof text !== 'string') return result;
	for (const rawLine of text.split(/\r?\n/)) {
		const line = rawLine.replace(/^---\s*/, '').trim();
		const match = /^([A-Za-z][A-Za-z0-9 _./-]*?)\s*[:=]\s*(.+)$/.exec(line);
		if (match === null) continue;
		const key = match[1].trim().replace(/\s+/g, '');
		const value = match[2].trim();
		// `npu-smi` prints NA for an unpopulated field; that is "not stated",
		// which must stay unknown rather than become the string "NA".
		if (value !== '' && /^(?:N\/?A|UNKNOWN|NOT_FOUND)$/i.test(value) === false) result[key] = value;
	}
	return result;
}

/**
 * Assemble a facts report from probe sections.
 *
 * A fact is omitted entirely when it was not collected. That is the point: the
 * report distinguishes "this board says X" from "nobody looked".
 *
 * @param {object} sections - section map from {@link parseSections}.
 * @returns {object} facts plus the derived board/tier summary.
 */
export function buildEnvironmentReport(sections) {
	const facts = {};
	const set = (key, value, source, evidence, evidenceLabel = 'board-output') => {
		if (value === null || value === undefined || value === '') return;
		facts[key] = { value, source, evidence, evidenceLabel };
	};

	const os = parseOsRelease(sections.os_release);
	set(
		'os',
		[os.PRETTY_NAME ?? os.NAME, os.VERSION].filter(Boolean).join(' ').trim() || null,
		'os_release',
		os.PRETTY_NAME ?? null
	);
	set('osVersion', os.VERSION ?? null, 'os_release', os.VERSION ?? null);
	set('kernel', cleanLine(sections.kernel), 'kernel', cleanLine(sections.kernel));
	set('arch', cleanLine(sections.arch), 'arch', cleanLine(sections.arch));
	set('hostname', cleanLine(sections.hostname), 'hostname', cleanLine(sections.hostname));
	const primaryIp = parseIpAddress(sections.primary_ip);
	const fallbackIp = parseIpAddress(sections.ip_address);
	set('ipAddress', primaryIp ?? fallbackIp, 'primary_ip', cleanLine(sections.primary_ip) ?? cleanLine(sections.ip_address));
	set('probeTime', cleanLine(sections.date), 'date', cleanLine(sections.date));
	set('loginUser', cleanLine(sections.id), 'id', cleanLine(sections.id));
	set('boardModel', cleanLine(sections.dt_model)?.replace(/\u0000/g, '').trim() || null, 'dt_model', cleanLine(sections.dt_model));
	const macEntries = parseMacEntries(sections.mac).filter((entry) => isIdentityMacInterface(entry.iface));
	set('macAddress', parseMacSection(sections.mac), 'mac', cleanLine(sections.mac));
	if (macEntries.length > 1) {
		set('macAddresses', macEntries.map((entry) => entry.mac), 'mac', cleanLine(sections.mac));
		set('macInterfaces', macEntries, 'mac', cleanLine(sections.mac));
	}
	set(
		'machineId',
		cleanLine(sections.machine_id) === 'NOT_FOUND' ? null : cleanLine(sections.machine_id),
		'machine_id',
		cleanLine(sections.machine_id)
	);

	const devices = parseNpuSmiInfo(sections.npu_smi_info ?? sections.__raw__ ?? '');
	const device = devices[0] ?? null;
	const otherDevice = device === null ? detectAnyDevice(sections.npu_smi_info ?? sections.__raw__ ?? '') : null;
	if (device !== null) {
		set('soc', device.socVersion, 'npu_smi_info', device.rawLine);
		set('chipName', device.chip, 'npu_smi_info', device.rawLine);
		set('health', device.health, 'npu_smi_info', device.rawLine);
		if (device.temperatureC !== null) set('temperatureC', device.temperatureC, 'npu_smi_info', device.rawLine);
		if (device.powerW !== null) set('powerW', device.powerW, 'npu_smi_info', device.rawLine);
		if (device.memoryTotalMb !== null) {
			set('memoryUsedMb', device.memoryUsedMb, 'npu_smi_info', device.rawLine);
			set('memoryTotalMb', device.memoryTotalMb, 'npu_smi_info', device.rawLine);
		}
		facts.socTier = {
			value: TIERS[device.socVersion]?.tier ?? 'unknown',
			source: 'derived',
			evidence: `由 npu-smi 的芯片名 ${device.chip} 映射`,
			evidenceLabel: TIERS[device.socVersion] ? 'documented' : 'inferred'
		};
	} else if (otherDevice !== null) {
		// Recording the chip is what lets the scope check say "this is not a
		// 310B" instead of "nothing was detected".
		set('soc', otherDevice.socVersion, 'npu_smi_info', otherDevice.rawLine);
		set('chipName', otherDevice.chip, 'npu_smi_info', otherDevice.rawLine);
		facts.socTier = {
			value: 'unknown',
			source: 'derived',
			evidence: `${otherDevice.chip} 不在 310B1/310B4 映射内`,
			evidenceLabel: 'inferred'
		};
	}

	const npuSmiPath = cleanLine(sections.npu_smi_path);
	set('npuSmiPath', npuSmiPath === 'NOT_FOUND' ? null : npuSmiPath, 'npu_smi_path', npuSmiPath);
	set(
		'npuSmiVersion',
		findVersion(sections, ['npu_smi_version'], /(?:version|Ver\.?|npu-smi)\D{0,12}(\d+\.\d+(?:\.\d+)?)/i)?.value ?? null,
		'npu_smi_version',
		cleanLine(sections.npu_smi_version)
	);

	const cfg = parseVersionCfg(sections.cann_version_cfg);
	const cannInfo = parseInfoFile(sections.cann_version_info);
	const cannInfoVersion = firstMatchingValue(cannInfo, ['Version', 'version']);
	const toolkitVersion =
		cfg.runtime_running_version?.split(':').pop()?.trim() ??
		findVersion(sections, ['cann_version_info'], /runtime_running_version[^0-9]*(\d+\.\d+(?:\.\d+)?)/i)?.value ??
		cannInfoVersion;
	set(
		'cannVersion',
		toolkitVersion,
		cfg.runtime_running_version ? 'cann_version_cfg' : 'cann_version_info',
		cfg.runtime_running_version ?? cannInfoVersion
	);
	set('cannPackageVersion', cfg.version ?? null, 'cann_version_cfg', cfg.version ?? null);
	set(
		'cannLatestPath',
		cleanLine(sections.ascend_toolkit)?.startsWith('UNRESOLVED') === true ? null : cleanLine(sections.ascend_toolkit),
		'ascend_toolkit',
		cleanLine(sections.ascend_toolkit)
	);

	const info = parseInfoFile(sections.driver_version_info);
	const driverVersion =
		firstMatchingValue(info, ['Version', 'version', 'DriverVersion', 'DRIVER_VERSION', 'driverVersion']) ??
		findVersion(sections, ['npu_smi_board', 'npu_smi_info'], /Driver\s*Version\s*[:=]\s*([0-9][0-9A-Za-z.\-]*)/i)?.value ??
		findVersion(sections, ['npu_smi_info'], /npu-smi\s+\S+\s+Version:\s*([\w.-]+)/i)?.value ??
		null;
	set('driverVersion', driverVersion, firstMatchingValue(info, ['Version', 'version', 'DriverVersion', 'DRIVER_VERSION', 'driverVersion']) ? 'driver_version_info' : /Driver\s*Version/i.test(sections.npu_smi_board ?? '') ? 'npu_smi_board' : 'npu_smi_info', driverVersion);

	const firmwareInfo = parseInfoFile(sections.firmware_version_info);
	const firmwareVersion =
		firstMatchingValue(firmwareInfo, ['FirmwareVersion', 'firmware', 'Firmware', 'Version']) ??
		findVersion(sections, ['npu_smi_board', 'npu_smi_info'], /Firmware\s*Version\s*[:=]\s*([0-9][0-9A-Za-z.\-]*)/i)?.value ??
		null;
	// Kept only for old raw transcripts and explicit external evidence. The
	// default 310B probe no longer asks for firmware files: current boards do
	// not expose a reliable version to the unprivileged SSH user.
	set('firmwareVersion', firmwareVersion, 'firmware_version_info', firmwareInfo.FirmwareVersion ?? null);

	set(
		'ascendDriverPath',
		cleanLine(sections.ascend_driver)?.startsWith('UNRESOLVED') === true ? null : cleanLine(sections.ascend_driver),
		'ascend_driver',
		cleanLine(sections.ascend_driver)
	);

	set('ascendHomePath', envValue(sections, 'env', 'ASCEND_HOME_PATH'), 'env', envValue(sections, 'env', 'ASCEND_HOME_PATH'));
	set('toolkitHome', envValue(sections, 'env', 'ASCEND_TOOLKIT_HOME'), 'env', envValue(sections, 'env', 'ASCEND_TOOLKIT_HOME'));
	if (cleanLine(sections.env) !== null) {
		const ldLibraryPath = envValue(sections, 'env', 'LD_LIBRARY_PATH');
		if (ldLibraryPath !== null) set('ldLibraryPathSet', true, 'env', 'LD_LIBRARY_PATH');
		const pythonNoUserSite = envValue(sections, 'env', 'PYTHONNOUSERSITE');
		if (pythonNoUserSite !== null) set('pythonNoUserSite', pythonNoUserSite, 'env', pythonNoUserSite);
	}
	const setEnvText = cleanLine(sections.set_env);
	if (setEnvText !== null) set('setEnvPresent', /PRESENT/.test(setEnvText), 'set_env', setEnvText);
	set('condaPrefix', envValue(sections, 'conda', 'CONDA_PREFIX'), 'conda', envValue(sections, 'conda', 'CONDA_PREFIX'));
	set('condaEnv', envValue(sections, 'conda', 'CONDA_DEFAULT_ENV'), 'conda', envValue(sections, 'conda', 'CONDA_DEFAULT_ENV'));

	const ascendEnvText = (sections.ascend_env ?? '').trim();
	const ascendEnvPresent = /^present=true$/m.test(ascendEnvText);
	const ascendEnvIsolated = /^isolated=true$/m.test(ascendEnvText);
	const ascendEnvPolicyIsolated = /^policy_isolated=true$/m.test(ascendEnvText);
	const ascendEnvAcl = envValue(sections, 'ascend_env', 'acl');
	const ascendEnvAclruntime = envValue(sections, 'ascend_env', 'aclruntime');
	const ascendEnvMindsporeContext = envValue(sections, 'ascend_env', 'mindspore_context');
	if (/^present=(true|false)$/m.test(ascendEnvText)) {
		set('ascendEnvPresent', ascendEnvPresent, 'ascend_env', ascendEnvText, 'board-output');
	}
	if (ascendEnvPresent) {
		set('ascendEnvPrefix', envValue(sections, 'ascend_env', 'prefix'), 'ascend_env');
		set('ascendEnvPython', envValue(sections, 'ascend_env', 'executable'), 'ascend_env');
		set('ascendEnvVersion', envValue(sections, 'ascend_env', 'version'), 'ascend_env');
		set('ascendEnvAbi', envValue(sections, 'ascend_env', 'abi'), 'ascend_env');
		set('ascendEnvIsolated', ascendEnvIsolated, 'ascend_env');
		if (/^policy_isolated=(true|false)$/m.test(ascendEnvText)) set('ascendEnvPolicyIsolated', ascendEnvPolicyIsolated, 'ascend_env');
		for (const key of ['name', 'acl_path', 'cann_active']) {
			const field = { name: 'ascendEnvName', acl_path: 'ascendEnvAclPath', cann_active: 'ascendEnvCannActive' }[key];
			set(field, envValue(sections, 'ascend_env', key), 'ascend_env');
		}
		set('ascendEnvAclImport', ascendEnvAcl, 'ascend_env');
		set('ascendEnvAclruntime', ascendEnvAclruntime, 'ascend_env');
		set('ascendEnvMindsporeContext', ascendEnvMindsporeContext, 'ascend_env');
		set('ascendEnvPackages', envValue(sections, 'ascend_env', 'packages'), 'ascend_env');
		set('ascendEnvImports', envValue(sections, 'ascend_env', 'imports'), 'ascend_env');
		set('ascendEnvOptionalImports', envValue(sections, 'ascend_env', 'optional_imports'), 'ascend_env');
	}

	const pythonText = sections.python ?? '';
	set('pythonExecutable', envValue(sections, 'python', 'executable'), 'python', pythonText.split('\n')[0] ?? null);
	set('pythonVersion', envValue(sections, 'python', 'version'), 'python', pythonText.split('\n')[1] ?? null);
	const aclText = (sections.acl_import ?? '').trim();
	const atcText = cleanLine(sections.atc_version);
	const atcVersionText = (sections.atc_version ?? '').match(
		/(?:ATC[^\n]*?|version\s*[:=]?\s*)(\d+\.\d+(?:\.\d+)?)/i
	)?.[1] ?? null;
	set('atcVersion', atcVersionText, 'atc_version', atcText);
	set('atcOnPath', atcText !== null && !/not on PATH/.test(atcText), 'atc_version', atcText);

	// A shell that has not sourced CANN is not evidence against the board, so the
	// sourced result decides the verdict and the raw shell result is kept beside
	// it. `aclImportBare` records the false negative instead of hiding it.
	const aclSourcedText = (sections.acl_import_sourced ?? '').trim();
	const aclSourcedOk = /PyACL import: ok|acl: ok/.test(aclSourcedText);
	const aclBareOk = /PyACL import: ok|acl: ok/.test(aclText);
	if (aclSourcedText !== '') {
		set(
			'aclImportSourced',
			aclSourcedOk ? 'ok' : 'failed',
			'acl_import_sourced',
			aclSourcedText,
			'board-output'
		);
		set('aclImportBare', aclBareOk ? 'ok' : 'failed', 'acl_import', aclText, 'board-output');
		facts.aclImport = {
			value: aclSourcedOk ? 'ok' : 'failed',
			source: 'acl_import_sourced',
			evidence: aclSourcedText,
			evidenceLabel: 'board-output'
		};
		if (!aclBareOk && aclSourcedOk) {
			facts.aclImportNote = {
				value: '裸 SSH 环境未 source CANN，source 后 import acl 成功：这是 shell 环境差异，不是板卡缺陷。',
				source: 'derived',
				evidence: 'shell-environment-only',
				evidenceLabel: 'inferred'
			};
		}
	} else {
		if (aclText !== '') {
			set('aclImport', aclBareOk ? 'ok' : 'failed', 'acl_import', aclText, 'board-output');
		}
	}

	const atcSourcedText = cleanLine(sections.atc_version_sourced);
	if (atcSourcedText !== null && !/set_env\.sh 未找到/.test(atcSourcedText)) {
		const atcPath = /^path=(.+)$/m.exec(sections.atc_version_sourced ?? '')?.[1]?.trim() ?? null;
		const versionText = (sections.atc_version_sourced ?? '')
			.split(/\r?\n/)
			.map((line) => line.trim())
			.find((line) => line.startsWith('path=') === false && line !== '');
		const parsedAtcVersion = (sections.atc_version_sourced ?? '').match(
			/(?:ATC[^\n]*?|version\s*[:=]?\s*)(\d+\.\d+(?:\.\d+)?)/i
		)?.[1] ?? null;
		// `atc --version` fails on some CANN builds; the resolved executable is
		// then the version-independent evidence that ATC is installed.
		if (parsedAtcVersion !== null) {
			set('atcVersion', parsedAtcVersion, 'atc_version_sourced', versionText ?? atcPath);
		}
		set('atcPath', atcPath, 'atc_version_sourced', atcPath);
		set('atcOnPath', atcPath !== null, 'atc_version_sourced', atcPath ?? atcSourcedText);
	} else if (aclSourcedText === '' && atcText !== null && /not on PATH/.test(atcText)) {
		set(
			'atcEnvironmentNote',
			{ value: 'atc 只在 source set_env.sh 后可见。', source: 'derived' },
			'atc_version',
			atcText
		);
	}

	const deviceText = (sections.devices ?? '').trim();
	if (deviceText !== '') {
		set('deviceNodes', /\/dev\/davinci/.test(deviceText) ? 'present' : 'not-found', 'devices', cleanLine(deviceText));
	}
	const moduleText = (sections.modules ?? '').trim();
	if (moduleText !== '') {
		set(
			'kernelModules',
			/NO_MATCH_OR_PERMISSION/.test(moduleText) ? 'not-listed' : 'listed',
			'modules',
			cleanLine(moduleText)
		);
	}

	const deviceBlock = (name) => {
		const raw = sections[name];
		if (typeof raw !== 'string' || raw.trim() === '') return null;
		const value = cleanBlock(raw, 80);
		if (value === null || /^NOT_FOUND\b/.test(value)) return 'not-found';
		return value;
	};
	const soundCards = deviceBlock('sound_cards');
	if (soundCards !== null) set('soundCards', soundCards, 'sound_cards', cleanLine(sections.sound_cards));
	const audioPlayback = deviceBlock('audio_playback');
	if (audioPlayback !== null) set('audioPlayback', audioPlayback, 'audio_playback', cleanLine(sections.audio_playback));
	const audioCapture = deviceBlock('audio_capture');
	if (audioCapture !== null) set('audioCapture', audioCapture, 'audio_capture', cleanLine(sections.audio_capture));
	const audioSinks = deviceBlock('audio_sinks');
	if (audioSinks !== null) set('audioSinks', audioSinks, 'audio_sinks', cleanLine(sections.audio_sinks));
	const audioSources = deviceBlock('audio_sources');
	if (audioSources !== null) set('audioSources', audioSources, 'audio_sources', cleanLine(sections.audio_sources));
	const pulseCards = deviceBlock('pulse_cards');
	if (pulseCards !== null) set('pulseCards', pulseCards, 'pulse_cards', cleanLine(sections.pulse_cards));
	const pulseCardDetails = deviceBlock('pulse_card_details');
	if (pulseCardDetails !== null) set('pulseCardDetails', pulseCardDetails, 'pulse_card_details', cleanLine(sections.pulse_card_details));
	const bluetoothController = deviceBlock('bluetooth_controller');
	if (bluetoothController !== null) set('bluetoothController', bluetoothController, 'bluetooth_controller', cleanLine(sections.bluetooth_controller));
	const bluetoothDevices = deviceBlock('bluetooth_devices');
	if (bluetoothDevices !== null) set('bluetoothDevices', bluetoothDevices, 'bluetooth_devices', cleanLine(sections.bluetooth_devices));
	const bluetoothInfo = deviceBlock('bluetooth_info');
	if (bluetoothInfo !== null) set('bluetoothInfo', bluetoothInfo, 'bluetooth_info', cleanLine(sections.bluetooth_info));
	const usbDevices = deviceBlock('usb_devices');
	if (usbDevices !== null) set('usbDevices', usbDevices, 'usb_devices', cleanLine(sections.usb_devices));
	const videoDevices = deviceBlock('video_devices');
	if (videoDevices !== null) set('videoDevices', videoDevices, 'video_devices', cleanLine(sections.video_devices));
	const videoDetails = deviceBlock('video_details');
	if (videoDetails !== null) set('videoDetails', videoDetails, 'video_details', cleanLine(sections.video_details));
	const videoFormats = deviceBlock('video_formats');
	if (videoFormats !== null) set('videoFormats', videoFormats, 'video_formats', cleanLine(sections.video_formats));
	const storage = parseStorageFacts(sections.storage_devices, sections.storage_usage, sections.storage_mmc);
	if (Object.hasOwn(sections, 'storage_usage')) {
		set(
			'storage',
			storage,
			'storage_usage',
			storage.map((item) => `${item.kind} ${item.mount} ${item.totalBytes}/${item.availableBytes}`).join('; ')
		);
	}

	return {
		facts,
		devices,
		board: device === null ? null : {
			soc: device.socVersion,
			chip: device.chip,
			tier: TIERS[device.socVersion]?.tier ?? 'unknown',
			tierEvidence: TIERS[device.socVersion] === undefined ? 'inferred' : 'documented',
			health: device.health,
			temperatureC: device.temperatureC,
			powerW: device.powerW,
			memoryUsedMb: device.memoryUsedMb,
			memoryTotalMb: device.memoryTotalMb,
			storage
		},
		scope: assessBoardScope({
			facts,
			board: device !== null ? { chip: device.chip } : otherDevice === null ? null : { chip: otherDevice.chip }
		}),
		sections,
		missingCore: ['soc', 'cannVersion', 'driverVersion'].filter((key) => facts[key] === undefined)
	};
}

/**
 * Detect a device row for any accelerator, not just 310B.
 *
 * `parseNpuSmiInfo` deliberately only accepts `310B*` rows because its fields
 * feed 310B-specific advice. The scope check still needs to see what chip is
 * really installed, so this reader accepts any chip token in the first column
 * of a healthy `npu-smi info` row and normalizes the common Ascend spelling.
 *
 * @param {string} text - `npu-smi info` output.
 * @returns {object|null} first device row with `chip`, `socVersion` and `rawLine`.
 */
export function detectAnyDevice(text) {
	if (typeof text !== 'string') return null;
	for (const line of text.split(/\r?\n/)) {
		const named = /^\s*Ascend\s*(\d{3}[A-Za-z0-9-]*)\b/i.exec(line);
		if (named) return { chip: named[1], socVersion: 'Ascend' + named[1], rawLine: line.trim() };
		if (!/\b(?:OK|Alarm|Warning|Critical)\b/.test(line)) continue;
		const cells = line
			.split('|')
			.map((cell) => cell.trim())
			.filter((cell) => cell !== '');
		const head = cells[0] ?? '';
		const match = /^\d+\s+([A-Za-z0-9][A-Za-z0-9._-]*)$/.exec(head);
		if (match === null) continue;
		const chip = match[1];
		// The 310B rows are parsed with their metrics elsewhere.
		if (/^310B/i.test(chip)) continue;
		const socVersion = /^Ascend/i.test(chip)
			? chip
			: /^\d{3}[A-Za-z]\d?$/.test(chip) || /^\d{3}[A-Za-z]/.test(chip)
				? `Ascend${chip}`
				: chip;
		return { chip, socVersion, rawLine: line.trim() };
	}
	return null;
}

/** First value whose key matches one of the requested names. */
function firstMatchingValue(info, names) {
	for (const name of names) {
		if (typeof info[name] === 'string' && info[name].trim() !== '') return info[name].trim();
	}
	return null;
}

/** Trim a text block down to its first meaningful line. */
export function cleanLine(text) {
	if (typeof text !== 'string') return null;
	const line = text
		.split(/\r?\n/)
		.map((item) => item.trim())
		.find((item) => item !== '');
	return line ?? null;
}

/** Keep a bounded, human-readable multi-line device listing. */
export function cleanBlock(text, maxLines = 80) {
	if (typeof text !== 'string') return null;
	const lines = text
		.replace(/\r/gu, '')
		.split('\n')
		.map((line) => line.trimEnd())
		.filter((line) => line.trim() !== '');
	return lines.length === 0 ? null : lines.slice(0, maxLines).join('\n');
}

/**
 * Parse probe output end to end.
 *
 * @param {string} text - probe stdout, saved snapshot, or transcript.
 * @returns {object} environment report.
 */
export function parseProbeOutput(text) {
	return buildEnvironmentReport(parseSections(text));
}
