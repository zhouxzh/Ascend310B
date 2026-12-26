import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(fileURLToPath(new URL('.', import.meta.url)), '..');
const configPath = join(root, 'test', '..', 'config.example.json');

const child = spawn(process.execPath, ['mcp/server.js', 'stdio'], {
	cwd: root,
	env: { ...process.env, ASCEND310B_CONFIG: configPath },
	stdio: ['pipe', 'pipe', 'pipe']
});

const messages = [];
let buffer = '';
child.stdout.on('data', (chunk) => {
	buffer += chunk.toString('utf8');
	const lines = buffer.split(/\r?\n/u);
	buffer = lines.pop() ?? '';
	for (const line of lines) {
		if (line.trim() !== '') messages.push(JSON.parse(line));
	}
});
let stderr = '';
child.stderr.on('data', (chunk) => {
	stderr += chunk.toString('utf8');
});

function send(message) {
	child.stdin.write(`${JSON.stringify(message)}\n`);
}

function waitFor(id) {
	return new Promise((resolve, reject) => {
		const started = Date.now();
		const timer = setInterval(() => {
			const found = messages.find((message) => message.id === id);
			if (found) {
				clearInterval(timer);
				resolve(found);
			} else if (Date.now() - started > 5000) {
				clearInterval(timer);
				reject(new Error(`stdio response timeout; stderr=${stderr}`));
			}
		}, 20);
	});
}

try {
	send({ jsonrpc: '2.0', id: 1, method: 'initialize', params: { protocolVersion: '2025-03-26', capabilities: {}, clientInfo: { name: 'smoke', version: '0.1.0' } } });
	const initialized = await waitFor(1);
	assert.equal(initialized.result.serverInfo.name, 'ascend310b-debug');
	send({ jsonrpc: '2.0', id: 2, method: 'tools/list', params: {} });
	const listed = await waitFor(2);
	assert.deepEqual(listed.result.tools.map((tool) => tool.name), [
		'ascend_probe', 'ascend_check', 'ascend_debug_plan', 'ascend_sample_index', 'ascend_board_exec',
		'ascend_ssh_key_setup', 'ascend_discover', 'ascend_serial_probe', 'ascend_serial_exec',
		'ascend_camera_capture', 'ascend_microphone_record', 'ascend_speaker_test', 'ascend_play_recording',
		'ascend_board_run', 'ascend_apt_install', 'ascend_model_download', 'ascend_ui_capture', 'ascend_onboard_aipro_8t'
	]);
	for (const tool of listed.result.tools.slice(5)) {
		assert.equal(tool.annotations.readOnlyHint, false);
		if (tool.name === 'ascend_onboard_aipro_8t') assert.ok(tool.inputSchema.properties.jobId);
		else assert.ok(tool.inputSchema.properties.previewId);
		assert.ok(!tool.inputSchema.properties.allowPrivileged);
	}
	send({jsonrpc:'2.0', id:10, method:'tools/call', params:{name:'ascend_board_run',arguments:{command:'python sample.py'}}});
	const preview = (await waitFor(10)).result.structuredContent;
	assert.equal(preview.executed, false);
	assert.ok(preview.previewId);
	send({jsonrpc:'2.0', id:11, method:'tools/call', params:{name:'ascend_board_run',arguments:{command:'python changed.py',previewId:preview.previewId,dryRun:false,allowStateChange:true}}});
	assert.equal((await waitFor(11)).result.isError, true);
	const block = (key, body) => '===ASCEND310B_BEGIN:' + key + '===\n' + body + '\n===ASCEND310B_END:' + key + '===\n';
	const env = block('ascend_env', ['present=true','name=ascend','cann_active=true','version=3.9.25','abi=cpython-39-aarch64-linux-gnu','policy_isolated=true','acl=ok','aclruntime=ok','packages=numpy:true','imports=numpy:ok'].join('\n'));
	const base = block('npu_smi', '310B4 Health: OK Driver Version: 24.1') + block('cann_version', 'Version=8.0.RC3');
	for (const [id, rawText, expected] of [
		[3, base, 'incomplete'], [4, base + block('python_acl', 'acl=failed'), 'observed-fail'],
		[5, block('npu_smi', 'Ascend910B Health: OK'), 'out-of-scope'],
		[6, base + env, 'untested'], [7, base + env.replace('numpy:ok', 'numpy:ImportError'), 'observed-fail'],
		[8, base + env.replace('imports=', 'missing='), 'incomplete']
	]) {
		send({ jsonrpc: '2.0', id, method: 'tools/call', params: { name: 'ascend_check', arguments: { rawText } } });
		assert.equal((await waitFor(id)).result.structuredContent.verdict, expected);
	}
	send({ jsonrpc: '2.0', id: 9, method: 'tools/call', params: { name: 'ascend_check', arguments: { rawText: '   ' } } });
	assert.match((await waitFor(9)).result.content[0].text, /离线记录为空/);
	console.log('stdio smoke passed');
} finally {
	child.kill();
}
