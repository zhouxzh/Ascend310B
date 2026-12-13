/**
 * Sync the skills shipped by this repository's plugins into the project-scoped
 * skill directory that DSH reads first.
 *
 * DSH resolves skill roots in rank order:
 *
 *   100  <projectRoot>/.dsh/skills
 *   200  <projectRoot>/.agents/skills
 *   300  Config.customSkills…
 *
 * A project-scoped skill therefore wins over the user-level copy in
 * `$DSH_HOME/skills`, which means a fresh clone gets the repository's rules
 * without a manual install. Local plugins supply the project copy. This script also
 * syncs the tutorial reference into the ChatGPT plugin. `--check` fails when an available source drifts.
 *
 * Usage:
 *   node tools/sync-repo-skills.mjs          # write .dsh/skills
 *   node tools/sync-repo-skills.mjs --check  # verify only, exit 1 on drift
 */

import { existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { basename, dirname, join, relative, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const scriptDir = dirname(fileURLToPath(import.meta.url));
const repoRoot = resolve(scriptDir, '..');
const targetRoot = join(repoRoot, '.dsh', 'skills');
const checkOnly = process.argv.includes('--check');

// Only project writing skills are shared. Each host keeps its own entry point.
const writingRoot = join(scriptDir, 'chatgpt-plugin-ascend310b-writing', 'skills');
const sources = [
	join(scriptDir, 'dsh-plugin-ascend310b-debug', 'skills'),
	join(scriptDir, 'dsh-tutorial-writing', 'skills'),
	writingRoot
];
const sharedWriting = new Set([
	'ascend310b-code-docs', 'ascend310b-curriculum-planning', 'ascend310b-writing',
	'ascend310b-diagram-design', 'ascend310b-patent-disclosure'
]);

/** Collect all files in a skill directory, including future references/. */
function walk(directory, found = []) {
	for (const entry of readdirSync(directory, { withFileTypes: true })) {
		const path = join(directory, entry.name);
		if (entry.name === '__pycache__' || entry.name.endsWith('.pyc')) continue;
		if (entry.isDirectory()) walk(path, found);
		else if (entry.isFile()) found.push(path);
	}
	return found;
}

const skills = [];
for (const sourceRoot of sources) {
	if (!existsSync(sourceRoot)) continue;
	for (const entry of readdirSync(sourceRoot, { withFileTypes: true })) {
		if (!entry.isDirectory()) continue;
		if (sourceRoot === writingRoot && (entry.name === 'ascend310b-writing-suite' || (!sharedWriting.has(entry.name) && !entry.name.startsWith('ascend310b-writing-')))) continue;
		const sourceDir = join(sourceRoot, entry.name);
		const hasSkillFile = existsSync(join(sourceDir, 'SKILL.md'));
		if (hasSkillFile) {
			skills.push({ sourceDir, targetDir: join(targetRoot, entry.name) });
		}
	}
}
if (skills.length === 0) {
	console.error('没有找到任何插件 skill。');
	process.exit(1);
}

let drift = 0;
let filesCopied = 0;
const debugRoot = join(scriptDir, 'chatgpt-plugin-ascend310b-debug');
const debugNames = root => readdirSync(root, { withFileTypes: true }).filter(entry => entry.isDirectory() && existsSync(join(root, entry.name, 'SKILL.md'))).map(entry => entry.name).sort();
if (debugNames(sources[0]).join() !== debugNames(join(debugRoot, 'skills')).join()) throw new Error('两端的昇腾310B调试技能名称不一致。');
const debugFiles = ['compat.js', 'parse-probe.js', 'env-probe.js'].map(name => join(scriptDir, 'dsh-plugin-ascend310b-debug', 'lib', name));
debugFiles.push(join(repoRoot, 'samples', 'case-index.json'));
for (const source of debugFiles) {
	const target = join(debugRoot, 'lib', 'shared', basename(source));
	const content = readFileSync(source, 'utf8');
	if (existsSync(target) && readFileSync(target, 'utf8') === content) continue;
	drift++;
	if (checkOnly) console.error('未同步', relative(repoRoot, target));
	else {
		mkdirSync(dirname(target), { recursive: true });
		writeFileSync(target, content, 'utf8');
		filesCopied++;
	}
}
const tutorialReference = join('skills', 'ascend310b-tutorial-writing', 'references');
const syncDirectories = [
	...skills,
	{
		sourceDir: join(scriptDir, 'dsh-tutorial-writing', tutorialReference),
		targetDir: join(scriptDir, 'chatgpt-plugin-ascend310b-writing', tutorialReference)
	}
];
for (const { sourceDir, targetDir } of syncDirectories) {
	const targetLabel = relative(repoRoot, targetDir).replaceAll('\\', '/');
	let skillDrift = 0;
	for (const source of walk(sourceDir)) {
		const rel = relative(sourceDir, source).replaceAll('\\', '/');
		const target = join(targetDir, rel);
		const shipped = readFileSync(source, 'utf8');
		const installed = existsSync(target) ? readFileSync(target, 'utf8') : null;
		if (installed === shipped) continue;
		skillDrift += 1;
		if (checkOnly) {
			console.log(`  差异  ${targetLabel}/${rel}  ${installed === null ? '未生成' : '内容不同'}`);
			continue;
		}
		mkdirSync(dirname(target), { recursive: true });
		writeFileSync(target, shipped, 'utf8');
		filesCopied += 1;
	}
	drift += skillDrift;
	if (skillDrift === 0) console.log(`  OK    ${targetLabel}`);
	else if (!checkOnly) console.log(`  已同步 ${targetLabel}（${skillDrift} 个文件）`);
}

if (checkOnly && drift > 0) {
	console.error(`\n${drift} 个 skill 文件与插件内版本不一致；运行 node tools/sync-repo-skills.mjs。`);
	process.exit(1);
}
console.log(
	`\n${skills.length} 个项目 skill 和 ChatGPT 教程参考 ${checkOnly ? '已核对' : `已同步（${filesCopied} 个文件）`}。` +
		' DSH 以 rank 100 读取该目录，优先于用户目录。'
);
