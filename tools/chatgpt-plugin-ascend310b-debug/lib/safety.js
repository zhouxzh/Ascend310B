// Accept complete diagnostic forms only. No arbitrary flags or file operands.
const commands = new Set([
	'npu-smi info', 'npu-smi info -t board -i 0', 'atc --version',
	'uname', 'uname -a', 'uname -r', 'hostname', 'id', 'date', 'uptime',
	'free', 'free -h', 'df -h', 'ip addr', 'ip route', 'lsmod', 'ss -lnt',
	'cat /etc/os-release', 'cat /etc/hostname', 'cat /proc/cpuinfo',
	'cat /proc/meminfo', 'cat /proc/asound/cards', 'cat /proc/version',
	'cat /usr/local/Ascend/driver/version.info', 'cat /usr/local/Ascend/ascend-toolkit/latest/version.cfg',
	'ls -l /dev/davinci0', 'ls -l /dev/devmm_svm', 'v4l2-ctl --list-devices',
	'which npu-smi', 'which atc'
]);

export function validateReadOnlyCommand(command) {
	if (typeof command !== 'string' || /[\r\n]/u.test(command)) return { ok: false, reason: '仅允许单行诊断命令。' };
	const ok = commands.has(command) || /^v4l2-ctl -d \/dev\/video\d{1,3} --(?:all|list-formats-ext|get-fmt-video)$/u.test(command);
	return { ok, reason: ok ? '命令通过只读策略。' : '命令或参数不在只读白名单内。' };
}
