import assert from 'node:assert/strict';
import { readdirSync, readFileSync, existsSync } from 'node:fs';
import { resolve, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import test from 'node:test';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js';
import { createMcpServer } from '../mcp/server.js';
import { auditRepo } from '../lib/book/audit-core.js';
import { resolveRoot } from '../mcp/operations.js';

const plugin = fileURLToPath(new URL('../', import.meta.url));

test('教材与文档工具可由 MCP 客户端发现', async () => {
  const server = createMcpServer();
  const client = new Client({ name: 'writing-test', version: '1' });
  const [front, back] = InMemoryTransport.createLinkedPair();
  try {
    await server.connect(back);
    await client.connect(front);
    const { tools } = await client.listTools();
    const names = tools.map(tool => tool.name);
    assert.ok(names.every(name => name.startsWith('ascend310b_writing_')));
    for (const suffix of ['audit', 'build_status', 'neural_diagram_audit']) {
      assert.ok(names.includes('ascend310b_writing_' + suffix));
    }
  } finally {
    await client.close();
    await server.close();
  }
});

test('技能名称、相邻技能和参考文件可解析', () => {
  const skills = join(plugin, 'skills');
  for (const name of readdirSync(skills)) {
    const dir = join(skills, name);
    if (!existsSync(join(dir, 'SKILL.md'))) continue;
    assert.match(name, /^ascend310b-[a-z0-9-]+$/);
    const source = readFileSync(join(dir, 'SKILL.md'), 'utf8');
    assert.match(source, /^description: 昇腾310B专用。/m);
    assert.match(source, /^# 昇腾310B/m);
    assert.equal(source.match(/^name: (.+)$/m)?.[1], name);
    for (const [, path] of source.matchAll(/\]\(((?:\.\.\/|references\/|assets\/|templates\/)[^#)*]+\.md)(?:#[^)]*)?\)/g)) {
      assert.ok(existsSync(resolve(dir, path)), name + ' → ' + path);
    }
  }
});

test('跨目录检查先按稿件范围筛选，再统计与截断', () => {
  const root = resolveRoot(process.env.TUTORIAL_WRITING_ROOT?.trim() || resolve(plugin, '../..'));
  const extraFindings = ['src/book/chapter1.md', 'src/presentation/24-case5.md', 'samples/case4/README.md']
    .map(file => ({ file, severity: 'error', rule: 'scope-test', line: 1, message: 'test' }));
  for (const [scope, count] of [['book', 1], ['experiment', 0], ['presentation', 1], ['all', 3]]) {
    const baseline = auditRepo({ root, scope, maxFindings: 1 });
    const report = auditRepo({ root, scope, maxFindings: 1, extraFindings });
    assert.equal(report.summary.errors - baseline.summary.errors, count, scope);
    assert.ok(report.findings.length <= 1);
  }
});
