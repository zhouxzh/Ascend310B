// Verify selected facts in Graphviz's rendered nodes, not comments or hidden layout edges.
const decode = s => s.replace(/&#(x[\da-f]+|\d+);/gi, (_, n) =>
  String.fromCodePoint(n.startsWith('x') ? parseInt(n.slice(1), 16) : Number(n)))
  .replaceAll('&gt;', '>').replaceAll('&lt;', '<').replaceAll('&amp;', '&')
const compact = s => s.replace(/\s+/gu, '')

export function checkContent(svg, spec) {
  if (!spec || !Array.isArray(spec.sources) || !spec.sources.length ||
      spec.sources.some(s => typeof s !== 'string' || !s.trim()) ||
      !spec.nodes || Array.isArray(spec.nodes) || typeof spec.nodes !== 'object' ||
      !Object.keys(spec.nodes).length || !Array.isArray(spec.paths))
    throw Error('请列出依据、节点信息和需要保留的路径')
  const nodes = new Map(), edges = new Set(), issues = []
  for (const [, kind, body] of svg.matchAll(/<g\b[^>]*class="(node|edge)(?:\s[^"]*)?"[^>]*>([\s\S]*?)<\/g>/g)) {
    const name = decode(/<title>(.*?)<\/title>/.exec(body)?.[1] || '')
    if (kind === 'edge') {
      if (/<path\b/.test(body)) edges.add(name)
    } else {
      const lines = [...body.matchAll(/<text\b[^>]*>([^<]*)<\/text>/g)]
      nodes.set(name, compact(lines.map(m => decode(m[1])).join('')))
    }
  }
  for (const [name, expected] of Object.entries(spec.nodes)) {
    if (typeof expected !== 'string' || !compact(expected)) throw Error('缺少节点文字 ' + name)
    if (nodes.get(name) !== compact(expected)) issues.push('节点缺失或标注变化 ' + name)
  }
  for (const path of spec.paths) {
    if (!Array.isArray(path) || path.length < 2 || path.some(id => typeof id !== 'string' || !id.trim()))
      throw Error('每条路径至少包含两个节点名')
    for (let i = 1; i < path.length; i++) {
      const link = path[i-1] + '->' + path[i]
      if (!edges.has(link)) issues.push('未找到原连线 ' + link)
    }
  }
  return issues
}

// Inline font runs on the same baseline are a single line.
export function countRows(ys) {
  let count = 0, last = -Infinity
  for (const y of [...ys].sort((a,b) => a-b)) {
    if (y - last > 0.5) { last = y; count++ }
  }
  return count
}
