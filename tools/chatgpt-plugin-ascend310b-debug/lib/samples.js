import { existsSync, readFileSync } from 'node:fs';
import { join } from 'node:path';

const CATALOG = Object.freeze([
	{ id: 'chapter4-pyacl', title: 'PyACL 应用开发基础', path: 'samples/chapter4', tags: ['acl', 'pyacl', 'om', 'inference'] },
	{ id: 'chapter6-dvpp', title: 'DVPP 视频处理基础', path: 'samples/chapter6', tags: ['dvpp', 'vdec', 'venc', 'video'] },
]);

function catalog(repoRoot) {
	const local = repoRoot && join(repoRoot, 'samples', 'case-index.json');
	const source = local && existsSync(local) ? local : new URL('./shared/case-index.json', import.meta.url);
	const extra = { case4: ['camera','fastapi','onnx','om'], case8: ['camera','mediapipe','v4l2'], case9: ['mindspore','llm','service'] };
	return CATALOG.concat(JSON.parse(readFileSync(source, 'utf8')).cases.map(({id, slug, title_zh, sample, keywords}) => ({
		id: id + '-' + slug, title: '案例 ' + id.slice(4) + '：' + title_zh, path: sample, tags: [...keywords, ...(extra[id] ?? [])]
	})));
}

export function searchSamples(repoRoot, query = '', limit = 8) {
	const words = String(query).toLowerCase().split(/\s+/u).filter(Boolean);
	const boundedLimit = Number.isInteger(limit) ? Math.min(Math.max(limit, 1), 20) : 8;
	return catalog(repoRoot)
		.map((sample) => {
			const haystack = `${sample.id} ${sample.title} ${sample.tags.join(' ')}`.toLowerCase();
			const score = words.length === 0 ? 1 : words.reduce((total, word) => total + (haystack.includes(word) ? 1 : 0), 0);
			return { ...sample, score, exists: repoRoot === null ? null : existsSync(join(repoRoot, sample.path)) };
		})
		.filter((sample) => sample.score > 0)
		.sort((left, right) => right.score - left.score || left.id.localeCompare(right.id))
		.slice(0, boundedLimit);
}
