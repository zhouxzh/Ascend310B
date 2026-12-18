/**
 * DSH Host registration smoke test for the writing plugin.
 *
 * `@deepseek-ai/dsh-tools` exists only inside the DSH installation. This test
 * installs a temporary identity defineTool stub, loads the real Host entry and
 * checks that its 13 tool definitions are registered and callable.
 */

import assert from 'node:assert/strict';
import { existsSync, mkdirSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const pluginRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const repoRoot = resolve(pluginRoot, '..', '..');
const stubRoot = join(pluginRoot, 'node_modules');
const stubDir = join(stubRoot, '@deepseek-ai', 'dsh-tools');
if (existsSync(stubRoot)) {
	console.error(`host test refuses to overwrite existing ${stubRoot}`);
	process.exit(1);
}

mkdirSync(stubDir, { recursive: true });
writeFileSync(
	join(stubDir, 'package.json'),
	JSON.stringify({ name: '@deepseek-ai/dsh-tools', version: '0.0.0-stub', type: 'module', main: './index.js' }),
	'utf8'
);
writeFileSync(join(stubDir, 'index.js'), 'export const defineTool = (tool) => tool;\n', 'utf8');

try {
	const host = await import('../lib/index.js');
	const specs = (await import('../lib/tool-specs.js')).WRITING_TOOL_SPECS;
	const tools = [];
	host.apply(
		{
			tools: {
				register(tool) {
					tools.push(tool);
					return () => {};
				}
			}
		},
		{ repoRoot }
	);
	assert.equal(host.name, 'dsh-plugin-ascend310b-writing');
	assert.deepEqual(host.inject, ['tools']);
	assert.equal(tools.length, 13);
	assert.deepEqual(tools.map((tool) => tool.name), specs.map((spec) => spec.name));
	for (const tool of tools) {
		assert.equal(typeof tool.description, 'string');
		assert.equal(typeof tool.execute, 'function');
		assert.equal(tool.output?.schema?.additionalProperties, true);
	}
	const progressTool = tools.find((tool) => tool.name === 'ascend310b_writing_progress');
	const result = await progressTool.execute({ scope: 'book' });
	assert.equal(typeof result.text, 'string');
	assert.ok(result.totals && typeof result.totals.files === 'number');
	const info = await tools.find((tool) => tool.name === 'ascend310b_writing_style').execute({ scope: 'book' });
	assert.equal(typeof info.text, 'string');
	console.log('DSH writing host test passed');
	console.log(`  tools ${tools.length}; configured root fallback and callable operations verified`);
} finally {
	rmSync(stubRoot, { recursive: true, force: true });
}
