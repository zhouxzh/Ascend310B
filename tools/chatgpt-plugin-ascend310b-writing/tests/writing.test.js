import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readdirSync, readFileSync, existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { resolve, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import test from 'node:test';
import { checkContent, countRows } from '../skills/ascend310b-writing-dot/scripts/content.mjs';

test('图中文字按基线计行，技术信息必须留在指定节点，保留连接顺序', () => {
  assert.equal(countRows([20,4,4.1,20]),2);
  assert.equal(countRows([4,20,36]),3);
  const spec={sources:['教材模型定义'],nodes:{a:'卷积1 96', b:'池化 3×3'},paths:[['a','b']]};
  const svg='<g class="node layer-group"><title>a</title><text>卷积 1</text><text>96</text></g>'+
    '<g class="node"><title>b</title><text>池化 3×3</text></g>'+
    '<g class="edge"><title>a&#45;&gt;b</title><path d="M0 0L1 1"/></g>';
  assert.deepEqual(checkContent(svg,spec),[]);
  assert.equal(checkContent(svg.replace('96','').replace('池化','96池化'),spec).length,2);
  assert.equal(checkContent(svg.replace('3×3','2×2'),spec).length,1);
  assert.equal(checkContent(svg.replace('a&#45;&gt;b','b&#45;&gt;a'),spec).length,1);
  assert.throws(()=>checkContent(svg,{}));
});
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js';
import { createMcpServer } from '../mcp/server.js';
import { auditRepo, auditPublicationLine } from '../lib/book/audit-core.js';
import { auditPublicationLine as auditDshLine, auditRepo as auditDshRepo } from '../../dsh-plugin-ascend310b-writing/lib/book/audit-core.js';

test('复核短命令、密集短标识、表格用语和标题数量，区分示例与正文', async () => {
  for (const host of ['chatgpt', 'dsh']) {
    const { inlineLayoutFindings: scan } = await import('../../' + host + '-plugin-ascend310b-writing/lib/book/audit-core.js');
    for (const command of ['python -m pip install pytest', 'python scripts/measure_capture.py',
      'python scripts/check_brightness.py', 'ros2 run classroom_ros sensor_demo',
      'ros2 run tf2_tools view_frames', 'docker exec -it ros2-classroom bash']) {
      assert.equal(scan(['在终端运行 `' + command + '`。'])[0]?.rule, 'layout-inline-command', command);
    }
    assert.equal(scan(['`docker update --restart=always` 会让容器自动启动。'])[0]?.rule, 'layout-inline-command');
    assert.equal(scan(['在终端执行 `docker exec -it demo bash` 或 `docker start -ai demo-container`。'])[0]?.rule, 'layout-inline-command');
    const dense = ['重叠键`Q`与`,`、`W`与`.`、`E`与`/`分别对应同一个音。同时按住一对键只发一个音，',
      '松开最后一个键时才停音。`←`和`→`移动八度，按住空格延音。'];
    assert.equal(scan(dense)[0]?.rule, 'layout-inline-density');
    const rows = ['### 三条不可逾越的记录边界 {#rules}', '', '1. 型号', '   - 子项', '2. 环境', '3. 失败', '4. 数值',
      '', '| 模型 | 机器门结果 |', '|---|---|', '| A | `experimental_dirty_base` |', '本次使用 `dirty-base`。', '检查数值门。'];
    assert.deepEqual(scan(rows).map(x => [x.rule, x.line]), [
      ['publication-heading-count', 1], ...[9, 11, 12, 13].map(n => ['publication-internal-label', n])
    ]);
    assert.deepEqual(scan(['### 两条路径的协同关系', '- 甲', '- 乙', '- 丙', '',
      '### 2项检查', '1. 设备', '   - 传感器', '2. 环境', '### 附注', '1. 错误',
      '数值门限与硬门槛。', '[环境](./dirty-base.md)', '<!-- 机器门 -->', '```text',
      '### 三条要求', '1. A', '2. B', '机器门', '```', '查看 `docker ps` 和 `docker ps -a`。']), []);
  }
});

test('本版贡献者和上海时区日期由两套插件一致核对', async () => {
  const first = Date.parse('2025-07-16T16:30:00Z');
  const last = Date.parse('2026-12-31T16:04:00Z');
  const meta = '<meta property="article:published_time" content="2025-07-16T16:30:00Z">' +
    '<meta property="article:modified_time" content="2026-12-31T16:04:00Z">';
  const dates = '<span data-allow-mismatch="text">2025/7/17</span>' +
    '<time class="vp-meta-info" datetime="2026-12-31T16:04:00Z">2027/1/1 00:04</time>';
  const person = '<span class="vp-meta-info">周贤中</span>';
  const credit = '<div class="contributors"><span class="vp-meta-label">贡献者</span>' + person + '</div>';
  for (const host of ['chatgpt', 'dsh']) {
    const { editionErrors } = await import('../../' + host + '-plugin-ascend310b-writing/lib/book/edition.js');
    const rules = (html, show = true) => editionErrors(html, first, last, show).map(([key]) => key);
    const page = meta + dates + credit;
    assert.deepEqual(rules(page), []);
    assert.deepEqual(rules(meta, false), []);
    assert.deepEqual(rules(meta + credit, false), ['site-edition-credit']);
    assert.deepEqual(rules(meta + dates), ['site-edition-credit']);
    assert.deepEqual(rules(page.replace('周贤中', 'zhouxzh')), ['site-edition-credit']);
    assert.deepEqual(rules(page.replace(person, person + person.replace('周贤中', '其他人'))), ['site-edition-credit']);
    assert.deepEqual(rules(page.replace('2025/7/17', '2025/7/16')), ['site-visible-date']);
    assert.deepEqual(rules(page.replace('00:04', '16:04')), ['site-visible-date']);
    assert.deepEqual(rules(page.replace('2025-07-16', '2026-12-31')), ['site-git-time']);
  }
});

test('正文混排按自然段核对，保留短命令对照与独立示例', async () => {
  for (const host of ['chatgpt', 'dsh']) {
    const { inlineLayoutFindings } = await import('../../' + host + '-plugin-ascend310b-writing/lib/book/audit-core.js');
    const command = '`python scripts/download_models.py --check`';
    const ros = '检查 `ros2 node list`、`ros2 topic list -t`、`ros2 topic info /scan` 和 `ros2 action info /navigate_to_pose`。';
    const dense = ['先看 `/odom_combined` 与 `base_footprint`，再看 `/nav_imu`，',
      '比较 `/navigate_to_pose`、`/room/safe_cmd_vel` 和 `/scan`。'];
    const findings = inlineLayoutFindings(['说明', '', ...dense, '', ros, '', '执行 ' + command]);
    assert.equal(inlineLayoutFindings(['流程 `CPU preprocess -> H2D -> execute -> D2H -> argmax`'])[0].rule, 'layout-inline-pipeline');
    assert.deepEqual(findings.map(f => [f.rule, f.line]), [
      ['layout-inline-density', 3], ['layout-inline-command', 6], ['layout-inline-command', 8]
    ]);
    assert.deepEqual(inlineLayoutFindings([
      '`docker ps`、`docker ps -a` 和 `docker images` 的区别。', '',
      '```bash', ros, '```', '~~~text', ros, '~~~', '<!--', ros, '-->',
      '| 命令 | 作用 |', '|---|---|', '| ' + command + ' | 检查 |', '',
      '- ' + dense[0], '- ' + dense[1], '', '按 `Q`、`W`、`E`、`R`、`T` 和 `Y`。'
    ]), []);
  }
});

test('publication rules distinguish teaching material from engineering records on both hosts', () => {
  for (const check of [auditPublicationLine, auditDshLine]) {
    const rules = line => {
      const found = [];
      check(line, rule => found.push(rule));
      return found;
    };
    for (const line of [
      '[算子测试说明](https://github.com/zhouxzh/Ascend310B/blob/main/samples/chapter3/docs/02-operator-validation.md)',
      '[更多](../../samples/case3/docs#part)', '[a]: /docs/audits/entry.md',
      '<a href="/samples/case1/docs/evidence/log.txt">详情</a>',
      '[实验记录](https://example.org/run)'
    ]) assert.deepEqual(rules(line), ['publication-engineering-link']);
    for (const line of ['**2. 基础运算 (`test_ops.py`)**', '### 运行 app.py {#run}'])
      assert.deepEqual(rules(line), ['publication-filename-heading']);
    for (const line of ['执行 `python app.py`', '### [比较结果](./example.py)',
      '[官方文档](https://example.org/samples/api/docs/)', '![图](../../samples/case1/docs/images/a.png)',
      '[源码](../../samples/chapter3/test/test_float16_ops.py)', '`[记录](/docs/audits/a.md)`'])
      assert.deepEqual(rules(line), []);
  }
});
import { collectFigureFindings, measurePrintFont } from '../lib/book/figures.js';
import { collectFigureFindings as collectDshFigureFindings, measurePrintFont as measureDshPrintFont } from '../../dsh-plugin-ascend310b-writing/lib/book/figures.js';
import { pandocLatexId } from '../lib/book/checks.js';
import { pandocLatexId as pandocDshLatexId } from '../../dsh-plugin-ascend310b-writing/lib/book/checks.js';
import { resolveRoot } from '../mcp/operations.js';

const plugin = fileURLToPath(new URL('../', import.meta.url));

test('网页图中文字按实际宽度折算并区分栏宽不足', async () => {
  const { fontRange, checkWidth } = await import('../skills/ascend310b-writing-dot/scripts/audit-web-font.mjs');
  const range = fontRange('<svg viewBox="0 0 800 600"><g class="graph" transform="scale(2 2)"><text font-size="16">准备</text></g></svg>');
  assert.equal(checkWidth(range, 544, 16, 600).ideal, 400);
  for (const [width, status] of [[350,'small'],[375,'pass'],[400,'pass'],[425,'pass'],[544,'large']])
    assert.equal(checkWidth(range, width, 16, 600).status, status);
  assert.equal(checkWidth(range, 350, 16, 350).status, 'constrained');
  assert.equal(checkWidth(range, 400, 16, 350).status, 'overflow');
  assert.equal(checkWidth({min:0.03,max:0.05}, 400, 16, 600).status, 'mixed');
  assert.throws(() => fontRange('<svg/>'));
});

test('阶段图检查配色、明暗对比和灰度下的编号，普通图不触发', async () => {
  const { stageColorIssues, inspectTypography } = await import('../skills/ascend310b-writing-dot/scripts/typography.mjs');
  const svg = '<g class="node stage&#45;prepare"><title>prepare</title><path fill="#f3f8fe"/>'+
    '<text fill="#214f79">准备</text><polygon fill="#e3effb" stroke="black" points="0,0 80,0 80,42 0,42 0,0"/>'+
    '<text x="40" y="17" font-size="16" fill="#19364b">1. 输入</text><text x="40" y="33" font-size="16">2. 转换</text></g>';
  assert.deepEqual(stageColorIssues(svg), []);
  assert.equal(inspectTypography(svg).length, 1);
  assert.ok(stageColorIssues(svg.replace('#e3effb','#ffffff')).length);
  assert.ok(stageColorIssues(svg.replace('#19364b','#eeeeee')).length);
  assert.ok(stageColorIssues(svg.replace('1. 输入','输入')).length);
  assert.deepEqual(stageColorIssues(svg.replace(' stage&#45;prepare','').replace('#19364b','#eeeeee')), []);
});

test('文本框单倍行距、整体居中和分栏边界', async () => {
  const { inspectTypography } = await import('../skills/ascend310b-writing-dot/scripts/typography.mjs');
  const box = '<polygon stroke="black" points="0,0 60,0 60,30 0,30 0,0"/>';
  const label = (x,y) => '<text x="'+x+'" y="'+y+'" font-size="10" text-anchor="middle">步骤</text>';
  const check = (content, frame=box) => inspectTypography('<g class="node"><title>n</title>'+frame+content+'</g>');
  assert.deepEqual(check(label(30,14)+label(30,24))[0].issues, []);
  assert.ok(check(label(30,11)+label(30,26))[0].issues.includes('loose'));
  assert.ok(check(label(30,12)+label(30,20))[0].issues.includes('tight'));
  assert.ok(check(label(30,9)+label(30,19))[0].issues.includes('vertical'));
  assert.ok(check(label(20,14)+label(30,24))[0].issues.includes('horizontal'));
  assert.deepEqual(check(label(10,14)+label(40,14)), []);
  const cells = box+'<polygon stroke="black" points="60,0 120,0 120,30 60,30 60,0"/>';
  assert.equal(check(label(30,14)+label(30,24)+label(90,14)+label(90,24), cells).length, 2);
});

test('多阶段线性图按渲染坐标检查方向，不依赖节点声明顺序', async () => {
  for (const host of ['chatgpt', 'dsh']) {
    const { reversedStageRows } = await import('../../' + host + '-plugin-ascend310b-writing/lib/book/figures.js');
    const svg = order => order.map((n, i) =>
      '<text x="' + (i % 2) * 100 + '" y="' + Math.floor(i / 2) * 60 + '">' + n + '. 操作</text>'
    ).reverse().join('');
    assert.deepEqual(reversedStageRows(svg([1, 2, 4, 3, 5, 6, 8, 7])), ['3、4', '7、8']);
    assert.deepEqual(reversedStageRows(svg([1, 2, 3, 4, 5, 6, 7, 8])), []);
    assert.deepEqual(reversedStageRows(svg([1, 2, 2, 1])), []);
    assert.deepEqual(reversedStageRows(svg([1, 2, 4, 3]).replaceAll('. 操作', '.25')), []);
  }
});

test('出版空格、图表、列表和课件密度按读者看到的内容检查', async () => {
  const parent = resolve(plugin, '../../tmp');
  mkdirSync(parent, { recursive: true });
  const root = mkdtempSync(join(parent, 'writing-density-'));
  try {
    const dist = join(root, 'src/.vuepress/dist/presentation');
    mkdirSync(dist, { recursive: true });
    mkdirSync(join(root, 'src/book'), { recursive: true });
    const section = (n, html) => '<section data-marpit-pagination="' + n + '">' + html + '</section>';
    const row = '<tr>' + '<td>10 ms</td>'.repeat(4) + '</tr>';
    writeFileSync(join(dist, '10-test.html'), [
      section(1, '<pre>a\nb\nc\nd</pre>'),
      section(2, '<pre>a</pre>'),
      section(3, '<table>' + row.repeat(4) + '</table>'),
      section(4, '<table><tr><td>1</td></tr></table>'),
      section(5, '<table><tr>' + '<td>文本</td>'.repeat(8) + '</tr></table>'),
      section(6, '<img src="example.png">')
    ].join('\n'));
    const intro = '---\ntitle: 第1章：示例\n---\n## 原理\n';
    const list = '- 说明\n'.repeat(6);
    const table = '| 名称 | 含义 |\n| --- | --- |\n| 甲 | 乙 |\n\n';
    for (const host of ['chatgpt', 'dsh']) {
      const base = '../../' + host + '-plugin-ascend310b-writing/lib/book/';
      const { normalizeProseSpaces, auditRepo, resolveSettings } = await import(base + 'audit-core.js');
      const { collectDeckWebFindings } = await import(base + 'deck-web.js');
      const { collectFigureFindings } = await import(base + 'figures.js');
      const fixed = '附录 2：Ubuntu 教程　![w:760 h:390 流程](img/a.png) `文件 1` **表2　内容**';
      assert.equal(normalizeProseSpaces(fixed), fixed);
      assert.equal(normalizeProseSpaces('共 5 个样本，用 Python 3.9 读取'), '共5个样本，用Python 3.9读取');
      const settings = resolveSettings({ root });
      const web = collectDeckWebFindings({ root, settings });
      assert.deepEqual(web.findings.map(f => f.line), [2, 4, 5, 6]);
      assert.match(web.findings.find(f => f.line === 5).message, /8 列/);
      const rules = body => {
        writeFileSync(join(root, 'src/book/chapter1.md'), intro + body);
        return auditRepo({ root, maxFindings: 1000 }).findings.map(f => f.rule);
      };
      const split = rules(list + '### 应用\n' + list + '<!--\n讲解 5 例\n-->\n');
      assert.ok(!split.includes('list-section-density') && !split.includes('cjk-latin-space'));
      const dense = rules(list.repeat(2) + '\n' + table.repeat(13));
      for (const rule of ['table-density', 'table-section-overuse', 'list-section-density']) assert.ok(dense.includes(rule), rule);
      const png = Buffer.alloc(32);
      png.set([137, 80, 78, 71]);
      png.writeUInt32BE(800, 16);
      png.writeUInt32BE(400, 20);
      writeFileSync(join(root, 'src/book/a.dot'), 'digraph a { a -> b }');
      for (const name of ['a.png', 'b.png']) writeFileSync(join(root, 'src/book', name), png);
      const figures = body => {
        rules(body);
        return collectFigureFindings({ root, settings }).findings.map(f => f.rule);
      };
      const single = figures('![甲](a.png)');
      assert.ok(!single.includes('image-duplicate') && single.includes('dot-size-missing'));
      writeFileSync(join(root, 'src/book/a.dot'), 'digraph a { graph [size="7.2,4.2"]; a -> b }');
      assert.ok(!figures('![甲](a.png)').includes('dot-size-missing'));
      const panelSource = 'digraph a {\n panel_a [label="（a）模型编译"];\n panel_b [label="（b）算子编译"];\n}';
      writeFileSync(join(root, 'src/book/a.dot'), panelSource);
      const caption = '![甲](a.png)\n\n*图7　编译方式*\n\n';
      assert.ok(!figures(caption + '如图7（a）和图7（b）所示。').some(r => r.startsWith('dot-panel-')));
      assert.ok(figures(caption + '图7左侧是模型。').includes('dot-panel-reference'));
      assert.ok(figures(caption).includes('dot-panel-reference'));
      assert.ok(figures(caption + '图7（a）\n~~~\n图7（b）\n~~~').includes('dot-panel-reference'));
      assert.ok(figures(caption + '见图7（c）。').includes('dot-panel-reference'));
      assert.ok(figures('![甲](a.png)').includes('dot-panel-caption'));
      writeFileSync(join(root, 'src/book/a.dot'), panelSource.replace('（b）', '（c）'));
      assert.ok(figures(caption).includes('dot-panel-title'));
      assert.ok(figures('![甲](a.png)\n![乙](b.png)').includes('image-duplicate'));
      assert.ok(figures('![甲](a.png){pdf-details="0,300,0,110"}').includes('pdf-crop-invalid'));
      assert.ok(!figures('![甲](a.png){pdf-details="0,300,0,90"}').includes('pdf-crop-invalid'));
    }
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test('出版审查区分讲师备注、历史证据和可见内容，保留实际错误', async () => {
  const parent = resolve(plugin, '../../tmp');
  mkdirSync(parent, { recursive: true });
  const root = mkdtempSync(join(parent, 'writing-publication-'));
  try {
    for (const dir of ['latex', 'src/book', 'src/presentation', 'samples/case6/docs/evidence']) {
      mkdirSync(join(root, dir), { recursive: true });
    }
    const write = (path, text) => writeFileSync(join(root, path), text);
    write('src/book/chapter10.md', '---\ntitle: 第10章：项目交付\n---\n正文');
    write('samples/case6/docs/01-test.md', '## 2.5 cm 单分辨率\n## 2.5 运行步骤\n');
    write('samples/case6/docs/evidence/past.md', '## 1. 历史编号\n');
    const image = Buffer.alloc(1600000);
    image.set([137, 80, 78, 71]);
    image.writeUInt32BE(2600, 16);
    image.writeUInt32BE(1200, 20);
    write('src/book/unused.png', image);
    write('src/book/example.png', image);
    write('src/book/linked image.png', Buffer.alloc(20));
    write('src/book/download.png', Buffer.alloc(21));
    write('src/presentation/10-chapter1.md', [
      '<figure><img src="../book/example.png"></figure>',
      '[练习图](../book/linked%20image.png?v=2#example)',
      '<a href="../book/download.png">原图</a>',
      '<!-- ![旧图](../book/unused.png) -->',
      '`[示例](../book/unused.png)`',
      '*图17　`final.bt`*',
      '![终端截图](terminal.png)'
    ].join('\n'));
    for (const host of ['chatgpt', 'dsh']) {
      const base = '../../' + host + '-plugin-ascend310b-writing/lib/book/';
      const { collectLatexChapterFindings } = await import(base + 'checks.js');
      const { collectCodeDocs } = await import(base + 'code-docs.js');
      const { auditDeckText, measureSlide } = await import(base + 'deck.js');
      const { resolveSettings } = await import(base + 'audit-core.js');
      const { collectFigureFindings } = await import(base + 'figures.js');
      const settings = resolveSettings({ root });
      const chapter = '\\chapter{项目交付}\n\\begingroup\n% 插图\n\\graphicspath{{../src/book/}}\n';
      const input = '\\input{chapters/chapter10.tex}';
      write('latex/book.tex', chapter + input);
      assert.deepEqual(collectLatexChapterFindings({ root, settings }).findings, []);
      write('latex/book.tex', chapter + '% ' + input);
      assert.equal(collectLatexChapterFindings({ root, settings }).findings[0].rule, 'latex-chapter-missing');
      const manual = collectCodeDocs({ root }).findings.filter(f => f.rule === 'code-docs-manual-heading-number');
      assert.deepEqual(manual.map(f => f.line), [2]);
      const slide = measureSlide(['## 内容', '1. 一项', '<figure><img src="x"></figure>', '<!--', '备注'.repeat(200), '-->可见']);
      assert.deepEqual([slide.bullets, slide.paragraphs, slide.images, slide.cjk], [1, 1, 1, 6]);
      assert.equal(measureSlide(['~~~', '<!--', '示例', '-->', '~~~']).codeLines, 3);
      assert.ok(auditDeckText({ file: 'sample.md', text: '正文\n'.repeat(30) })
        .some(f => f.rule === 'deck-slide-overflow'));
      const figures = collectFigureFindings({ root, settings }).findings;
      for (const rule of ['image-too-heavy', 'image-too-wide']) {
        assert.deepEqual(figures.filter(f => f.rule === rule && f.severity === 'error').map(f => f.file), ['src/book/example.png']);
      }
      assert.ok(figures.some(f => f.rule === 'image-orphan' && f.file.endsWith('unused.png')));
      assert.equal(figures.filter(f => f.rule === 'image-orphan').length, 1);
      assert.equal(figures.find(f => f.rule === 'figure-caption-filename').line, 6);
      assert.ok(figures.some(f => f.rule === 'figure-terminal-review'));
      mkdirSync(join(root, 'scripts'), { recursive: true });
      const record = { manuscript: 'src/book/chapter10.md', source: 'capture.png',
        sha256: createHash('sha256').update(image).digest('hex') };
      write('scripts/textbook-image-sources.json', JSON.stringify({
        sources: {}, archivedDot: {}, originalResults: { 'src/book/example.png': record }
      }));
      const invalid = () => collectFigureFindings({ root, settings }).findings.filter(f => f.rule === 'image-source-invalid');
      assert.equal(invalid().length, 1); // A deck alone cannot replace the original in the chapter.
      write('src/book/chapter10.md', '![实测结果](example.png)\n*图1　离线模型（.om）*');
      assert.equal(invalid().length, 0);
      write('capture.png', 'different capture');
      assert.equal(invalid().length, 1);
      write('capture.png', image);
      write('src/book/chapter10.md', '---\ntitle: 第10章：项目交付\n---\n正文');
      rmSync(join(root, 'scripts/textbook-image-sources.json'));
    }
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test('分组侧栏和冻结附录编号以公开目录为准，仍能检出漏项和错号', () => {
  const parent = resolve(plugin, '../../tmp');
  mkdirSync(parent, { recursive: true });
  const root = mkdtempSync(join(parent, 'writing-appendix-'));
  try {
    mkdirSync(join(root, 'src/.vuepress'), { recursive: true });
    mkdirSync(join(root, 'src/appendix'));
    writeFileSync(join(root, 'AGENTS.md'), '| `src/appendix/appendix7.md` | 附录 4：ROS2 基础 |\n');
    const file = join(root, 'src/appendix/appendix7.md');
    const sidebar = join(root, 'src/.vuepress/sidebar.ts');
    for (const audit of [auditRepo, auditDshRepo]) {
      const rules = () => audit({ root, scope: 'appendix' }).findings.map(f => f.rule);
      writeFileSync(file, '# 附录 4：ROS2 基础\n\n学习话题通信。\n');
      writeFileSync(sidebar, 'prefix: "/appendix/",\nchildren: [\n  {\n    children: ["appendix1.md", "appendix7.md"],\n  },\n]\n');
      assert.ok(!rules().includes('title-number-mismatch'));
      assert.ok(!rules().includes('sidebar-missing'));
      writeFileSync(sidebar, 'prefix: "/appendix/",\nchildren: ["appendix1.md"],\n');
      assert.ok(rules().includes('sidebar-missing'));
      writeFileSync(file, '# 附录 7：ROS2 基础\n\n学习话题通信。\n');
      assert.ok(rules().includes('title-number-mismatch'));
    }
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test('课件索引可链接生成页，残留 HTML 不能掩盖源稿丢失', () => {
  const parent = resolve(plugin, '../../tmp');
  mkdirSync(parent, { recursive: true });
  const root = mkdtempSync(join(parent, 'writing-slide-links-'));
  try {
    const dir = join(root, 'src/presentation');
    mkdirSync(dir, { recursive: true });
    writeFileSync(join(dir, 'README.md'), [
      '[课程](./10-chapter1.html?view=1#2)',
      '[缺稿](./11-chapter2.html)',
      '[错误目录](../book/10-chapter1.html)',
      '[普通页面](./guide.html)',
    ].join('\n'));
    writeFileSync(join(dir, '10-chapter1.md'), '# 课程\n');
    writeFileSync(join(dir, '11-chapter2.html'), '旧版');
    for (const audit of [auditRepo, auditDshRepo]) {
      const report = audit({ root, scope: 'presentation' });
      assert.deepEqual(report.findings.filter(f => f.rule === 'link-missing').map(f => f.line), [2, 3, 4]);
    }
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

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
    assert.equal(measure(svg, raster, 180, 'width=153mm', layout).printWidth,
      measure(svg, raster, 180, 'width=143mm', layout).printWidth);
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
