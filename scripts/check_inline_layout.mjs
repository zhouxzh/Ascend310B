// Runs inside the page. Use the rendered line boxes, not Markdown line lengths.
export function inspectInlineLayout() {
	const root = document.querySelector('#markdown-content');
	const hard = [];
	const checked = new Set();
	for (const code of root?.querySelectorAll('code') ?? []) {
		if (code.closest('pre, figure, th, [hidden]') || !code.getClientRects().length) continue;
		const block = code.closest('p, li, td');
		if (!block) continue;
		const box = block.getBoundingClientRect();
		const sample = code.textContent.trim().slice(0, 80);
		if ([...code.getClientRects()].some(r => r.left < box.left - 2 || r.right > box.right + 2)) {
			hard.push({ type: 'inline-code-overflow', element: block.tagName, sample });
		}
		if (checked.has(block)) continue;
		checked.add(block);
		const style = getComputedStyle(block);
		if (style.textAlign !== 'justify' || !/\p{Script=Han}/u.test(block.textContent)) continue;
		const range = document.createRange();
		range.selectNodeContents(block);
		const rects = [...range.getClientRects()].filter(r => r.width > 0);
		if (rects.some(r => r.top - rects[0].top > parseFloat(style.lineHeight) * 0.75)) {
			hard.push({ type: 'inline-code-justify', element: block.tagName, sample });
		}
	}
	return { blocks: checked.size, hard };
}
