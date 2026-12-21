import assert from 'node:assert/strict';
import { readdirSync, readFileSync, existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { resolve, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import test from 'node:test';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js';
import { createMcpServer } from '../mcp/server.js';
import { auditRepo } from '../lib/book/audit-core.js';
import { collectFigureFindings, measurePrintFont } from '../lib/book/figures.js';
import { collectFigureFindings as collectDshFigureFindings, measurePrintFont as measureDshPrintFont } from '../../dsh-plugin-ascend310b-writing/lib/book/figures.js';
import { pandocLatexId } from '../lib/book/checks.js';
import { pandocLatexId as pandocDshLatexId } from '../../dsh-plugin-ascend310b-writing/lib/book/checks.js';
import { resolveRoot } from '../mcp/operations.js';

const plugin = fileURLToPath(new URL('../', import.meta.url));

test('Pandoc 中文和混合锚点与 LaTeX 标签一致', () => {
  for (const encode of [pandocLatexId, pandocDshLatexId]) {
    assert.equal(encode('教程定位'), 'ux6559ux7a0bux5b9aux4f4d');
    assert.equal(encode('_20t-长输出'), '_20t-ux957fux8f93ux51fa');
    assert.equal(encode('fig:case1-flow'), 'fig:case1-flow');
  }
});

test('教材图字号依据成书尺寸和 SVG 渲染缩放核算', () => {
  const svg = '<svg viewBox="0 0 1000 500"><g class="graph" transform="scale(2.5 2.5)"><text font-size="16">节点</text><text font-size="16">消息</text></g></svg>';
  const layout = { bodyPt: 10.5, textWidthPt: 400, textHeightPt: 600 };
  const raster = { width: 1000, height: 500 };
  for (const measure of [measurePrintFont, measureDshPrintFont]) {
    const matched = measure(svg, raster, 180, 'width=262.5pt', layout);
    assert.equal(matched.minPt, 10.5);
    assert.equal(matched.maxPt, 10.5);
    const oversized = measure(svg, raster, 180, 'width=100%', layout);
    assert.equal(oversized.maxPt, 16);
    assert.equal(measure(svg, { width: 1000, height: 800 }, 180, '', layout), null);
    assert.equal(measure(svg, raster, 180, 'fig:broken width=262.5pt', layout), null);
    assert.equal(measure(svg, raster, 180, '#fig:valid width=262.5pt', layout).minPt, 10.5);
  }
});

test('图片标识缺少井号时报告属性错误', () => {
  const parent = resolve(plugin, '../../tmp');
  mkdirSync(parent, { recursive: true });
  const root = mkdtempSync(join(parent, 'writing-image-attributes-'));
  try {
    const dir = join(root, 'src/book');
    mkdirSync(dir, { recursive: true });
    writeFileSync(join(dir, 'chapter.md'), '![图](image.png){fig:bad width=50%}\n![图](image.png){#fig:good width=50%}\n');
    for (const collect of [collectFigureFindings, collectDshFigureFindings]) {
      const found = collect({ root, settings: { parts: [{ dir: 'src/book' }] } }).findings
        .filter(item => item.rule === 'image-attribute-invalid');
      assert.equal(found.length, 1);
      assert.equal(found[0].line, 1);
    }
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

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
