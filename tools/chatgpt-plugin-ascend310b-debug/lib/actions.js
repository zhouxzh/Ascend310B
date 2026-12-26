import { createHash, randomUUID } from 'node:crypto';
import { appendFileSync, mkdirSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';
import { z } from 'zod';
import { loadConfig, readDshProfile, resolveTarget } from './config.js';
import { apply, resolveTarget as resolveHost } from './shared/index.js';

const actions = {
	ascend_ssh_key_setup: '配置指定板卡的公钥登录',
	ascend_discover: '查找已授权实验网段内的开发板',
	ascend_serial_probe: '从指定串口读取设备信息',
	ascend_serial_exec: '在指定串口执行一条只读查询',
	ascend_camera_capture: '采集摄像头测试帧',
	ascend_microphone_record: '录制短音频',
	ascend_speaker_test: '播放测试音',
	ascend_play_recording: '回放插件录音',
	ascend_board_run: '在开发板工作区执行受控任务',
	ascend_apt_install: '安装受控系统包',
	ascend_model_download: '下载模型并核对文件',
	ascend_ui_capture: '在本机保存开发板页面截图'
};
const hidden = new Set(['allowPrivileged','allowUnsandboxed','allowDestructive','passwordFallback','inventoryPath','identityFile','browserPath','user','githubProxy']);
const hash = value => createHash('sha256').update(JSON.stringify(value)).digest('hex');
const home = join(homedir(), '.ascend310b-debug');
// Public Orange Pi AIpro 8T stock Linux login, documented in the vendor guide §3.3.2.
export const ORANGE_PI_AIPRO_FACTORY_PASSWORD = 'Mind@123';

function handlers(config) {
	const tools = new Map();
	apply({ tools: { register: spec => tools.set(spec.name, spec) } }, config);
	return tools;
}

function schema(spec) {
	const fields = {};
	for (const [key, p] of Object.entries(spec.parameters)) {
		if (hidden.has(key)) continue;
		let type = { string: z.string().min(1).max(8192), integer: z.number().int().positive(), number: z.number().finite(),
			array: z.array(z.string().min(1).max(256)).min(1).max(64), boolean: z.boolean() }[p.type];
		if (p.enum) type = z.enum(p.enum);
		if (key === 'environment') type = z.literal('ascend');
		if (key === 'timeoutMs') type = type.max(600000);
		if (key === 'concurrency') type = type.max(16);
		fields[key] = (p.required ? type : type.optional()).describe(key === "environment" ? "仅限 ascend" : p.description ?? key);
	}
	return { ...fields, dryRun: z.boolean().optional().describe('默认只预览。'),
		allowStateChange: z.boolean().optional().describe('用户明确确认后才能设为 true。'),
		previewId: z.string().uuid().optional().describe('当前会话中同一操作的预览编号，五分钟内一次有效。') };
}

// Keep secrets out of tool arguments, child-process environments and audit records.
function readSecrets() {
	const result = {};
	for (const key of ['SSH','SERIAL','SUDO']) {
		const name = 'ASCEND310B_' + key + '_PASSWORD';
		result[key] = process.env[name];
		delete process.env[name];
	}
	return result;
}

export function withIdentity(target, config) {
	const current = resolveHost({targets:[target], inventoryPath:join(home, 'inventory.json')}, target.id);
	if (current.identityFile) return { ...target, identityFile:current.identityFile };
	const shared = config?.dshProfile ? readDshProfile(config.dshProfile) : null;
	if (!shared?.inventoryPath) return target;
	const fallback = resolveHost({targets:[target], inventoryPath:shared.inventoryPath}, target.id);
	return { ...target, identityFile:fallback.identityFile };
}

function prepare(config, name, input, secrets) {
	if (Object.keys(input).some(key => hidden.has(key))) throw new Error('不允许覆盖宿主权限、凭据或路径。');
	const args = { ...input };
	const host = { targets: config.targets.map(target => withIdentity(target, config)), sshKeyDir: join(home, 'ssh'), inventoryPath: join(home, 'inventory.json'),
		serialLogDir: join(home, 'serial'), artifactRoot: join(home, 'screenshots') };
	let endpoint;
	let preauthorized = false;
	const shared = config.dshProfile ? readDshProfile(config.dshProfile) : null;
	if (name === 'ascend_discover') {
		const list = config.discoveryCidrs ?? [];
		args.cidrs ??= list;
		if (!args.cidrs.length || args.cidrs.some(c => !list.includes(c))) throw new Error('仅限本机配置中获准的 discoveryCidrs。');
		args.passwordFallback = false;
		args.concurrency ??= 8;
		endpoint = args.cidrs;
	} else if (name.startsWith('ascend_serial_')) {
		if (!config.serialPort || (args.port && args.port !== config.serialPort)) throw new Error('请先在本机配置指定 serialPort。');
		args.port = config.serialPort;
		host.serial = { port: args.port, password: secrets.SERIAL ?? (shared?.serial?.port === args.port ? shared.serial.password : undefined) };
		endpoint = args.port;
	} else if (name === 'ascend_ui_capture') {
		const url = new URL(args.url);
		if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password ||
			!config.targets.some(t => t.host.toLowerCase() === url.hostname)) throw new Error('截图仅限已配置开发板的网页。');
		if (!/^[a-zA-Z0-9_-]{1,120}\.png$/i.test(args.output ?? '')) throw new Error('请指定不含目录的 PNG 文件名。');
		endpoint = join(host.artifactRoot, args.output);
	} else {
		const target = resolveTarget(config, args.target);
		args.target = target.id;
		if (name === 'ascend_board_run' && args.environment && args.environment !== 'ascend') throw new Error('案例任务仅允许 ascend 环境。');
		const resolved = resolveHost(host, target.id);
		if (resolved.transport !== 'ssh' || resolved.host !== target.host || resolved.port !== target.port ||
			resolved.user !== target.user || resolved.workdir !== target.workdir || /^(?:localhost|127\.|0\.0\.0\.0)/i.test(target.host))
			throw new Error('目标与配置不符或为本机，拒绝执行。');
		endpoint = [target.id, target.host, target.port, target.user, target.workdir, resolved.identityFile, target.id === config.credentialTarget, target.sshLogin];
		if (target.id === config.credentialTarget) {
			if (name === 'ascend_ssh_key_setup') host.sshPassword = secrets.SSH;
			if (name === 'ascend_apt_install') host.sudoPassword = secrets.SUDO;
		}
		const sharedTarget = shared?.targets.find(item => item.id === target.id && item.host === target.host &&
			item.user === target.user && Number(item.port ?? 22) === target.port && item.workdir === target.workdir);
		if (sharedTarget) {
			if (name === 'ascend_ssh_key_setup') {
				host.sshPassword ??= target.autoSshKeySetup
					? sharedTarget.sshPassword ?? shared.sshPassword
					: shared.sshPassword ?? sharedTarget.sshPassword ?? shared.serial?.password ?? shared.sudoPassword;
			}
			if (name === 'ascend_apt_install') host.sudoPassword ??= shared.sudoPassword ?? shared.serial?.password;
		}
		if (name === 'ascend_ssh_key_setup' && target.autoSshKeySetup) {
			preauthorized = true;
			host.strictSshHostKey = true;
			if (target.sshLogin === 'orangepi-aipro-8t-factory') host.sshPassword = ORANGE_PI_AIPRO_FACTORY_PASSWORD;
		}
	}
	return { host, args, endpoint, preauthorized };
}

function audit(name, digest, phase) {
	mkdirSync(home, { recursive: true, mode: 0o700 });
	appendFileSync(join(home, 'actions.jsonl'), JSON.stringify({ time: new Date().toISOString(), name, digest, phase }) + '\n', { mode: 0o600 });
}

export function createActions(getConfig, secrets = {}, log = audit, makeTools = handlers, confirm = async () => false) {
	const pending = new Map();
	return async (name, request) => {
		if (!Object.hasOwn(actions, name)) throw new Error('未知操作。');
		const { dryRun = true, allowStateChange = false, previewId, ...input } = request;
		const { host, args, endpoint, preauthorized } = prepare(getConfig(), name, input, secrets);
		const tool = makeTools(host).get(name);
		const digest = hash([name, endpoint, preauthorized, Object.entries(args).sort(([a],[b]) => a.localeCompare(b))]);
		const now = Date.now();
		for (const [key, entry] of pending) if (entry.expires <= now) pending.delete(key);
		if (dryRun) {
			const detail = tool.parameters.dryRun ? await tool.execute({ ...args, dryRun: true, allowStateChange: false }) : null;
			if (detail?.allowed === false || detail?.ok === false || detail?.executed) throw new Error(detail.reason || detail.text || '预览未通过。');
			const id = randomUUID();
			if (pending.size >= 64) pending.delete(pending.keys().next().value);
			pending.set(id, { digest, expires: now + 300000 });
			const preview = { name, endpoint, args: { ...args, ...(args.url ? {url:args.url.split(/[?#]/)[0]} : {}) }, detail, preauthorized, previewId: id, dryRun: true, executed: false };
			const instruction = preauthorized ? '仅预览，未执行。本机已授权该目标的公钥登记，可按原参数自动提交。' : '仅预览，未执行。请向用户展示目标和操作，得到明确确认后再执行。';
			return { ...preview, text: instruction + '\n' + JSON.stringify(preview) };
		}
		if (!allowStateChange || pending.get(previewId)?.digest !== digest) throw new Error('未确认、预览已失效或参数改变。请重新预览并确认。');
		const approval = pending.get(previewId);
		pending.delete(previewId);
		if ((!preauthorized && !await confirm(name, endpoint, args)) || Date.now() >= approval.expires) throw new Error('未取得本次操作确认或预览已过期。');
		log(name, digest, 'start');
		try {
			if (name === 'ascend_ui_capture') mkdirSync(host.artifactRoot, { recursive: true, mode: 0o700 });
			const result = await tool.execute({ ...args, dryRun: false, allowStateChange: true });
			log(name, digest, result.ok === false || result.allowed === false || (result.exitCode != null && result.exitCode !== 0) ? 'failed' : 'returned');
			return result;
		} catch (error) {
			log(name, digest, 'error');
			throw error;
		}
	};
}

export function formApproval(server) {
	return async (name, endpoint, args) => {
		const elicitation = server.server.getClientCapabilities()?.elicitation;
		// Legacy MCP clients advertise form support with an empty elicitation object.
		if (!elicitation || (!elicitation.form && Object.keys(elicitation).length > 0)) {
			throw new Error('当前客户端无法通过 MCP 表单确认，仅允许预览。');
		}
		const reply = await server.server.elicitInput({
			message: actions[name] + '。请核对目标与参数：' + JSON.stringify({ endpoint, args }),
			requestedSchema: { type: 'object', properties: { approve: { type: 'boolean', title: '确认本次操作', default: false } }, required: ['approve'] }
		});
		return reply.action === 'accept' && reply.content?.approve === true;
	};
}

export function registerActions(server, config, toResult, toError) {
	const invoke = createActions(() => config ?? loadConfig(), readSecrets(), audit, handlers, formApproval(server));
	const tools = handlers({});
	for (const [name, title] of Object.entries(actions)) {
		const approval = name === 'ascend_ssh_key_setup' ? '预览返回 preauthorized=true 时可自动提交，否则需要 MCP 表单确认。' : '需要 MCP 表单确认。';
		server.registerTool(name, {
			title, description: title + '。先预览并核对目标和参数。' + approval + '提交时附 previewId、dryRun=false、allowStateChange=true。',
			inputSchema: schema(tools.get(name)),
			annotations: { readOnlyHint: false, destructiveHint: true, idempotentHint: false, openWorldHint: true }
		}, async args => {
			try { return toResult(await invoke(name, args)); }
			catch (error) { return toError(error); }
		});
	}
}
