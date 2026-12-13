import { parseSections, buildEnvironmentReport } from './shared/parse-probe.js';
import { assessUnifiedEnvironment, assessVersionPairing } from './shared/compat.js';
import { environmentScript } from './shared/env-probe.js';

export function probeScript(caseId = null) {
	return `set -u
section() {
  name="$1"
  shift
  echo "===ABS_BEGIN:$name==="
  "$@" 2>&1 || true
  echo "===ABS_END:$name==="
}
section npu_smi_info npu-smi info
section cann_version_cfg cat /usr/local/Ascend/ascend-toolkit/latest/version.cfg /usr/local/Ascend/ascend-toolkit/version.cfg
section cann_version_info cat /usr/local/Ascend/ascend-toolkit/latest/compiler/version.info /usr/local/Ascend/ascend-toolkit/latest/version.info
section driver_version_info cat /var/davinci/driver/version.info /usr/local/Ascend/driver/version.info
CONDA_SH=/usr/local/miniconda3/etc/profile.d/conda.sh
CANN_SET_ENV=/usr/local/Ascend/ascend-toolkit/set_env.sh
echo "===ABS_BEGIN:ascend_env==="
${environmentScript(caseId)}
echo "===ABS_END:ascend_env==="
`;
}

export function parseProbe(rawText, caseId = null) {
	const sections = parseSections(rawText.replace(/^===ASCEND310B_/gm, '===ABS_'));
	sections.npu_smi_info ??= sections.npu_smi;
	sections.cann_version_info ??= sections.cann_version;
	const { facts: source, scope } = buildEnvironmentReport(sections);
	const legacy = sections.python_acl ?? '';
	const acl = source.ascendEnvAclImport?.value;
	const aclImport = acl === 'ok' ? true : acl === 'failed' ? false : sections.ascend_env !== undefined ? null
		: /Traceback|No module named|^acl=failed$/m.test(legacy) ? false
		: /^(?:acl=ok|\/.*\/acl\/__init__\.py)$/m.test(legacy) ? true : null;
	const fact = (value, evidence = 'observed-pass') => ({ value: value ?? null, evidence: value == null ? 'untested' : evidence });
	const facts = {
		soc: fact(source.soc?.value), tier: fact(scope.applicable === true ? source.socTier?.value : null, 'inferred'),
		health: fact(source.health?.value), driver: fact(source.driverVersion?.value),
		cann: fact(source.cannVersion?.value), aclImport: fact(aclImport, aclImport ? 'observed-pass' : 'observed-fail')
	};
	return {
		board: { soc: facts.soc.value, tier: facts.tier.value, health: facts.health.value },
		facts, scope,
		runtimeEnvironment: scope.applicable === true ? assessUnifiedEnvironment(source, { caseId }) : null,
		pairing: scope.applicable === true ? assessVersionPairing(source) : null,
		missingCore: Object.keys(facts).filter(key => facts[key].value === null)
	};
}

export function renderProbeReport(probe, target = null, transport = null) {
	const lines = [
		'## 昇腾 310B 环境探测',
		`- 目标：${target?.label ?? '导入的探测记录'}`,
		`- SoC：${probe.board.soc ?? '未识别'}`,
		`- 档位：${probe.board.tier ?? '未识别'}`,
		`- CANN：${probe.facts.cann.value ?? '未识别'}`,
		`- 驱动：${probe.facts.driver.value ?? '未识别'}`,
		`- ACL 导入：${probe.facts.aclImport.value === null ? '未测试' : probe.facts.aclImport.value ? '通过' : '失败'}`,
		`- 范围：${probe.scope.message}`
	];
	if (probe.runtimeEnvironment) lines.push('- 统一环境：' + probe.runtimeEnvironment.verdict, ...probe.runtimeEnvironment.reasons, '- 版本配套：' + probe.pairing.verdict);
	if (transport !== null) lines.push(`- SSH：${transport.ok ? '完成' : `失败（exit ${transport.exitCode}）`}`);
	if (probe.missingCore.length > 0) lines.push(`- 缺失事实：${probe.missingCore.join('、')}`);
	return lines.join('\n');
}
