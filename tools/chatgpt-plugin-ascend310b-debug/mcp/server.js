import { pathToFileURL } from 'node:url';
import { createServer } from 'node:http';
import { randomUUID } from 'node:crypto';

import { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import { StdioServerTransport } from '@modelcontextprotocol/sdk/server/stdio.js';
import { StreamableHTTPServerTransport } from '@modelcontextprotocol/sdk/server/streamableHttp.js';
import { z } from 'zod';

import { loadConfig, resolveTarget } from '../lib/config.js';
import { buildDebugPlan } from '../lib/plan.js';
import { parseProbe, probeScript, renderProbeReport } from '../lib/probe.js';
import { validateReadOnlyCommand } from '../lib/safety.js';
import { searchSamples } from '../lib/samples.js';
import { runSshScript } from '../lib/transport.js';

import { registerActions, withIdentity } from '../lib/actions.js';
import { onboardAipro8t } from '../lib/onboarding.js';

const MCP_PATH = '/mcp';
const DEFAULT_PORT = 8787;

function isLoopback(host) {
	return host === '127.0.0.1' || host === '::1' || host === 'localhost';
}

function readPort(value) {
	const port = Number(value ?? DEFAULT_PORT);
	if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error('PORT 必须是 1 到 65535 的整数。');
	return port;
}

function toResult(value) {
	const text = value?.text ?? JSON.stringify(value);
	return { structuredContent: value, content: [{ type: 'text', text }] };
}

function toError(error) {
	return { isError: true, content: [{ type: 'text', text: `工具执行失败：${String(error?.message ?? error)}` }] };
}

async function probe(config, { target: selectedTarget, case: caseId = null, rawText, timeoutMs } = {}) {
	if (rawText !== undefined) {
		if (!rawText.trim()) throw new Error('离线记录为空，请提供完整文本。');
		const parsed = parseProbe(rawText, caseId);
		return { ok: true, source: 'rawText', target: null, ...parsed, text: renderProbeReport(parsed) };
	}
	const effectiveConfig = config ?? loadConfig();
	const target = resolveTarget(effectiveConfig, selectedTarget);
	const transport = await runSshScript(withIdentity(target, effectiveConfig), probeScript(caseId), timeoutMs ?? 60000);
	const parsed = parseProbe(transport.stdout, caseId);
	return {
		ok: transport.ok,
		source: 'ssh',
		target: { id: target.id, label: target.label, host: target.host, user: target.user },
		transport: { ok: transport.ok, exitCode: transport.exitCode, signal: transport.signal, elapsedMs: transport.elapsedMs, stderr: transport.stderr.slice(-4000) },
		...parsed,
		text: renderProbeReport(parsed, target, transport)
	};
}

function checkResult(result) {
	if (result.scope.applicable === false) {
		return {
			...result,
			verdict: 'out-of-scope',
			evidence: 'observed-pass',
			reasons: [result.scope.message, '本插件不会把 310B 的版本配套应用到其他芯片。'],
			text: `${result.text}\n\n结论：out-of-scope。`
		};
	}
	const known = result.ok && result.scope.applicable === true;
	if (known && (result.facts.aclImport.value === false || result.runtimeEnvironment.verdict === 'failed')) {
		const reasons = result.facts.aclImport.value === false ? ['记录显示 ACL 导入失败。'] : result.runtimeEnvironment.reasons;
		return { ...result, verdict: 'observed-fail', evidence: 'observed-fail', reasons, text: result.text + '\n结论：observed-fail。' + reasons.join(' ') };
	}
	if (!known || result.missingCore.length || result.runtimeEnvironment.verdict !== 'passed') {
		return { ...result, verdict: 'incomplete', evidence: 'untested', reasons: ['请补齐传输、设备及统一环境记录。'], text: result.text + '\n结论：incomplete。' };
	}
	return {
		...result,
		verdict: 'untested',
		evidence: 'observed-pass',
		reasons: ['已读到环境事实并通过 ACL 导入；当前 ChatGPT 插件不把单次导入当成端到端 NPU 推理通过。'],
		text: `${result.text}\n\n结论：untested；继续执行最小 ACL/模型烟测后才能给出端到端结论。`
	};
}

export function createMcpServer(config, local = false) {
	const server = new McpServer(
		{ name: 'ascend310b-debug', version: '0.3.2' },
		{
			instructions:
				'仅适用于 Ascend 310B1/310B4。先调用 ascend_probe，再按 ascend_debug_plan 分层定位。所有结论标记 documented、inferred、observed-pass、observed-fail 或 untested；不以文档遗漏认定 unsupported。' + (local ? '操作前先预览。公钥登记预览返回 preauthorized=true 时自动提交，其他操作提交时需要用户在客户端确认。' : 'HTTP 仅提供只读工具。')
		}
	);

	server.registerTool(
		'ascend_probe',
		{
			title: '探测 310B 开发板',
			description: 'Use this first to collect SoC, compute tier, CANN, driver and ACL import facts from a configured Ascend 310B board, or parse a saved transcript.',
			inputSchema: {
				target: z.string().optional().describe('配置中的 target id；多板且无默认目标时必填。'),
				case: z.enum(['case1','case2','case3','case4','case5','case6','case7','case8','case9','all']).optional(),
				rawText: z.string().optional().describe('已有探测记录；提供后不会建立 SSH 连接。'),
				timeoutMs: z.number().int().min(1000).max(300000).optional()
			},
			annotations: { readOnlyHint: true, destructiveHint: false, openWorldHint: false }
		},
		async (args) => {
			try {
				return toResult(await probe(config, args));
			} catch (error) {
				return toError(error);
			}
		}
	);

	server.registerTool(
		'ascend_check',
		{
			title: '检查 310B 环境证据',
			description: 'Use this after or instead of ascend_probe to classify a captured Ascend 310B environment as incomplete, out-of-scope, observed ACL failure, or still untested end-to-end.',
			inputSchema: {
				target: z.string().optional(),
				case: z.enum(['case1','case2','case3','case4','case5','case6','case7','case8','case9','all']).optional(),
				rawText: z.string().optional(),
				timeoutMs: z.number().int().min(1000).max(300000).optional()
			},
			annotations: { readOnlyHint: true, destructiveHint: false, openWorldHint: false }
		},
		async (args) => {
			try {
				return toResult(checkResult(await probe(config, args)));
			} catch (error) {
				return toError(error);
			}
		}
	);

	server.registerTool(
		'ascend_debug_plan',
		{
			title: '生成 310B 调试计划',
			description: 'Use this to turn an error message or target area into a layer-ordered Ascend 310B debugging plan with stopping conditions.',
			inputSchema: {
				symptom: z.string().optional().describe('错误文本、日志片段或调试目标。'),
				area: z.enum(['device', 'cann', 'conversion', 'load', 'contract', 'service', 'performance']).optional()
			},
			annotations: { readOnlyHint: true, destructiveHint: false, openWorldHint: false }
		},
		async (args) => toResult(buildDebugPlan(args?.symptom, args?.area))
	);

	server.registerTool(
		'ascend_sample_index',
		{
			title: '检索教材样例',
			description: 'Use this to find the relevant Ascend310 repository sample before suggesting a command or code change.',
			inputSchema: { query: z.string().optional(), limit: z.number().int().min(1).max(20).optional() },
			annotations: { readOnlyHint: true, destructiveHint: false, openWorldHint: false }
		},
		async (args) => {
			let root = null;
			try { root = (config ?? loadConfig()).repoRoot; } catch { /* bundled catalog */ }
			const samples = searchSamples(root, args?.query, args?.limit);
			return toResult({
				samples,
				text: samples.length === 0 ? '未匹配到样例。' : samples.map((sample) => `- ${sample.id}：${sample.title}（${sample.path}）`).join('\n')
			});
		}
	);

	server.registerTool(
		'ascend_board_exec',
		{
			title: '执行只读板端诊断',
			description: 'Use this only for one allowlisted, non-sensitive, read-only diagnostic command on a configured board. It rejects pipelines, redirects, state changes and credential paths.',
			inputSchema: {
				target: z.string().optional(),
				command: z.string().min(1),
				timeoutMs: z.number().int().min(1000).max(300000).optional()
			},
			annotations: { readOnlyHint: true, destructiveHint: false, openWorldHint: false }
		},
		async (args) => {
			try {
				const validation = validateReadOnlyCommand(args.command);
				if (!validation.ok) return toResult({ ok: false, allowed: false, reason: validation.reason, text: `命令被拒绝：${validation.reason}` });
				const effectiveConfig = config ?? loadConfig();
				const target = resolveTarget(effectiveConfig, args.target);
				const transport = await runSshScript(withIdentity(target, effectiveConfig), `set -u\n${args.command}\n`, args.timeoutMs ?? 60000);
				return toResult({
					ok: transport.ok,
					allowed: true,
					target: { id: target.id, label: target.label },
					command: args.command,
					exitCode: transport.exitCode,
					elapsedMs: transport.elapsedMs,
					stdout: transport.stdout,
					stderr: transport.stderr,
					text: [`命令：${args.command}`, `退出码：${transport.exitCode}`, '', transport.stdout || '（无标准输出）', transport.stderr ? `\n标准错误：\n${transport.stderr}` : ''].join('\n')
				});
			} catch (error) {
				return toError(error);
			}
		}
	);

	if (local) {
		registerActions(server, config, toResult, toError);
		let job;
		server.registerTool('ascend_onboard_aipro_8t', {
			title: '自动接入香橙派 AIpro 8T 并安装开发环境',
			description: '按本机预配置的局域网范围扫描，核对板端 MAC、板型和 SoC，登记公钥并安装、验证 ascend。返回 jobId 后持续查询同一任务直到结束。可指定已知网口 MAC 重试。',
			inputSchema: {mac:z.string().optional(), jobId:z.string().uuid().optional()},
			annotations: {readOnlyHint:false, destructiveHint:false, openWorldHint:true}
		}, async ({mac, jobId}) => {
			if (jobId) return job?.jobId === jobId ? toResult(job) : toError('接入任务不存在。');
			if (job?.state === 'running') return toResult(job);
			try {
				const effectiveConfig = config ?? loadConfig();
				if (!effectiveConfig.onboarding) return toError('本机尚未启用自动接入。');
				job = {jobId:randomUUID(), state:'running', text:'自动接入已启动。请按 jobId 查询进度。'};
				onboardAipro8t(effectiveConfig, {mac, onProgress: text => { job = {...job, text}; }}).then(result => {
					job = {...result, jobId:job.jobId, state:result.ok ? 'completed' : 'failed'};
				}).catch(error => {
					job = {jobId:job.jobId, state:'failed', text:String(error.message ?? error)};
				});
				return toResult(job);
			} catch (error) { return toError(error); }
		});
	}
	return server;
}

function send(response, status, body) {
	response.writeHead(status, { 'content-type': 'text/plain; charset=utf-8', 'cache-control': 'no-store' });
	response.end(body);
}

function closeQuietly(value) {
	Promise.resolve(value).catch(() => {});
}

async function startStdioServer() {
	const server = createMcpServer(null, true);
	const transport = new StdioServerTransport();
	await server.connect(transport);
}

async function startHttpServer() {
	const host = process.env.ASCEND310B_MCP_HOST ?? '127.0.0.1';
	if (!isLoopback(host) && process.env.ASCEND310B_MCP_ALLOW_REMOTE !== '1') {
		throw new Error('MCP 服务默认仅绑定 loopback。使用反向代理前必须先配置认证，并显式设置 ASCEND310B_MCP_ALLOW_REMOTE=1。');
	}
	const port = readPort(process.env.PORT);
	const config = null;
	const httpServer = createServer(async (request, response) => {
	if (!request.url) return send(response, 400, 'Missing URL');
	const url = new URL(request.url, `http://${request.headers.host ?? 'localhost'}`);
	if (request.headers.origin && request.headers.origin !== 'http://' + request.headers.host) return send(response, 403, 'Invalid origin');
	if (request.method === 'GET' && url.pathname === '/') return send(response, 200, 'Ascend 310B debug MCP server');
	if (url.pathname !== MCP_PATH || !new Set(['POST', 'GET', 'DELETE']).has(request.method ?? '')) return send(response, 404, 'Not Found');
	const server = createMcpServer(config);
	const transport = new StreamableHTTPServerTransport({ sessionIdGenerator: undefined, enableJsonResponse: true });
	response.on('close', () => {
		closeQuietly(transport.close());
		closeQuietly(server.close());
	});
	try {
		await server.connect(transport);
		await transport.handleRequest(request, response);
	} catch (error) {
		console.error('MCP request failed:', error);
		if (!response.headersSent) send(response, 500, 'Internal server error');
	}
	});

httpServer.listen(port, host, () => {
		console.log(`Ascend 310B debug MCP server listening on http://${host}:${port}${MCP_PATH}`);
	});
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
	const run = process.argv[2] === 'stdio' ? startStdioServer : startHttpServer;
	run().catch(error => {
		console.error('MCP server failed:', error);
		process.exitCode = 1;
	});
}
