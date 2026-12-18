import { searchSamples } from '../lib/samples.js';
import assert from 'node:assert/strict';

import { normalizeConfig, resolveTarget } from '../lib/config.js';
import { buildDebugPlan } from '../lib/plan.js';
import { parseProbe } from '../lib/probe.js';
import { validateReadOnlyCommand } from '../lib/safety.js';

for (const symptom of ["ModuleNotFoundError: No module named 'acl'", 'No module named "acl"', 'No module named acl']) {
	assert.equal(buildDebugPlan(symptom).area, 'cann');
}
for (const symptom of ['No module named aclruntime', 'import aclruntime', "No module named 'numpy'"]) {
	assert.notEqual(buildDebugPlan(symptom).area, 'cann');
}
const config = normalizeConfig({
	repoRoot: 'D:/Github/Ascend310',
	defaultTarget: 'board-8t',
	targets: [{ id: 'board-8t', host: 'board.local', user: 'HwHiAiUser', workdir: '/home/HwHiAiUser/Ascend310B' }]
});
assert.equal(resolveTarget(config).id, 'board-8t');
assert.throws(() => normalizeConfig({ targets: [{ id: 'bad id', host: 'board.local', user: 'HwHiAiUser', workdir: '/home/HwHiAiUser/Ascend310B' }] }));

const probe = parseProbe(`===ASCEND310B_BEGIN:npu_smi===\n| 0  310B4 | Health: Alarm | Driver Version: 24.1 |\n===ASCEND310B_END:npu_smi===\n===ASCEND310B_BEGIN:cann_version===\nVersion=8.0.RC3\n===ASCEND310B_END:cann_version===\n===ASCEND310B_BEGIN:python_acl===\n/usr/bin/python\n/usr/lib/python3.9/site-packages/acl/__init__.py\n===ASCEND310B_END:python_acl===`);
assert.equal(probe.board.soc, 'Ascend310B4');
assert.equal(probe.board.tier, '8T');
assert.equal(probe.facts.aclImport.value, true);

assert.equal(validateReadOnlyCommand('npu-smi info').ok, true);
assert.equal(validateReadOnlyCommand('cat /etc/os-release').ok, true);
assert.equal(validateReadOnlyCommand('cat ~/.ssh/id_rsa').ok, false);
assert.equal(validateReadOnlyCommand('npu-smi reset').ok, false);
assert.equal(validateReadOnlyCommand('uname -a | cat').ok, false);
for (const command of [
	'ros2 node list --no-daemon',
	'ros2 topic list -t --no-daemon',
	'ros2 topic info -v /imu/data_raw --no-daemon'
]) assert.equal(validateReadOnlyCommand(command).ok, true, command);
for (const command of [
	'ros2 node list',
	'ros2 topic pub /cmd_vel geometry_msgs/msg/Twist "{}"',
	'ros2 run tf2_ros tf2_echo map base_footprint'
]) assert.equal(validateReadOnlyCommand(command).ok, false, command);

const plan = buildDebugPlan('No module named acl');
assert.equal(plan.area, 'cann');
assert.ok(plan.steps.length > 0);

const table = parseProbe('===ASCEND310B_BEGIN:npu_smi===\n| npu-smi 25.2.0 Version: 25.2.0 |\n| NPU Name | Health | Power(W) |\n| 0 310B4 | Alarm | 12.8 |\n===ASCEND310B_END:npu_smi===');
assert.equal(table.board.health, 'Alarm');
assert.equal(table.facts.driver.value, '25.2.0');
assert.equal(table.facts.aclImport.value, null);
assert.equal(table.missingCore.includes('aclImport'), true);
assert.equal(searchSamples(null, 'case3')[0].path, 'samples/case3');
assert.equal(searchSamples(null, '', 20).filter(x => x.id.startsWith('case')).length, 9);
for (const command of ['hostname new-name', 'date --set now', 'ip link set dev eth0 down', 'cat relative', 'npu-smi set -t health -i 0 -c 0', 'uname -a\ndate']) {
	assert.equal(validateReadOnlyCommand(command).ok, false);
}
assert.equal(validateReadOnlyCommand('v4l2-ctl -d /dev/video2 --list-formats-ext').ok, true);
console.log('pure tests passed');
