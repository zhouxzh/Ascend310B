/**
 * Audit the figures that carry the structure of the textbook: raster images and
 * their Graphviz `.dot` sources.
 *
 * Two different failure classes live here.
 *
 * Images are auditing targets for both outputs. A 2 MB screenshot makes the
 * web page slow and the PDF large; an image with no alternative text is
 * invisible to a reader that cannot see it; an image nobody references is
 * dead weight in the repository; and Markdown that points at a missing file
 * renders as a broken box in BOTH the site and the PDF.
 *
 * Structure diagrams are edited as `.dot` and rendered to PNG. That pair can
 * drift: the `.dot` changes and the PNG is not rebuilt, or the `.dot` is
 * deleted while the PNG survives. Graphviz also silently falls back to a font
 * without CJK glyphs, which turns every Chinese label into boxes — a defect
 * that only shows up when the diagram is already in the book.
 *
 * @module dsh-plugin-ascend310b-writing/figures
 */

import { createHash } from 'node:crypto';
import { inspectTypography, stageColorIssues } from '../../skills/ascend310b-writing-dot/scripts/typography.mjs';
import { checkContent } from '../../skills/ascend310b-writing-dot/scripts/content.mjs';
import { existsSync, readFileSync, readdirSync, statSync } from 'node:fs';
import { dirname, extname, join, relative, resolve, sep } from 'node:path';

const IMAGE_EXTENSIONS = new Set(['.png', '.jpg', '.jpeg', '.webp']);
const WARN_IMAGE_BYTES = 1 * 1024 * 1024;
const ERROR_IMAGE_BYTES = 1.5 * 1024 * 1024;
const WARN_IMAGE_WIDTH = 1600;
const WARN_IMAGE_HEIGHT = 1000;
const ERROR_IMAGE_WIDTH = 2400;
const ERROR_IMAGE_HEIGHT = 1500;
const DEFAULT_GRAPHVIZ_DPI = 96;
const TEX_POINTS_PER_INCH = 72.27;
const PRINT_FONT_TOLERANCE = 0.5;
const IMAGE_BASELINE = 'docs/audits/image-audit-baseline.json';
// A Graphviz label can hold several lines separated by `\l`; the box is only
// cramped when one line is long, so the limit applies per line.
const LONG_DOT_LABEL = 44;
const CJK = /[\u4e00-\u9fff]/u;
const CJK_FONTS = /(?:Noto|Source Han|思源|SimHei|SimSun|Microsoft YaHei|WenQuanYi|PingFang|Heiti|黑体)/iu;

/**
 * Read the pixel size of a PNG or JPEG from its header.
 *
 * @param {string} file - absolute path.
 * @returns {{ width: number, height: number } | null} The size, when known.
 */
export function imageSize(file) {
	let buffer;
	try {
		buffer = readFileSync(file);
	} catch {
		return null;
	}
	if (buffer.length > 24 && buffer[0] === 0x89 && buffer.toString('ascii', 1, 4) === 'PNG') {
		return { width: buffer.readUInt32BE(16), height: buffer.readUInt32BE(20) };
	}
	if (
		buffer.length >= 30 &&
		buffer.toString('ascii', 0, 4) === 'RIFF' &&
		buffer.toString('ascii', 8, 12) === 'WEBP'
	) {
		const chunk = buffer.toString('ascii', 12, 16);
		if (chunk === 'VP8X') {
			return {
				width: 1 + buffer.readUIntLE(24, 3),
				height: 1 + buffer.readUIntLE(27, 3)
			};
		}
		if (chunk === 'VP8L' && buffer[20] === 0x2f) {
			const bits = buffer.readUInt32LE(21);
			return {
				width: 1 + (bits & 0x3fff),
				height: 1 + ((bits >>> 14) & 0x3fff)
			};
		}
		if (chunk === 'VP8 ' && buffer[23] === 0x9d && buffer[24] === 0x01 && buffer[25] === 0x2a) {
			return {
				width: buffer.readUInt16LE(26) & 0x3fff,
				height: buffer.readUInt16LE(28) & 0x3fff
			};
		}
	}
	if (buffer.length > 4 && buffer[0] === 0xff && buffer[1] === 0xd8) {
		let offset = 2;
		while (offset + 9 < buffer.length) {
			if (buffer[offset] !== 0xff) {
				offset += 1;
				continue;
			}
			const marker = buffer[offset + 1];
			const length = buffer.readUInt16BE(offset + 2);
			// SOF0..SOF15, excluding DHT(c4), JPG(c8) and DAC(cc).
			if (marker >= 0xc0 && marker <= 0xcf && ![0xc4, 0xc8, 0xcc].includes(marker)) {
				return { height: buffer.readUInt16BE(offset + 5), width: buffer.readUInt16BE(offset + 7) };
			}
			offset += 2 + length;
		}
	}
	return null;
}

/** List files under a directory, skipping generated site trees. */
function walk(directory, prefix = '', out = []) {
	let entries;
	try {
		entries = readdirSync(directory, { withFileTypes: true });
	} catch {
		return out;
	}
	for (const entry of entries) {
		const rel = prefix === '' ? entry.name : `${prefix}/${entry.name}`;
		if (entry.isDirectory()) {
			if (['.vuepress', 'node_modules', '.git'].includes(entry.name)) continue;
			walk(join(directory, entry.name), rel, out);
		} else if (entry.isFile()) {
			out.push({ absolute: join(directory, entry.name), relative: rel });
		}
	}
	return out;
}

/**
 * Collect every Markdown body the figure audit should look at.
 *
 * @param {object} settings - resolved layout.
 * @returns {Array<{ file: string, text: string }>} Manuscripts.
 */
function manuscripts(settings, root) {
	const out = [];
	for (const part of settings.parts) {
		if (part.files !== undefined) continue;
		const directory = join(root, part.dir);
		let names;
		try {
			names = readdirSync(directory);
		} catch {
			continue;
		}
		for (const name of names) {
			if (!name.endsWith('.md')) continue;
			try {
				out.push({ file: `${part.dir}/${name}`, text: readFileSync(join(directory, name), 'utf8') });
			} catch {
				// Unreadable files are surfaced by other checks.
			}
		}
	}
	return out;
}

function printLayout(root) {
	let source = '';
	try {
		source = readFileSync(join(root, 'latex', 'book.tex'), 'utf8');
	} catch {
		// The defaults match the textbook's standard trim and margins.
	}
	const mm = (name, fallback) => Number(new RegExp(
		`\\b${name}\\s*=\\s*([0-9.]+)mm`, 'u'
	).exec(source)?.[1] ?? fallback);
	return {
		bodyPt: Number(/\bfontsize\s*=\s*([0-9.]+)pt/u.exec(source)?.[1] ?? 10.5),
		textWidthPt: (mm('paperwidth', 185) - mm('left', 21) - mm('right', 21))
			* TEX_POINTS_PER_INCH / 25.4,
		textHeightPt: (mm('paperheight', 260) - mm('top', 20) - mm('bottom', 24))
			* TEX_POINTS_PER_INCH / 25.4
	};
}

function dimensionPt(value, referencePt) {
	const match = /^([0-9.]+)(%|mm|cm|in|pt|px)?$/u.exec(value ?? '');
	if (!match) return null;
	const multipliers = {
		'%': referencePt / 100, mm: TEX_POINTS_PER_INCH / 25.4,
		cm: TEX_POINTS_PER_INCH / 2.54, in: TEX_POINTS_PER_INCH,
		pt: 1, px: TEX_POINTS_PER_INCH / 96
	};
	const points = Number(match[1]) * multipliers[match[2] ?? 'px'];
	return points > 0 && Number.isFinite(points) ? points : null;
}

/** Calculate label sizes after the actual SVG rendering and textbook PDF scaling. */
export function measurePrintFont(svg, raster, dpi, attributes, layout, format = 'png') {
	// Pandoc treats a bare fig: identifier as literal text, so its width is not applied.
	if (/(?:^|\s)fig:[^\s}]+/u.test(attributes)) return null;
	const box = /\bviewBox="[^"]*?\s+([0-9.]+)\s+([0-9.]+)"/u.exec(svg);
	const transform = /<g\b[^>]*class="graph"[^>]*transform="scale\(([0-9.]+)[ ,]+([0-9.]+)\)/u.exec(svg);
	const sizes = [...svg.matchAll(/<text\b[^>]*\bfont-size="([0-9.]+)"/gu)].map(match => Number(match[1]));
	if (!box || !transform || !sizes.length || !raster || !dpi) return null;
	const width = Number(box[1]);
	const height = Number(box[2]);
	if (width <= 0 || height <= 0 || Math.abs((width / height) / (raster.width / raster.height) - 1) > 0.03) return null;
	const attr = (name) => new RegExp(`\\b${name}\\s*=\\s*"?([0-9.]+(?:%|mm|cm|in|pt|px)?)`, 'u').exec(attributes)?.[1];
	// Match the absolute-width cap in latex/textbook-captions.lua. Percent
	// widths are relative to the current text column, not this cap.
	const widthAttr = attr('width');
	let requestedWidth = dimensionPt(widthAttr, layout.textWidthPt);
	if (requestedWidth && /(?:mm|cm|in|pt|px)$/u.test(widthAttr)) {
		requestedWidth = Math.min(requestedWidth, 143 * TEX_POINTS_PER_INCH / 25.4);
	}
	const requestedHeight = dimensionPt(attr('height'), layout.textHeightPt);
	const naturalWidth = format === 'svg'
		? dimensionPt(/<svg\b[^>]*\bwidth="([^"]+)"/u.exec(svg)?.[1], layout.textWidthPt)
		: raster.width * TEX_POINTS_PER_INCH / dpi;
	if (naturalWidth === null) return null;
	let printWidth = requestedWidth ?? Math.min(naturalWidth, layout.textWidthPt);
	if (requestedHeight || requestedWidth) {
		printWidth = Math.min(printWidth, (requestedHeight ?? layout.textHeightPt) * width / height);
	}
	const scale = Number(transform[2]) * printWidth / width;
	return { minPt: Math.min(...sizes) * scale, maxPt: Math.max(...sizes) * scale, printWidth };
}

// graphicx trim uses big points (1/72 inch), not pixels. Read PNG pHYs
// when available. XeLaTeX uses 72 dpi for PNGs without physical units.
function checkPrintCrops(target, attributes, file, line, findings) {
	const crops = /\bpdf-(?:details|panels)="([^"]+)"/u.exec(attributes)?.[1];
	if (!crops || !/\.png$/iu.test(target)) return;
	const size = imageSize(target);
	if (!size) return;
	const data = readFileSync(target);
	let dx = 72, dy = 72;
	for (let offset = 8; offset + 12 <= data.length;) {
		const length = data.readUInt32BE(offset);
		const type = data.toString('ascii', offset + 4, offset + 8);
		if (offset + length + 12 > data.length || type === 'IDAT') break;
		if (type === 'pHYs' && length === 9 && data[offset + 16] === 1) {
			dx = data.readUInt32BE(offset + 8) * 0.0254 || 72;
			dy = data.readUInt32BE(offset + 12) * 0.0254 || 72;
			break;
		}
		offset += length + 12;
	}
	for (const crop of crops.split(';')) {
		const margins = crop.split(',').map(Number);
		const [left, bottom, right, top] = margins;
		if (margins.length !== 4 || margins.some(n => !Number.isFinite(n) || n < 0) ||
			left + right >= size.width * 72 / dx || top + bottom >= size.height * 72 / dy) {
			findings.push({ rule: 'pdf-crop-invalid', severity: 'error', file, line,
				message: '印刷裁剪范围无效，请根据图片尺寸与分辨率重新核对边距 ' + crop });
		}
	}
}

// Graphviz writes text in a common coordinate system. Only infer reading
// order for a continuous numbered sequence, never from DOT declaration order.
export function reversedStageRows(svg) {
	const steps = [];
	for (const [, attrs, label] of svg.matchAll(/<text\b([^>]*)>([^<]*)<\/text>/gu)) {
		const num = /^\s*(\d{1,3})[.、．]\s*(?=[^\d\s])/u.exec(label);
		const x = Number(/\bx="(-?[\d.]+)"/u.exec(attrs)?.[1]);
		const y = Number(/\by="(-?[\d.]+)"/u.exec(attrs)?.[1]);
		if (num && Number.isFinite(x) && Number.isFinite(y)) steps.push({ n: Number(num[1]), x, y });
	}
	steps.sort((a, b) => a.n - b.n);
	if (steps.length < 4 || steps.some((s, i) => s.n !== i + 1)) return [];
	const rows = [];
	for (const step of steps) {
		const row = rows.at(-1);
		if (row && step.y < row[0].y - 2) return [];
		if (!row || step.y > row[0].y + 2) rows.push([step]);
		else row.push(step);
	}
	if (rows.filter(row => row.length > 1).length < 2) return [];
	return rows.filter(row => row.some((step, i) => i > 0 && step.x < row[i - 1].x))
		.map(row => row.map(step => step.n).join('、'));
}

function checkPanelReferences(target, file, index, text, findings) {
	const dot = target.replace(/\.(png|svg)$/iu, '.dot');
	if (dot === target || !existsSync(dot)) return;
	const panels = [...readFileSync(dot, 'utf8').matchAll(/^\s*panel_([a-z])\s*\[([^\]]*)\]/gmu)];
	if (!panels.length) return;
	const warn = (rule, message) => findings.push({ rule, message, file, line: index + 1, severity: 'warning' });
	const letters = panels.map((_, i) => String.fromCharCode(97 + i));
	const titles = panels.map(([, , attrs]) => /\blabel\s*=\s*"([^"]*)"/u.exec(attrs)?.[1]?.trim() ?? '');
	if (panels.length < 2 || panels.some(([, id], i) => id !== letters[i] ||
		!titles[i].startsWith('（' + id + '）') || !titles[i].slice(3).trim())) {
		warn('dot-panel-title', '按阅读顺序从（a）开始连续编号，每幅子图下方写出独立题名。');
	}
	const lines = text.split(/\r?\n/u);
	const caption = lines.slice(index + 1, index + 5).find(s => s.trim());
	const number = /^\s*\*{0,2}图\s*(\d+(?:[.-]\d+)*)\s+\S/u.exec(caption ?? '')?.[1];
	if (!number) {
		warn('dot-panel-caption', '组合图下方需要一个总图号和总图题。');
		return;
	}
	const prose = text.replace(/^ *(\x60{3,}|~{3,})[^\n]*\n[\s\S]*?^ *\1 *\r?$/gmu, '')
		.replace(/<!--[\s\S]*?-->/gu, '').split(/\r?\n/u)
		.filter(s => !/^\s*(?:!\[|\**图\s*\d+\s+)/u.test(s)).join('\n');
	const refs = [...prose.matchAll(/图\s*(\d+(?:[.-]\d+)*)\s*（([a-z])）/gu)]
		.filter(m => m[1] === number).map(m => m[2]);
	const byPosition = [...prose.matchAll(/图\s*(\d+(?:[.-]\d+)*)\s*(?:的)?[左右](?:侧|图|边)/gu)].some(m => m[1] === number);
	if (byPosition || refs.some(id => !letters.includes(id)) || letters.some(id => !refs.includes(id))) {
		warn('dot-panel-reference', '分别说明子图时请使用图' + number + '（a）等完整编号，核对各子图与正文的对应关系。');
	}
}

function collectPrintFontFinding(root, file, line, target, attributes, layout, findings) {
	if (!/\.(?:png|svg)$/iu.test(target)) return;
	const dot = target.replace(/\.(?:png|svg)$/iu, '.dot');
	if (!existsSync(dot)) return;
	const svgPath = dot.replace(/\.dot$/iu, '.svg');
	const pngPath = dot.replace(/\.dot$/iu, '.png');
	let measurement;
	try {
		const source = readFileSync(dot, 'utf8');
		const dpi = Number(/\bdpi\s*=\s*([0-9.]+)/u.exec(source)?.[1] ?? DEFAULT_GRAPHVIZ_DPI);
		if (statSync(svgPath).mtimeMs >= statSync(dot).mtimeMs) {
			measurement = measurePrintFont(readFileSync(svgPath, 'utf8'), imageSize(pngPath), dpi, attributes, layout,
				extname(target).slice(1).toLowerCase());
		}
	} catch {
		// An unverifiable drawing needs visual PDF review instead of a guessed font size.
	}
	const name = relative(root, target).split(sep).join('/');
	if (!measurement) {
		findings.push({ rule: 'dot-print-font-unverified', severity: 'warning', file, line,
			message: `${name} 无法核算最终印刷字号（需要与 PNG 同源、最新的 SVG）；必须实测 PDF 图中文字与正文字号。` });
		return;
	}
	const { minPt, maxPt } = measurement;
	if (minPt < layout.bodyPt - PRINT_FONT_TOLERANCE || maxPt > layout.bodyPt + PRINT_FONT_TOLERANCE) {
		findings.push({ rule: 'dot-print-font-size', severity: 'error', file, line,
			message: `${name} 按 PDF 插图宽度计算的标签字号为 ${minPt.toFixed(2)}–${maxPt.toFixed(2)}pt，正文为 ${layout.bodyPt}pt；须调整图的实际宽度、布局和字号（容差 ±${PRINT_FONT_TOLERANCE}pt）。` });
		return false;
	}
	return true;
}

/**
 * Audit images and structure-diagram sources under the manuscript parts.
 *
 * @param {object} options - inputs.
 * @param {string} options.root - repository root.
 * @param {object} options.settings - resolved layout.
 * @returns {{ findings: Array<object>, images: number, dots: number, heavy: number }} The result.
 */
export function collectFigureFindings({ root, settings }) {
	const docs = manuscripts(settings, root);
	const referenced = new Set();
	const verifiedPrint = new Set();
	const findings = [];
	for (const [file, check] of [
		['latex/book.tex', s => /\\usepackage\[[^\]]*\bfont\s*=\s*normalsize\b[^\]]*\]\{caption\}/u.test(s)
			&& !/\\captionsetup(?:\[[^\]]*\])?\{[^}]*\bfont\s*=\s*(?:small|footnotesize|scriptsize)\b/u.test(s)],
		['latex/textbook-captions.lua', s => {
			const panel = /local function panel_column[\s\S]*?\nend/u.exec(s)?.[0] ?? '';
			return (panel.match(/\\\\normalsize\b/gu) ?? []).length >= 2 &&
				!/\\\\(?:small|footnotesize|scriptsize)\b/u.test(panel);
		}]
	]) {
		const path = join(root, file);
		if (existsSync(path) && !check(readFileSync(path, 'utf8'))) {
			findings.push({rule:'caption-body-size', severity:'warning', file, line:1,
				message:'核对主模板图题、表题和组合图子图题及编号，均应使用正文 normalsize。'});
		}
	}
	const layout = printLayout(root);
	const catalog = 'scripts/textbook-image-sources.json';
	const retained = new Set();
	const archived = new Set();
	const originals = new Map();
	const problem = (file, message) => findings.push({ rule: 'image-source-invalid', severity: 'error', file, line: 1, message });
	if (existsSync(join(root, catalog))) {
		try {
			const { sources, archivedDot, originalResults = {} } = JSON.parse(readFileSync(join(root, catalog), 'utf8'));
			for (const [file, record] of Object.entries(originalResults)) {
				const image = join(root, file);
				const source = join(root, record.source);
				const matches = path => createHash('sha256').update(readFileSync(path)).digest('hex') === record.sha256;
				if (!existsSync(image) || !matches(image) || (existsSync(source) && !matches(source))) {
					problem(file, '结果图与对应会话的原始截图不一致，请核对模型、会话和图片来源');
				}
				if (record.view) {
					const view = join(root, record.view);
					if (!existsSync(view) || createHash('sha256').update(readFileSync(view)).digest('hex') !== record.viewSha256) {
						problem(record.view, '三维视窗裁图与已核对的原图区域不一致');
					}
					retained.add(file);
					originals.set(resolve(view).toLowerCase(), record.manuscript);
				} else originals.set(resolve(image).toLowerCase(), record.manuscript);
			}
			for (const [file, record] of Object.entries(sources)) {
				const path = join(root, file);
				if (!record.role || !existsSync(join(root, record.proof)) || !existsSync(path)
					|| createHash('sha256').update(readFileSync(path)).digest('hex') !== record.sha256) {
					problem(file, '原始素材、用途依据或校验值已变化，请核对来源');
				} else retained.add(file);
			}
			for (const [file, digest] of Object.entries(archivedDot)) {
				const path = join(root, file);
				if (!existsSync(path) || createHash('sha256').update(readFileSync(path, 'utf8').replace(/\r\n/gu, '\n')).digest('hex') !== digest) {
					problem(file, '存档图源发生了变化，请核对是否需要恢复出版配图');
				} else archived.add(file);
			}
		} catch {
			problem(catalog, '无法读取原图与制图素材清单');
		}
	}
	const baseline = new Map();
	try {
		const payload = JSON.parse(readFileSync(join(root, IMAGE_BASELINE), 'utf8'));
		for (const entry of payload.entries ?? []) {
			if (typeof entry.rule === 'string' && typeof entry.file === 'string') {
				baseline.set(`${entry.rule}\0${entry.file.replaceAll('\\', '/')}`, false);
			}
		}
	} catch {
		// A missing or malformed baseline must not hide new findings.
	}

	// --- alternative text and missing targets ------------------------------
	for (const { file, text: raw } of docs) {
		const visible = raw.replace(/<!--[\s\S]*?-->|^[ \t]*(`{3,}|~{3,})[^\n]*\n[\s\S]*?^[ \t]*\1[ \t]*\r?$/gmu,
			value => value.replace(/[^\n]/gu, ' '));
		const text = visible.replace(/`[^`\n]+`/gu, value => ' '.repeat(value.length));
		for (const m of visible.matchAll(/^[ \t]*\*图\d+　([^\n]*)/gmu)) {
			if (/[\w-]\.(?:bt|jsonl?|csv|py|sh|png|log|ply|txt|om|onnx)\b/iu.test(m[1])) {
				findings.push({ rule: 'figure-caption-filename', severity: 'warning', file, line: visible.slice(0, m.index).split('\n').length,
					message: '图注应说明画面与读图方法，文件名移到操作正文。' });
			}
		}
		// Marp also embeds screenshots with HTML, sometimes across several lines.
		for (const match of text.matchAll(/<(?:img\b[^>]*?\ssrc|a\b[^>]*?\shref)\s*=\s*["']([^"']+)["']|(?<!!)\[[^\]]*\]\(([^)\s]+)\)/giu)) {
			const src = (match[1] ?? match[2]).split(/[?#]/u)[0];
			if (!/\.(?:png|jpe?g|webp|svg)$/iu.test(src)) continue;
			if (/^(?:https?:|data:|\/\/)/iu.test(src)) continue;
			const dir = src.startsWith('/') ? join(root, settings.sourceRoot, '.vuepress/public') : dirname(join(root, file));
			try {
				referenced.add(resolve(dir, decodeURIComponent(src.replace(/^\/+/u, ''))).toLowerCase());
			} catch { problem(file, '图片链接编码无效'); }
		}
		text.split(/\r?\n/u).forEach((line, index) => {
			if (/!\[[^\]]*(?:命令窗口|命令行截图|终端截图|终端窗口)[^\]]*\]\(|!\[[^\]]*\]\((?:[^)]*\/)?(?:terminal|powershell|cmd)(?:[.-])/iu.test(line)) {
				findings.push({ rule: 'figure-terminal-review', severity: 'warning', file, line: index + 1,
					message: '请核对是否为命令窗口。教材和课件使用实际结果图，命令和成功判据写入正文。' });
			}
			if (/!\[\s*\]\(/u.test(line)) {
				findings.push({
					rule: 'image-alt-missing',
					severity: 'warning',
					file,
					line: index + 1,
					message: '图片缺少替代文字；网页与 PDF 都需要 alt 才能被朗读和检索'
				});
			}
			for (const match of line.matchAll(/!\[[^\]]*\]\(([^)\s]+)[^)]*\)(?:\{([^}]*)\})?/gu)) {
				if (/(?:^|\s)fig:[^\s}]+/u.test(match[2] ?? '')) {
					findings.push({ rule: 'image-attribute-invalid', severity: 'error', file, line: index + 1,
						message: '图片属性中的 fig: 标识缺少 #；Pandoc 会把属性输出为正文，宽度也不会生效' });
				}
				const target = match[1].replace(/^<|>$/gu, '');
				if (/^(?:https?:|data:)/iu.test(target)) continue;
				const dir = target.startsWith('/') ? join(root, settings.sourceRoot, '.vuepress/public') : dirname(join(root, file));
				let absolute;
				try { absolute = resolve(dir, decodeURIComponent(target.split(/[?#]/u)[0].replace(/^\/+/u, ''))); }
				catch { problem(file, '图片路径编码无效'); continue; }
				referenced.add(absolute.toLowerCase());
				if (originals.get(absolute.toLowerCase()) === file) originals.delete(absolute.toLowerCase());
				if (/^src\/(?:book|experiment|appendix)\//u.test(file)) {
					checkPrintCrops(absolute, match[2] ?? '', file, index + 1, findings);
					checkPanelReferences(absolute, file, index, text, findings);
					if (collectPrintFontFinding(root, file, index + 1, absolute, match[2] ?? '', layout, findings)) {
						verifiedPrint.add(absolute.toLowerCase());
					}
				}
			}
		});
	}

	// --- raster figures -----------------------------------------------------
	for (const [image, file] of originals) {
		problem(file, '正文缺少已核对来源的原始结果图 ' + relative(root, image));
	}
	const imageFiles = [];
	for (const part of settings.parts) {
		if (part.files !== undefined) continue;
		const directory = join(root, part.dir);
		for (const entry of walk(directory)) {
			if (!IMAGE_EXTENSIONS.has(extname(entry.relative).toLowerCase())) continue;
			imageFiles.push(entry.absolute);
		}
	}
	let heavy = 0;
	const imageHashes = new Map();
	for (const file of imageFiles) {
		const rel = relative(root, file).split(sep).join('/');
		let bytes = 0;
		try {
			bytes = statSync(file).size;
			if (!referenced.has(resolve(file).toLowerCase())) {
				if (retained.has(rel)) continue;
				findings.push({ rule: 'image-orphan', severity: 'info', file: rel, line: 1,
					message: '未发现教材或课件引用，请核对是否为工程记录或保留的原图。' });
				continue;
			}
			const hash = createHash('sha256').update(readFileSync(file)).digest('hex');
			const group = imageHashes.get(hash) ?? [];
			group.push(rel);
			imageHashes.set(hash, group);
		} catch {
			continue;
		}
		if (bytes > ERROR_IMAGE_BYTES) {
			heavy += 1;
			findings.push({
				rule: 'image-too-heavy',
				severity: 'error',
				file: rel,
				line: 1,
				message: `图片 ${(bytes / 1024 / 1024).toFixed(2)} MB，超过 ${(ERROR_IMAGE_BYTES / 1024 / 1024).toFixed(1)} MB 硬上限；先压缩或拆图再引用`
			});
		} else if (bytes > WARN_IMAGE_BYTES) {
			heavy += 1;
			findings.push({
				rule: 'image-too-heavy',
				severity: 'warning',
				file: rel,
				line: 1,
				message: `图片 ${(bytes / 1024 / 1024).toFixed(2)} MB，超过 ${(WARN_IMAGE_BYTES / 1024 / 1024).toFixed(1)} MB；应压缩后再引用`
			});
		}
		const size = imageSize(file);
		if (size !== null) {
			if (size.width > ERROR_IMAGE_WIDTH || size.height > ERROR_IMAGE_HEIGHT) {
				findings.push({
					rule: 'image-too-wide',
					severity: 'error',
					file: rel,
					line: 1,
					message: `图片 ${size.width}×${size.height} 超过 ${ERROR_IMAGE_WIDTH}×${ERROR_IMAGE_HEIGHT} 硬上限；必须拆图或重新生成`
				});
			// A high-DPI diagram with measured print labels has a physical
			// target. Still enforce pixel/byte caps above and web scale in the browser.
			} else if (!verifiedPrint.has(resolve(file).toLowerCase()) &&
				(size.width > WARN_IMAGE_WIDTH || size.height > WARN_IMAGE_HEIGHT)) {
				findings.push({
					rule: 'image-too-wide',
					severity: 'warning',
					file: rel,
					line: 1,
					message: `图片 ${size.width}×${size.height} 超过教材目标 ${WARN_IMAGE_WIDTH}×${WARN_IMAGE_HEIGHT}；网页显示时会明显缩小`
				});
			}
		}
	}
	for (const group of imageHashes.values()) {
		if (group.length < 2) continue;
		findings.push({
			rule: 'image-duplicate',
			severity: 'warning',
			file: group[0],
			line: 1,
			message: `图片字节完全相同：${group.join(', ')}；有不同板端/状态标签时不能当作独立证据`
		});
	}

	// --- Graphviz sources ---------------------------------------------------
	const dotFiles = [];
	for (const part of settings.parts) {
		if (part.files !== undefined) continue;
		const directory = join(root, part.dir);
		for (const entry of walk(directory)) {
			if (entry.relative.toLowerCase().endsWith('.dot')) dotFiles.push(entry.absolute);
		}
	}
	for (const file of dotFiles) {
		const rel = relative(root, file).split(sep).join('/');
		let text;
		try {
			text = readFileSync(file, 'utf8');
		} catch {
			continue;
		}
		const png = file.replace(/\.dot$/iu, '.png');
		const published = [png, file.replace(/\.dot$/iu, '.svg')].some(path => referenced.has(resolve(path).toLowerCase()));
		const stageSvg = file.replace(/\.dot$/iu, '.svg');
		const specPath = file.replace(/\.dot$/iu, '.figure.json');
		if (published && existsSync(specPath)) {
			let issues;
			try {
				if (!existsSync(stageSvg) || statSync(stageSvg).mtimeMs < statSync(file).mtimeMs)
					throw Error('缺少最新同源 SVG，无法核对图中信息');
				issues = checkContent(readFileSync(stageSvg, 'utf8'), JSON.parse(readFileSync(specPath, 'utf8')));
			} catch (error) {
				issues = [error.message];
			}
			if (issues.length) findings.push({ rule: 'dot-content-review', severity: 'error', file: rel, line: 1,
				message: issues.join('、') });
		}
		if (published && existsSync(stageSvg) && statSync(stageSvg).mtimeMs >= statSync(file).mtimeMs) {
			const svg = readFileSync(stageSvg, 'utf8');
			const palette = stageColorIssues(svg);
			if (palette.length) findings.push({ rule: 'dot-stage-palette', severity: 'warning', file: rel, line: 1,
				message: palette.join('、') });
			const reversed = reversedStageRows(svg);
			const blocks = inspectTypography(svg);
			for (const [rule, keys, hint] of [
				['dot-line-spacing', ['loose', 'tight'], '核对单倍行距及字形碰撞'],
				['dot-text-center', ['horizontal', 'vertical'], '核对逐行水平居中和整块垂直居中'],
				['dot-box-padding', ['padding'], '核对能否缩减多行框上下留白']
			]) {
				const hits = blocks.filter(v => v.issues.some(k => keys.includes(k)));
				if (hits.length) findings.push({ rule, severity: 'warning', file: rel, line: 1,
					message: hint + '（' + hits.length + ' 个候选框）。例如 ' + hits[0].labels.join(' / ') });
			}
			if (reversed.length) findings.push({ rule: 'dot-stage-order', severity: 'warning', file: rel, line: 1,
				message: '步骤 ' + reversed.join(' / ') + ' 向左排列。请核对是否为线性流程，阶段从上到下，阶段内从左到右。' });
		}
		if (!published && archived.has(rel) && !existsSync(png)) continue;
		if (published && /label\s*=\s*"[^"]*[\w-]\.(?:py|bt|csv|sh|jsonl?|c5raw|txt|om|onnx)\b/iu.test(text)) {
			findings.push({ rule: 'dot-label-filename', severity: 'warning', file: rel, line: 1,
				message: '图中请用操作或结果解释节点，文件名放在操作正文。' });
		}
		if (!existsSync(png)) {
			findings.push({
				rule: 'dot-pair-missing',
				severity: 'error',
				file: rel,
				line: 1,
				message: '结构图源文件没有同名 PNG；正文引用的是 PNG，读者会看到缺图'
			});
		} else {
			try {
				if (statSync(png).mtimeMs < statSync(file).mtimeMs) {
					findings.push({
						rule: 'dot-png-stale',
						severity: 'error',
						file: rel,
						line: 1,
						message: 'PNG 早于 .dot；修改结构图后必须重新渲染'
					});
				}
			} catch {
				// Stat failures are reported elsewhere.
			}
		}
		if (!/^\s*(?:strict\s+)?(?:di)?graph\b/mu.test(text)) {
			findings.push({
				rule: 'dot-invalid',
				severity: 'error',
				file: rel,
				line: 1,
				message: '缺少 graph/digraph 声明，Graphviz 无法解析'
			});
		}
		const sizeMatch = /\bsize\s*=\s*"([0-9.]+)\s*,\s*([0-9.]+)(?:\s*!)?\s*"/u.exec(text);
		// Graphviz size is a bounding box, not the output dimensions. The
		// image pass already checks actual PNGs. Estimate only without a raster.
		const renderedSize = existsSync(png) ? imageSize(png) : null;
		if (sizeMatch === null) {
			findings.push({
				rule: 'dot-size-missing',
				severity: 'warning',
				file: rel,
				line: 1,
				message: 'DOT 缺少显式 graph size。请独立核对成品尺寸，补充源图画布上限后重新渲染。'
			});
		} else if (!renderedSize) {
			const dpiMatch = /\bdpi\s*=\s*([0-9]+)/u.exec(text);
			const dpi = dpiMatch === null ? DEFAULT_GRAPHVIZ_DPI : Number(dpiMatch[1]);
			const width = Math.round(Number(sizeMatch[1]) * dpi);
			const height = Math.round(Number(sizeMatch[2]) * dpi);
			if (width > ERROR_IMAGE_WIDTH || height > ERROR_IMAGE_HEIGHT) {
				findings.push({
					rule: 'dot-canvas-too-large',
					severity: 'error',
					file: rel,
					line: 1,
					message: `DOT 画布约 ${width}×${height}px，超过 ${ERROR_IMAGE_WIDTH}×${ERROR_IMAGE_HEIGHT} 硬上限`
				});
			} else if (width > WARN_IMAGE_WIDTH || height > WARN_IMAGE_HEIGHT) {
				findings.push({
					rule: 'dot-canvas-too-large',
					severity: 'warning',
					file: rel,
					line: 1,
					message: `DOT 画布约 ${width}×${height}px，超过教材目标 ${WARN_IMAGE_WIDTH}×${WARN_IMAGE_HEIGHT}`
				});
			}
		}
		// Only rendered labels need a CJK font. Comments routinely contain
		// Chinese explanations and must not trigger the font rule.
		const rendered = text
			.replace(/\/\*[\s\S]*?\*\//gu, ' ')
			.replace(/\/\/[^\n]*/gu, ' ')
			.replace(/^\s*#[^\n]*/gmu, ' ');
		if (CJK.test(rendered) && !CJK_FONTS.test(text)) {
			findings.push({
				rule: 'dot-cjk-font',
				severity: 'warning',
				file: rel,
				line: 1,
				message: '含中文但没有指定中文字体（fontname）；渲染时中文可能变成方框'
			});
		}
		for (const match of text.matchAll(/label\s*=\s*"([^"]*)"/gu)) {
			const lines = match[1].split(/\\l|\\n|\n/u).map((line) => line.trim()).filter(Boolean);
			const longest = lines.reduce((max, line) => ([...line].length > [...max].length ? line : max), '');
			if ([...longest].length <= LONG_DOT_LABEL) continue;
			findings.push({
				rule: 'dot-label-too-long',
				severity: 'warning',
				file: rel,
				line: 1,
				message: `节点标签单行 ${[...longest].length} 字，超过 ${LONG_DOT_LABEL} 字；图里会挤成一团：${longest.slice(0, 30)}`
			});
		}
		if (!published && !retained.has(rel.replace(/\.dot$/iu, '.png'))) {
			findings.push({
				rule: 'dot-orphan',
				severity: 'info',
				file: rel,
				line: 1,
				message: '没有正文引用这张结构图对应的 PNG'
			});
		}
	}

	for (const finding of findings) {
		const key = `${finding.rule}\0${finding.file.replaceAll('\\', '/')}`;
		if (finding.severity !== 'error' || !baseline.has(key)) continue;
		baseline.set(key, true);
		finding.severity = 'warning';
		finding.message += `；已列入 ${IMAGE_BASELINE} 历史基线，修复前仍为 warning`;
	}
	for (const [key, matched] of baseline) {
		if (matched) continue;
		const [rule, file] = key.split('\0');
		findings.push({
			rule: 'image-baseline-stale',
			severity: 'info',
			file,
			line: 1,
			message: `${IMAGE_BASELINE} 中的 ${rule} 记录已不再命中；修复后请删除该基线项`
		});
	}
	findings.sort((left, right) => left.file.localeCompare(right.file) || left.rule.localeCompare(right.rule));
	// Inspectorial rules (orphans, oversized dimensions) can legitimately hit
	// dozens of files at once. Keep the first few as concrete examples and
	// collapse the rest into one line, so the audit stays readable.
	const INFO_CAP = 8;
	const shown = new Map();
	const capped = [];
	for (const finding of findings) {
		if (finding.severity !== 'info') {
			capped.push(finding);
			continue;
		}
		const count = (shown.get(finding.rule) ?? 0) + 1;
		shown.set(finding.rule, count);
		if (count <= INFO_CAP) capped.push(finding);
	}
	for (const [rule, count] of shown) {
		if (count <= INFO_CAP) continue;
		capped.push({
			rule: `${rule}-more`,
			severity: 'info',
			file: 'src',
			line: 1,
			message: `${rule} 另有 ${count - INFO_CAP} 条同类提示（共 ${count} 条）`
		});
	}
	return { findings: capped, images: imageFiles.length, dots: dotFiles.length, heavy };
}

/**
 * Summarise a figure audit in one line.
 *
 * @param {object} figures - the result of {@link collectFigureFindings}.
 * @returns {string} The summary.
 */
export function describeFigures(figures) {
	return `图表：${figures.images} 张图片、${figures.dots} 个 .dot 源（问题 ${figures.findings.length}）。`;
}
