/**
 * Keep the DSH writing plugin functionally identical to the ChatGPT plugin.
 *
 * The DSH entry is only a Host adapter. Tool names, operation code, engine
 * modules and skill payloads must stay byte-identical to the ChatGPT plugin
 * beside it in the repository.
 */

import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { existsSync, readFileSync, readdirSync, statSync } from 'node:fs';
import { dirname, join, relative, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

import { WRITING_TOOL_NAMES } from '../lib/tool-specs.js';

const pluginRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const chatgptRoot = resolve(pluginRoot, '..', 'chatgpt-plugin-ascend310b-writing');
const hash = (file) => createHash('sha256').update(readFileSync(file)).digest('hex');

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
		assert.equal(hash(join(leftRoot, rel)), hash(join(rightRoot, rel)), `${label}/${rel} differs`);
	}
}

assertTreeEqual(join(pluginRoot, 'lib', 'book'), join(chatgptRoot, 'lib', 'book'), 'lib/book');
assertTreeEqual(join(pluginRoot, 'lib', 'diagram'), join(chatgptRoot, 'lib', 'diagram'), 'lib/diagram');
assertTreeEqual(join(pluginRoot, 'lib', 'drivers'), join(chatgptRoot, 'lib', 'drivers'), 'lib/drivers');
assertTreeEqual(join(pluginRoot, 'skills'), join(chatgptRoot, 'skills'), 'skills');
assert.equal(
	hash(join(pluginRoot, 'mcp', 'operations.js')),
	hash(join(chatgptRoot, 'mcp', 'operations.js')),
	'mcp/operations.js differs'
);

// The ChatGPT MCP server is the reference list of tool names. The DSH adapter
// must expose exactly the same functions in its own Host tool registry.
const referenceSource = readFileSync(join(chatgptRoot, 'mcp', 'server.js'), 'utf8');
const referenceNames = [...referenceSource.matchAll(/register\('(ascend310b_writing_[a-z_]+)'/g)]
	.map((match) => match[1])
	.sort();
assert.deepEqual([...WRITING_TOOL_NAMES].sort(), referenceNames, 'DSH writing tool names differ from ChatGPT');
assert.equal(WRITING_TOOL_NAMES.length, 13);

const manifest = JSON.parse(readFileSync(join(pluginRoot, 'package.json'), 'utf8'));
const referenceManifest = JSON.parse(readFileSync(join(chatgptRoot, 'package.json'), 'utf8'));
assert.equal(manifest.version, referenceManifest.version);
assert.ok(manifest.files.includes('mcp/operations.js'));
assert.ok(manifest.files.includes('lib'));
assert.ok(manifest.files.includes('skills'));
assert.equal(existsSync(join(pluginRoot, 'README.md')), true);

console.log('DSH writing parity passed');
console.log(`  skills ${walk(join(pluginRoot, 'skills')).length} files; tools ${WRITING_TOOL_NAMES.length}; core files byte-identical to ChatGPT`);
