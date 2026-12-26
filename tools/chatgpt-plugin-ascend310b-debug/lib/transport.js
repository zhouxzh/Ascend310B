import { spawn } from 'node:child_process';

const MAX_OUTPUT_BYTES = 512 * 1024;

/** Run a fixed script over SSH without constructing a local shell command. */
export function runSshScript(target, script, timeoutMs = 60000, {strictHostKey = false} = {}) {
	const timeout = Number(timeoutMs);
	if (!Number.isInteger(timeout) || timeout < 1000 || timeout > 3_600_000) throw new Error('timeoutMs 必须介于 1000 和 3600000。');
	return new Promise((resolve, reject) => {
		const startedAt = Date.now();
		const child = spawn(
			'ssh',
			[
				'-o', 'BatchMode=yes',
				...(target.identityFile ? ['-i', target.identityFile] : []),
				'-o', `ConnectTimeout=${Math.min(10, Math.ceil(timeout / 1000))}`,
				...(strictHostKey ? ['-o', 'StrictHostKeyChecking=yes'] : []),
				'-p', String(target.port),
				`${target.user}@${target.host}`,
				'bash -s'
			],
			{ stdio: ['pipe', 'pipe', 'pipe'], windowsHide: true }
		);
		let stdout = '';
		let stderr = '';
		let settled = false;
		const finish = (value) => {
			if (settled) return;
			settled = true;
			clearTimeout(timer);
			resolve({ ...value, elapsedMs: Date.now() - startedAt, stdout, stderr });
		};
		const append = (key, chunk) => {
			const text = chunk.toString('utf8');
			if (key === 'stdout') stdout = (stdout + text).slice(-MAX_OUTPUT_BYTES);
			else stderr = (stderr + text).slice(-MAX_OUTPUT_BYTES);
			if (Buffer.byteLength(stdout) + Buffer.byteLength(stderr) >= MAX_OUTPUT_BYTES) child.kill();
		};
		const timer = setTimeout(() => child.kill(), timeout);
		child.stdout.on('data', (chunk) => append('stdout', chunk));
		child.stderr.on('data', (chunk) => append('stderr', chunk));
		child.on('error', (error) => {
			if (settled) return;
			settled = true;
			clearTimeout(timer);
			reject(new Error(`无法启动 SSH：${error.message}`));
		});
		child.on('close', (exitCode, signal) => finish({ ok: exitCode === 0, exitCode: exitCode ?? -1, signal: signal ?? null }));
		child.stdin.end(script, 'utf8');
	});
}
