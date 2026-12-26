import { homedir } from 'node:os';
import { join } from 'node:path';
import { createActions, ORANGE_PI_AIPRO_FACTORY_PASSWORD, withIdentity } from './actions.js';
import { defaultConfigPath, REMOTE_WORKSPACE_ROOT } from './config.js';
import { expandCidr, inferLocalPrivateCidrs, probeCandidate, sshBannerProbe } from './shared/discovery.js';
import { normalizeMac, observeBoard, updateInventory, updateJsonFile } from './shared/inventory.js';
import { execFileCapture, shellQuote } from './shared/shell.js';
import { buildKeySshArgs } from './shared/ssh-key.js';
import { runSshScript } from './transport.js';

const inventoryFile = join(homedir(), '.ascend310b-debug', 'inventory.json');
const repository = 'https://github.com/zhouxzh/Ascend310B.git';
const evidenceDirectory = 'tmp/environment-audit/aipro-8t-onboarding';
const setupLog = `${evidenceDirectory}/setup.log`;
const pendingEnvironment = `${evidenceDirectory}/environment-creation.pending`;
const systemPackages = [
	'v4l-utils', 'alsa-utils', 'pulseaudio-utils', 'libportaudio2', 'gcc', 'pkg-config',
	'libsigrok-dev', 'sigrok-cli', 'libfftw3-single3', 'rtl-sdr', 'espeak-ng'
];

export async function ensureOnboardingSystemPackages(target, mac) {
	if (!normalizeMac(mac) || normalizeMac(mac) !== mac) throw new Error('未取得已核对的网口 MAC。');
	const identity = `grep -Fxl '${mac}' /sys/class/net/*/address >/dev/null`;
	const missingScript = `${identity} && for package in ${systemPackages.join(' ')}; do dpkg-query -W -f='\${Status}' "$package" 2>/dev/null | grep -qx 'install ok installed' || printf '%s\\n' "$package"; done`;
	const checked = await execFileCapture({file:'ssh', args:buildKeySshArgs(target, target.identityFile, missingScript, true), timeoutMs:15000});
	if (checked.code !== 0) throw new Error('无法在已核对的板端检查系统依赖。');
	const missing = checked.stdout.trim().split(/\s+/).filter(Boolean);
	if (!missing.length) return [];
	if (missing.some(packageName => !systemPackages.includes(packageName))) throw new Error('板端系统依赖结果与清单不匹配。');
	const packages = missing.join(' ');
	const apt = 'apt-get install --no-install-recommends --no-remove --no-upgrade';
	const install = `set -e; apt-get -o Acquire::Retries=2 update; plan=$(${apt} -s ${packages}); if printf '%s\\n' "$plan" | grep -Ei '^Remv |^Inst (ascend|cann|davinci|npu-|linux-|grub|u-boot|firmware)'; then echo '软件包计划包含移除或系统运行时变更' >&2; exit 1; fi; ${apt} -y ${packages}`;
	const command = `${identity} && sudo -S -p '' env LC_ALL=C DEBIAN_FRONTEND=noninteractive sh -c ${shellQuote(install)}`;
	const result = await execFileCapture({file:'ssh', args:buildKeySshArgs(target, target.identityFile, command, true),
		input:`${ORANGE_PI_AIPRO_FACTORY_PASSWORD}\n`, timeoutMs:240000});
	if (result.code !== 0) throw new Error(`系统依赖安装未完成：${String(result.stderr || result.stdout).split(ORANGE_PI_AIPRO_FACTORY_PASSWORD).join('<redacted>').trim().slice(-1600)}`);
	return missing;
}

export function buildOnboardingInstallScript(mac, {pipIndex} = {}) {
	if (!normalizeMac(mac) || normalizeMac(mac) !== mac) throw new Error('未取得已核对的网口 MAC。');
	return [
		'set -e',
		'test "$(id -un)" = HwHiAiUser',
		'test "$(uname -m)" = aarch64',
		`grep -Fxl '${mac}' /sys/class/net/*/address >/dev/null`,
		'test -r /usr/local/miniconda3/etc/profile.d/conda.sh',
		'test -r /usr/local/Ascend/ascend-toolkit/set_env.sh',
		`root=${REMOTE_WORKSPACE_ROOT}`,
		'mkdir -p /tmp/ascend310b-debug',
		'exec 9>/tmp/ascend310b-debug/onboarding.lock',
		'flock -n 9 || { echo "已有接入任务在这块板上运行" >&2; exit 1; }',
		`if [ ! -e "$root" ]; then git clone --filter=blob:none --no-checkout '${repository}' "$root"; fi`,
		'cd "$root"',
		`test "$(git remote get-url origin)" = '${repository}'`,
		'if [ -z "$(git ls-files)" ]; then git sparse-checkout set --cone dependencies samples/case9 samples/chapter4; git checkout --detach HEAD; fi',
		'test -z "$(git status --porcelain --untracked-files=no)"',
		'test -r dependencies/setup_ascend.sh',
		'printf "教材提交 %s\\n" "$(git rev-parse HEAD)"',
		'export CONDA_ENVS_PATH="$HOME/.conda/envs" PYTHONNOUSERSITE=1',
		...(pipIndex ? [`export PIP_INDEX_URL=${shellQuote(pipIndex)}`] : []),
		'export PIP_PROGRESS_BAR=off',
		'. /usr/local/miniconda3/etc/profile.d/conda.sh',
		`mkdir -p '${evidenceDirectory}'`,
		'mode=--create',
		'if conda env list | grep -Eq "^ascend[[:space:]]"; then mode=--check; fi',
		'if [ "$mode" = --create ]; then',
			`  touch '${pendingEnvironment}'`,
			`  if ! bash dependencies/setup_ascend.sh --create >'${setupLog}' 2>&1; then tail -30 '${setupLog}'; exit 1; fi`,
		`elif [ -f '${pendingEnvironment}' ]; then`,
		'  conda activate ascend',
		'  . /usr/local/Ascend/ascend-toolkit/set_env.sh',
		'  python -c "import sys; assert sys.version_info[:3] == (3, 9, 25)"',
		`  if ! python -m pip install --only-binary=:all: -r dependencies/requirements-ascend.txt -c dependencies/ascend-py39-cann80-20261220.constraints.txt >>'${setupLog}' 2>&1; then tail -30 '${setupLog}'; exit 1; fi`,
		`  if ! python -m pip install --no-deps ./samples/case9 >>'${setupLog}' 2>&1; then tail -30 '${setupLog}'; exit 1; fi`,
		`  if ! bash dependencies/setup_ascend.sh --check >>'${setupLog}' 2>&1; then tail -30 '${setupLog}'; exit 1; fi`,
		'else',
			`  if ! bash dependencies/setup_ascend.sh --check >'${setupLog}' 2>&1; then`,
			`    if ! bash dependencies/setup_ascend.sh --repair >>'${setupLog}' 2>&1; then tail -30 '${setupLog}'; exit 1; fi`,
		'  fi',
		'fi',
		'conda activate ascend',
		'. /usr/local/Ascend/ascend-toolkit/set_env.sh',
		`python -c 'import os, sys, sysconfig, acl; assert sys.version_info[:3] == (3, 9, 25); assert sysconfig.get_config_var("SOABI") == "cpython-39-aarch64-linux-gnu"; assert os.environ.get("PYTHONNOUSERSITE") == "1"; print(sys.version.split()[0], acl.__file__)' >>'${setupLog}' 2>&1`,
		`python samples/chapter4/check_ascend_device/check_ascend_device.py >>'${setupLog}' 2>&1`,
		`grep -E '^Found [1-9][0-9]* Ascend devices\.$' '${setupLog}'`,
		`rm -f -- '${pendingEnvironment}'`,
		`printf '板端日志 %s/%s\\n' "$root" '${setupLog}'`
	].join('\n');
}

export function parseNeighborMacs(output) {
	const entries = new Map();
	for (const line of output.split(/\r?\n/)) {
		const ip = line.match(/\b(?:\d{1,3}\.){3}\d{1,3}\b/)?.[0];
		const mac = normalizeMac(line.match(/\b(?:[a-f0-9]{2}[:-]){5}[a-f0-9]{2}\b/i)?.[0].replaceAll('-', ':'));
		if (!ip || !mac) continue;
		if (entries.has(ip) && entries.get(ip) !== mac) entries.set(ip, null);
		else entries.set(ip, mac);
	}
	return entries;
}

async function scanOnLink(cidr) {
	if (!inferLocalPrivateCidrs().includes(cidr)) throw new Error('获准网段当前未直接连接到本机。请检查板端与控制器是否在同一局域网。');
	const hosts = expandCidr(cidr, 254);
	const candidates = [];
	for (let index = 0; index < hosts.length; index += 24) {
		const results = await Promise.all(hosts.slice(index, index + 24).map(async ip => ({ ip, ssh: (await sshBannerProbe(ip, 22, 1000)).ssh })));
		candidates.push(...results.filter(candidate => candidate.ssh));
	}
	const [file, args] = process.platform === 'linux' ? ['ip', ['-4', 'neigh', 'show']] : ['arp', [process.platform === 'win32' ? '-a' : '-an']];
	const neighbors = await execFileCapture({file, args, timeoutMs:5000});
	if (neighbors.code !== 0) throw new Error('无法读取本机邻居表。');
	const macs = parseNeighborMacs(neighbors.stdout);
	return candidates.map(({ip}) => ({ip, mac:macs.get(ip)})).filter(candidate => candidate.mac);
}

function registeredTarget(config, candidate, evidence) {
	const id = `aipro-8t-${candidate.mac.replaceAll(':', '')}`;
	const current = config.targets.find(target => target.id === id || evidence.macs.includes(target.mac));
	return { ...current, id: current?.id ?? id, label: current?.label ?? `Orange Pi AIpro 8T ${candidate.mac}`,
		host: candidate.ip, mac:candidate.mac, port: 22, user: 'HwHiAiUser', workdir: REMOTE_WORKSPACE_ROOT,
		autoSshKeySetup: true, sshLogin: 'orangepi-aipro-8t-factory' };
}

export async function onboardAipro8t(config, {mac, timeoutMs = 1_800_000, onProgress = () => {}} = {}) {
	if (!config.onboarding) throw new Error('请在本机启用指定局域网的开发板接入配置。');
	const wantedMac = mac === undefined ? null : normalizeMac(mac.replaceAll('-', ':'));
	if (mac !== undefined && wantedMac === null) throw new Error('网口 MAC 格式无效。');
	const prefixes = config.onboarding.macPrefixes.map(prefix => `${prefix.toLowerCase()}:`);
	onProgress(`正在扫描 ${config.onboarding.cidr} 的 SSH 和网口 MAC。`);
	const candidates = (await scanOnLink(config.onboarding.cidr)).filter(candidate =>
		wantedMac ? candidate.mac === wantedMac : prefixes.some(prefix => candidate.mac.startsWith(prefix)));
	if (candidates.length === 0) throw new Error('当前未发现 SSH 可达、MAC 可核对的香橙派候选。');
	const verified = [];
	const authFailures = [];
	for (const candidate of candidates) {
		const configured = config.targets.find(target => target.mac === candidate.mac);
		if (!wantedMac && configured) continue;
		const evidence = await probeCandidate({host:candidate.ip, user:'HwHiAiUser', light:true, password:ORANGE_PI_AIPRO_FACTORY_PASSWORD,
			config:{targets:config.targets, inventoryPath:inventoryFile}, timeoutMs:12000});
		if (!evidence.ok) { authFailures.push(candidate.ip); continue; }
		if (evidence.soc !== 'Ascend310B4' || !/orange\s*pi\s*ai\s*pro\b.*\b8t\b/i.test(evidence.system?.boardModel ?? '') || !evidence.macs.includes(candidate.mac)) continue;
		if (!wantedMac && config.targets.some(target => evidence.macs.includes(target.mac))) continue;
		if (verified.some(entry => entry.evidence.macs.some(alias => evidence.macs.includes(alias)))) continue;
		verified.push({candidate, evidence});
	}
	if (verified.length !== 1) throw new Error(verified.length > 1 ? '发现多块符合条件的板，未变更任何开发板。请给出目标网口 MAC。' : authFailures.length ? `未能登录候选 ${authFailures.join('、')}，请核对是否仍使用官方镜像出厂账号。` : '当前没有可唯一确认的新板。已登记的板可按网口 MAC 重新接入。');
	const [{candidate, evidence}] = verified;
	const target = registeredTarget(config, candidate, evidence);
	onProgress(`已核对 ${candidate.ip}、${candidate.mac} 和 ${evidence.soc}，正在登记 SSH 公钥。`);
	const invoke = createActions(() => ({...config, targets:[target], defaultTarget:target.id}));
	const preview = await invoke('ascend_ssh_key_setup', {target:target.id});
	const key = await invoke('ascend_ssh_key_setup', {target:target.id, previewId:preview.previewId, dryRun:false, allowStateChange:true});
	if (!key.verified) throw new Error(key.message);
	updateInventory(inventoryFile, inventory => observeBoard(inventory, {
		ip:candidate.ip, mac:candidate.mac, macs:evidence.macs, hostname:evidence.hostname, port:22, user:target.user,
		configuredId:target.id, system:evidence.system, auth:{method:'key', passwordless:true}
	}));
	if (!config.targets.some(entry => entry.id === target.id && entry.host === target.host && entry.mac === target.mac)) {
		const path = process.env.ASCEND310B_CONFIG ?? defaultConfigPath();
		updateJsonFile(path, value => {
			if (!Array.isArray(value.targets)) throw new Error('本机目标配置已改变，请重新检查。');
			value.targets = [...value.targets.filter(entry => entry.id !== target.id), target];
		});
	}
	const sshTarget = withIdentity(target, config);
	onProgress(`${candidate.ip} 公钥登录已验证，正在检查并安装缺少的系统包。`);
	const installedSystemPackages = await ensureOnboardingSystemPackages(sshTarget, candidate.mac);
	onProgress(`${candidate.ip} 系统包已检查，正在安装或验证 ascend 并执行 ACL 设备枚举。`);
	const result = await runSshScript(sshTarget, buildOnboardingInstallScript(candidate.mac, config.onboarding), timeoutMs, {strictHostKey:true});
	return {ok:result.ok, ip:candidate.ip, mac:candidate.mac, soc:evidence.soc, target:target.id, sshVerified:true,
		environmentVerified:result.ok, installedSystemPackages, exitCode:result.exitCode, logPath:`${target.workdir}/${setupLog}`, text:[
		`${candidate.ip} · ${candidate.mac} · ${evidence.soc} · 公钥登录已验证`,
		result.ok ? 'ascend 环境与 ACL 设备枚举通过。' : `环境安装或验证未通过（退出码 ${result.exitCode}）。`,
		result.stdout.trim(), result.stderr.trim()
	].filter(Boolean).join('\n')};
}
