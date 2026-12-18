/**
 * Cross-host contract for the DSH writing plugin.
 *
 * The two hosts use different tool transports, so only the user-facing skills
 * and the corresponding tool names are required to match. DSH runs native Host
 * tools and intentionally does not carry an MCP server.
 */

import assert from 'node:assert/strict';
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { dirname, join, relative, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

import { WRITING_TOOL_NAMES } from '../lib/tool-specs.js';

const pluginRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const chatgptRoot = resolve(pluginRoot, '..', 'chatgpt-plugin-ascend310b-writing');

function walk(directory, base = directory) {
	const files = [];
	for (const entry of readdirSync(directory, { withFileTypes: true })) {
		const full = join(directory, entry.name);
		if (entry.isDirectory()) files.push(...walk(full, base));
		else files.push(relative(base, full).replaceAll('\\', '/'));
	}
	return files;
}

function assertTreeEqual(leftRoot, rightRoot, label) {
	const left = walk(leftRoot).sort();
	const right = walk(rightRoot).sort();
	assert.deepEqual(left, right, `${label} file list differs`);
	for (const rel of left) {
		assert.equal(
			readFileSync(join(leftRoot, rel)).toString('base64'),
			readFileSync(join(rightRoot, rel)).toString('base64'),
			`${label}/${rel} differs`
		);
	}
}

// Skills are the shared user-facing resource across both hosts.
assertTreeEqual(join(pluginRoot, 'skills'), join(chatgptRoot, 'skills'), 'skills');

// Tool implementations are host-specific, but the DSH Host should expose the
// same writing capabilities under the same names.
const referenceSource = readFileSync(join(chatgptRoot, 'mcp', 'server.js'), 'utf8');
const referenceNames = [...referenceSource.matchAll(/register\('(ascend310b_writing_[a-z_]+)'/g)]
	.map((match) => match[1])
	.sort();
assert.deepEqual([...WRITING_TOOL_NAMES].sort(), referenceNames, 'DSH writing tool names differ from ChatGPT');
assert.equal(WRITING_TOOL_NAMES.length, 13);

const manifest = JSON.parse(readFileSync(join(pluginRoot, 'package.json'), 'utf8'));
assert.equal(manifest.dsh?.bundle?.patch, './cordis.patch.yml');
assert.equal(existsSync(join(pluginRoot, 'mcp')), false);
assert.equal(JSON.stringify(manifest).includes('@modelcontextprotocol'), false);
assert.ok(manifest.files.includes('lib'));
assert.ok(manifest.files.includes('skills'));
assert.equal(existsSync(join(pluginRoot, 'README.md')), true);

console.log('DSH writing contract passed');
console.log(`  skills ${walk(join(pluginRoot, 'skills')).length} files byte-identical; tools ${WRITING_TOOL_NAMES.length}; native Host, no MCP server`);
