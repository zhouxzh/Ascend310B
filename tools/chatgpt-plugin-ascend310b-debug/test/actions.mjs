import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js';
import { createMcpServer } from '../mcp/server.js';
import assert from 'node:assert/strict';
import { readFileSync, writeFileSync, mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createActions, formApproval } from '../lib/actions.js';
import { importDshProfile, normalizeConfig } from '../lib/config.js';
import { buildOnboardingInstallScript, parseNeighborMacs } from '../lib/onboarding.js';

const conf = normalizeConfig({ ...JSON.parse(readFileSync(new URL('../config.example.json', import.meta.url))), serialPort:'COM4', discoveryCidrs:['10.251.1.0/24'] });
const lab = {cidr:'10.251.1.0/24', macPrefixes:['c0:74:2b']};
assert.deepEqual(normalizeConfig({...conf, onboarding:lab}).onboarding, lab);
assert.throws(() => normalizeConfig({...conf, onboarding:{...lab,cidr:'192.168.1.0/24'}}), /onboarding/);
const macs = parseNeighborMacs('192.168.1.114 c0-f4-2b-fd-df-53 dynamic\n192.168.1.113 dev eth0 lladdr c0:74:2b:fd:df:52 REACHABLE\n192.168.1.114 00-11-22-33-44-55 dynamic');
assert.equal(macs.get('192.168.1.113'), 'c0:74:2b:fd:df:52');
assert.equal(macs.get('192.168.1.114'), null);
assert.match(buildOnboardingInstallScript('c0:74:2b:fd:df:53'), /setup_ascend\.sh --create/);
assert.throws(() => buildOnboardingInstallScript('not-a-mac'), /MAC/);
const directory = mkdtempSync(join(tmpdir(), 'ascend-dsh-profile-'));
try {
	const path = join(directory, 'cordis.patch.yml');
	writeFileSync(path, JSON.stringify([{ id:'dsh-plugin-ascend310b-debug', config:{
		defaultTarget: conf.targets[0].id, targets:conf.targets, sudoPassword:'fixture-secret'
	}}]));
	const imported = normalizeConfig(importDshProfile({dshProfile:path}));
	assert.equal(imported.defaultTarget, conf.targets[0].id);
	const manual = {...conf.targets[0], id:'new-8t', host:'192.168.10.2', autoSshKeySetup:true};
	const combined = normalizeConfig(importDshProfile({dshProfile:path, targets:[manual]}));
	assert.deepEqual(combined.targets.map(target => target.id), [conf.targets[0].id, manual.id]);
	assert.equal(combined.targets[1].autoSshKeySetup, true);
	assert.ok(!JSON.stringify(imported).includes('fixture-secret'));
	const invoke = createActions(() => imported, {}, () => {}, host => ({
		get: () => ({parameters:{}, execute(args) {
			assert.equal(host.sudoPassword, 'fixture-secret');
			return {executed:args.allowStateChange && !args.dryRun};
		}})
	}), async () => true);
	const preview=await invoke('ascend_apt_install',{packages:['v4l-utils']});
	assert.ok(!JSON.stringify(preview).includes('fixture-secret'));
	assert.equal((await invoke('ascend_apt_install',{packages:['v4l-utils'],previewId:preview.previewId,dryRun:false,allowStateChange:true})).executed,true);
} finally {
	rmSync(directory,{recursive:true,force:true});
}
const samples = {ssh_key_setup:{},
	camera_capture:{device:'/dev/video0'},
	microphone_record:{},
	speaker_test:{},
	play_recording:{recording:'/tmp/ascend310b-debug/peripherals/microphone-2026-10-26T08-00-00-000Z-abcdef012345.wav'},
	board_run:{command:'python hello.py',cwd:conf.targets[0].workdir+'/samples/case4'},
	apt_install:{packages:['v4l-utils']},
	model_download:{source:'hf',repoId:'sample/example',filename:'model.onnx',destination:'samples/case4/models/onnx/model.onnx'},
	ui_capture:{url:'http://aipro-8t.example.invalid:7860',output:'a.png'},
	discover:{},
	serial_exec:{command:'hostname'},
	serial_probe:{}};
const go = createActions(() => conf);
for (const [suffix, args] of Object.entries(samples)) {
	const name = 'ascend_' + suffix;
	const preview = await go(name, args);
	assert.equal(preview.executed, false);
	assert.ok(preview.previewId);
	assert.equal(preview.detail?.executed ?? false, false);
	await assert.rejects(go(name, { ...args, dryRun:false, allowStateChange:true }), /未确认/);
	await assert.rejects(go(name, { ...args, dryRun:false, previewId:preview.previewId }), /未确认/);
}
await assert.rejects(go('ascend_board_run', {command:'python test.py',cwd:'/home/HwHiAiUser'}));
await assert.rejects(go('ascend_board_run', {command:'python test.py',target:'local'}));
await assert.rejects(go('ascend_discover', {cidrs:['10.251.2.0/24']}));
await assert.rejects(go('ascend_serial_probe', {port:'COM9'}));
await assert.rejects(go('ascend_ui_capture', {...samples.ui_capture,output:'../outside.png'}));
await assert.rejects(go('ascend_ui_capture', {...samples.ui_capture,url:'http://localhost/'}));

// Only a fake handler ever enters the execution branch.
const events = [];
let calls = 0;
let active = conf;
const fake = createActions(() => active, {}, (_,__,phase) => events.push(phase), () => ({
	get: () => ({ parameters:{}, execute(args) { calls++; return { executed:args.allowStateChange && !args.dryRun }; } })
}), async () => true);
const name = 'ascend_board_run';
for (const elicitation of [undefined, {url:{}}, {}, {form:{}}]) {
	for (const action of ['accept', 'cancel', 'decline']) {
		for (const approve of [false, true]) {
			const confirm = formApproval({server:{
				getClientCapabilities: () => ({elicitation}),
				elicitInput: async () => ({action, content:{approve}})
			}});
			if (!elicitation || elicitation.url) await assert.rejects(confirm(name, [], {}), /MCP 表单/);
			else assert.equal(await confirm(name, [], {}), action === 'accept' && approve);
		}
	}
}
const { previewId } = await fake(name, samples.board_run);
const request = { ...samples.board_run, dryRun:false, allowStateChange:true, previewId };
await assert.rejects(fake(name, { ...request, command:'python other.py' }));
await assert.rejects(fake('ascend_camera_capture', request));
active = {...conf,targets:[{...conf.targets[0],host:'other.local'}]};
await assert.rejects(fake(name, request));
active = conf;
assert.equal((await fake(name, request)).executed, true);
await assert.rejects(fake(name, request));
assert.equal(calls, 1);
assert.deepEqual(events, ['start','returned']);
const denied = createActions(() => conf, {}, () => assert.fail('declined call was logged as started'), () => ({
	get: () => ({ parameters:{}, execute:() => assert.fail('declined call executed') })
}), async () => false);
const declined = await denied(name, samples.board_run);
await assert.rejects(denied(name, {...request,previewId:declined.previewId}), /未取得/);
const before = Date.now;
const expiring = await fake(name, samples.board_run);
try {
	Date.now = () => before() + 301000;
	await assert.rejects(fake(name,{...request,previewId:expiring.previewId}), /失效/);
} finally { Date.now = before; }
assert.equal(calls,1);

const autoTarget = {...conf.targets[0], autoSshKeySetup:true};
let autoConfig = {...conf, targets:[autoTarget], credentialTarget:autoTarget.id};
const automatic = createActions(() => autoConfig, {SSH:'fixture-ssh-password'}, () => {}, host => ({
	get: () => ({parameters:{}, execute() {
		assert.equal(host.strictSshHostKey, true);
		assert.equal(host.sshPassword, 'fixture-ssh-password');
		return {executed:true};
	}})
}), async () => { throw new Error('本次操作需要表单'); });
const sshPreview = await automatic('ascend_ssh_key_setup', {target:autoTarget.id});
assert.equal(sshPreview.preauthorized, true);
assert.ok(!JSON.stringify(sshPreview).includes('fixture-ssh-password'));
const sshRequest = {target:autoTarget.id, previewId:sshPreview.previewId, dryRun:false, allowStateChange:true};
autoConfig = {...conf, credentialTarget:autoTarget.id};
await assert.rejects(automatic('ascend_ssh_key_setup', sshRequest), /未确认/);
autoConfig = {...conf, targets:[autoTarget], credentialTarget:autoTarget.id};
assert.equal((await automatic('ascend_ssh_key_setup', sshRequest)).executed, true);
await assert.rejects(automatic('ascend_ssh_key_setup', sshRequest), /未确认/);
const taskPreview = await automatic('ascend_board_run', samples.board_run);
assert.equal(taskPreview.preauthorized, false);
await assert.rejects(automatic('ascend_board_run', {...request, previewId:taskPreview.previewId}), /需要表单/);

const factoryTarget = {...autoTarget, sshLogin:'orangepi-aipro-8t-factory'};
assert.throws(() => normalizeConfig({...conf, targets:[{...factoryTarget, autoSshKeySetup:false}]}), /sshLogin/);
const factoryConfig = normalizeConfig({...conf, targets:[factoryTarget]});
const factory = createActions(() => factoryConfig, {}, () => {}, host => ({
	get: () => ({parameters:{}, execute() {
		assert.equal(host.strictSshHostKey, true);
		assert.equal(host.sshPassword, 'Mind@123');
		return {verified:true};
	}})
}));
const factoryPreview = await factory('ascend_ssh_key_setup', {target:factoryTarget.id});
assert.ok(!JSON.stringify(factoryPreview).includes('Mind@123'));
assert.equal((await factory('ascend_ssh_key_setup', {...sshRequest, previewId:factoryPreview.previewId})).verified, true);

for (const local of [false,true]) {
	const server = createMcpServer(conf, local);
	const client = new Client({name:'offline-test',version:'1.0.0'});
	const [a,b] = InMemoryTransport.createLinkedPair();
	await Promise.all([server.connect(a),client.connect(b)]);
	try {
		const {tools} = await client.listTools();
		assert.equal(tools.length, local ? 18 : 5);
		if (local) assert.equal((await client.callTool({name:'ascend_onboard_aipro_8t', arguments:{}})).isError, true);
		if (!local) assert.ok(tools.every(t => t.annotations.readOnlyHint));
		if (local) for (const [suffix,args] of Object.entries(samples)) {
			const r = await client.callTool({ name:'ascend_'+suffix, arguments:args });
			assert.equal(r.structuredContent?.executed,false, JSON.stringify(r.content).slice(0,220));
		}
	} finally { await client.close(); await server.close(); }
}
console.log('12 offline previews, approval checks and both MCP tool lists passed');
