import { existsSync, readFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { join, resolve } from 'node:path';
import { parse } from 'yaml';

export const REMOTE_WORKSPACE_ROOT = '/home/HwHiAiUser/Ascend310B';

const SAFE_TARGET_ID = /^[a-z0-9][a-z0-9_-]{0,63}$/iu;
const SAFE_HOST = /^[A-Za-z0-9._-]{1,253}$/u;

function nonEmptyString(value, label) {
	if (typeof value !== 'string' || value.trim() === '') throw new Error(`${label} 必须是非空字符串。`);
	return value.trim();
}

function normalizeTarget(value) {
	if (value === null || typeof value !== 'object' || Array.isArray(value)) throw new Error('target 必须是对象。');
	const id = nonEmptyString(value.id, 'target.id');
	if (!SAFE_TARGET_ID.test(id)) throw new Error(`target.id 不安全：${id}`);
	const host = nonEmptyString(value.host, `target ${id}.host`);
	if (id === 'local' || /^(localhost\.?|127\..*|0\.0\.0\.0)$/i.test(host)) throw new Error('不允许使用本机作为目标板。');
	if (host.startsWith('-') || !SAFE_HOST.test(host)) throw new Error(`target ${id}.host 含有不允许的字符。`);
	const user = nonEmptyString(value.user, `target ${id}.user`);
	if (user !== 'HwHiAiUser') throw new Error(`target ${id}.user 必须是 HwHiAiUser。`);
	const workdir = nonEmptyString(value.workdir, `target ${id}.workdir`).replace(/\/+$/u, '');
	if (workdir !== REMOTE_WORKSPACE_ROOT) {
		throw new Error(`target ${id}.workdir 必须严格为 ${REMOTE_WORKSPACE_ROOT}。`);
	}
	const port = value.port === undefined ? 22 : Number(value.port);
	if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error(`target ${id}.port 无效。`);
	const identityFile = value.identityFile == null ? undefined : nonEmptyString(value.identityFile, 'identityFile');
	if (value.autoSshKeySetup !== undefined && typeof value.autoSshKeySetup !== 'boolean') throw new Error('target.autoSshKeySetup 必须为布尔值。');
	if (value.sshLogin !== undefined && (value.sshLogin !== 'orangepi-aipro-8t-factory' || value.autoSshKeySetup !== true)) {
		throw new Error('target.sshLogin 仅支持已启用自动公钥登记的 orangepi-aipro-8t-factory。');
	}
	const mac = value.mac == null ? undefined : nonEmptyString(value.mac, 'target.mac').toLowerCase().replaceAll('-', ':');
	if (mac !== undefined && !/^(?:[0-9a-f]{2}:){5}[0-9a-f]{2}$/.test(mac)) throw new Error('target.mac 格式无效。');
	return Object.freeze({ id, label: typeof value.label === 'string' ? value.label.trim() || id : id, host, user, port, workdir, identityFile, mac, autoSshKeySetup: value.autoSshKeySetup === true, sshLogin: value.sshLogin });
}

export function normalizeConfig(value) {
	if (value === null || typeof value !== 'object' || Array.isArray(value)) throw new Error('配置根节点必须是对象。');
	if (!Array.isArray(value.targets) || (!value.targets.length && !value.serialPort && !value.discoveryCidrs?.length)) throw new Error('配置必须包含至少一个 SSH target。');
	const targets = value.targets.map(normalizeTarget);
	const ids = new Set(targets.map((target) => target.id));
	if (ids.size !== targets.length) throw new Error('target.id 不能重复。');
	const defaultTarget = value.defaultTarget === undefined ? null : nonEmptyString(value.defaultTarget, 'defaultTarget');
	if (defaultTarget !== null && !ids.has(defaultTarget)) throw new Error(`defaultTarget 未出现在 targets 中：${defaultTarget}`);
	const repoRoot = value.repoRoot === undefined ? null : nonEmptyString(value.repoRoot, 'repoRoot');
	const serialPort = value.serialPort == null ? null : nonEmptyString(value.serialPort, 'serialPort');
	if (serialPort && !/^(?:COM[1-9]\d*|\/dev\/(?:tty[A-Za-z0-9._-]+))$/i.test(serialPort)) throw new Error('必须指定单一串口。');
	const discoveryCidrs = value.discoveryCidrs ?? [];
	if (!Array.isArray(discoveryCidrs) || discoveryCidrs.some(c => typeof c !== 'string' || !/^(?:10\.|192\.168\.|172\.(?:1[6-9]|2\d|3[01])\.)[\d.]+\/(?:2[4-9]|30)$/.test(c))) throw new Error('请配置获准的私有实验网段（/24 至 /30）。');
	const credentialTarget = value.credentialTarget ?? null;
	if (credentialTarget !== null && !ids.has(credentialTarget)) throw new Error('credentialTarget 未配置。');
	const dshProfile = value.dshProfile == null ? null : resolve(nonEmptyString(value.dshProfile, 'dshProfile'));
	const onboarding = value.onboarding ?? null;
	if (onboarding !== null && (!discoveryCidrs.includes(onboarding.cidr) || !Array.isArray(onboarding.macPrefixes) ||
		!onboarding.macPrefixes.length || onboarding.macPrefixes.some(prefix => typeof prefix !== 'string' || !/^(?:[a-f0-9]{2}:){2}[a-f0-9]{2}$/i.test(prefix)))) {
		throw new Error('onboarding 必须指定已授权的 discoveryCidrs 网段和网口 MAC 前缀。');
	}
	if (onboarding?.pipIndex !== undefined && (typeof onboarding.pipIndex !== 'string' || !/^https:\/\/[a-z0-9.-]+\/(?:[a-z0-9._-]+\/)*simple\/?$/i.test(onboarding.pipIndex))) {
		throw new Error('onboarding.pipIndex 必须是无凭据的 HTTPS Python 软件包索引。');
	}
	return Object.freeze({ repoRoot, defaultTarget, targets, serialPort, discoveryCidrs, credentialTarget, dshProfile, onboarding });
}

export function readDshProfile(path) {
	let entries;
	try {
		entries = parse(readFileSync(path, 'utf8'));
	} catch {
		throw new Error('无法读取 DSH profile，请检查本地路径和 YAML 格式。');
	}
	const config = entries?.find?.(entry => entry?.id === 'dsh-plugin-ascend310b-debug')?.config;
	if (!config || !Array.isArray(config.targets)) throw new Error('DSH profile 缺少昇腾310B调试配置。');
	return config;
}

// Only expose connection settings. Credentials are read separately by privileged actions.
export function importDshProfile(config) {
	if (!config.dshProfile) return config;
	const shared = readDshProfile(config.dshProfile);
	const sharedIds = new Set(shared.targets.map(target => target.id));
	const additionalTargets = (config.targets ?? []).filter(target => !sharedIds.has(target.id));
	return {
		...config,
		repoRoot: shared.repoRoot ?? config.repoRoot,
		defaultTarget: shared.defaultTarget ?? config.defaultTarget,
		targets: [...shared.targets, ...additionalTargets],
		serialPort: /^(?:COM[1-9]\d*|\/dev\/tty[A-Za-z0-9._-]+)$/i.test(shared.serial?.port ?? '') ? shared.serial.port : config.serialPort,
	};
}

export function defaultConfigPath() {
	return join(homedir(), '.ascend310b-debug', 'config.json');
}

export function loadConfig(path = process.env.ASCEND310B_CONFIG ?? defaultConfigPath()) {
	if (typeof path !== 'string' || path.trim() === '') {
		throw new Error(`配置路径为空；请设置 ASCEND310B_CONFIG，或创建 ${defaultConfigPath()}。`);
	}
	const configPath = resolve(path);
	if (!existsSync(configPath)) throw new Error(`找不到配置文件：${configPath}`);
	try {
		return normalizeConfig(importDshProfile(JSON.parse(readFileSync(configPath, 'utf8'))));
	} catch (error) {
		throw new Error(`无法读取 ASCEND310B_CONFIG：${String(error?.message ?? error)}`);
	}
}

export function resolveTarget(config, selected = undefined) {
	if (!config.targets.length) throw new Error("请先配置 SSH 目标。");
	const selector = typeof selected === 'string' && selected.trim() !== '' ? selected.trim() : config.defaultTarget;
	if (selector !== null && selector !== undefined) {
		const target = config.targets.find((candidate) => candidate.id === selector);
		if (target === undefined) throw new Error(`没有名为 ${selector} 的 target。`);
		return target;
	}
	if (config.targets.length === 1) return config.targets[0];
	throw new Error('配置了多块开发板，请在调用中显式传入 target。');
}
