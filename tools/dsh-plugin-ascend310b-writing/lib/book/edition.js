import { execFileSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { join } from 'node:path';

const clock = new Intl.DateTimeFormat('zh-CN', {
	timeZone: 'Asia/Shanghai', year: 'numeric', month: 'numeric', day: 'numeric',
	hour: '2-digit', minute: '2-digit', hourCycle: 'h23'
});

// Match the VuePress metadata elements, never contributor names in article prose.
export function editionErrors(html, first, last, showCredit = true) {
	const errors = [];
	const page = html.replace(/<!--[\s\S]*?-->|<(script|style|pre)\b[^>]*>[\s\S]*?<\/\1>/giu, '');
	const credits = [...page.matchAll(/<div\b[^>]*class="contributors"[^>]*>([\s\S]*?)<\/div>/gu)];
	const names = credits.flatMap(m => [...m[1].matchAll(/<span\b[^>]*class="vp-meta-info"[^>]*>([\s\S]*?)<\/span>/gu)]
		.map(n => n[1].replace(/<[^>]+>/gu, '').trim()));
	if (showCredit ? credits.length !== 1 || names.length !== 1 || names[0] !== '周贤中' : credits.length > 0) {
		errors.push(['site-edition-credit', showCredit ? '本版贡献者栏应只显示周贤中。' : '首页和作者简介不显示贡献者栏。']);
	}
	for (const [key, time] of [['published', first], ['modified', last]]) {
		const tags = [...page.matchAll(/<meta\b[^>]*>/gu)].filter(m => m[0].includes('property="article:' + key + '_time"'));
		if (tags.length !== 1 || Date.parse(/content="([^"]+)"/u.exec(tags[0][0])?.[1]) !== time) {
			errors.push(['site-git-time', '文章时间元数据与Git历史不符，检查 article:' + key + '_time。']);
		}
	}
	if (showCredit) {
		const published = /<span data-allow-mismatch="text">([^<]+)<\/span>/u.exec(page)?.[1];
		const updated = /<time\b[^>]*class="vp-meta-info"[^>]*>([^<]+)<\/time>/u.exec(page);
		if (published !== clock.format(first).split(' ')[0] || updated?.[1] !== clock.format(last)
			|| Date.parse(/datetime="([^"]+)"/u.exec(updated?.[0] ?? '')?.[1]) !== last) {
			errors.push(['site-visible-date', '首发日期或最近更新时间与Git历史不符，按上海时区核对。']);
		}
	}
	return errors;
}

export function collectEditionFindings(root, dist) {
	const findings = [];
	const add = (file, rule, message) => findings.push({ file, rule, message, severity: 'error', line: 1 });
	const git = (...args) => execFileSync('git', args, { cwd: root, encoding: 'utf8', windowsHide: true }).trim();
	try {
		if (git('rev-parse', '--is-shallow-repository') !== 'false') {
			add('src/.vuepress/config.ts', 'site-git-history', '缺少完整Git历史，无法核对首发日期。');
			return findings;
		}
		for (const file of git('ls-files', '--', 'src/*.md').split('\n')) {
			if (!file || (file.startsWith('src/presentation/') && file !== 'src/presentation/README.md')) continue;
			const path = join(dist, file.slice(4).replace(/(^|\/)README\.md$/u, '$1index.md').replace(/\.md$/u, '.html'));
			if (!existsSync(path)) {
				add(file, 'site-edition-page', '缺少对应网页，无法核对署名和日期。');
				continue;
			}
			const log = git('log', '--follow', '--format=%at', '--', file);
			if (!log) {
				add(file, 'site-git-history', '稿件缺少可核对的Git历史。');
				continue;
			}
			const times = log.split('\n').map(v => Number(v) * 1000);
			const show = file !== 'src/README.md' && file !== 'src/portfolio.md';
			for (const [rule, message] of editionErrors(readFileSync(path, 'utf8'), Math.min(...times), Math.max(...times), show)) {
				add(file, rule, message);
			}
		}
	} catch {
		add('src/.vuepress/config.ts', 'site-git-history', '无法读取稿件历史或页面，请检查Git工作区及构建目录。');
	}
	return findings;
}
