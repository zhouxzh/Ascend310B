// Python quotes the missing module in tracebacks. Keep sibling packages distinct.
export function matchesAclImport(text, pattern) {
	if (pattern === 'no module named acl') return /\bno\s+module\s+named\s+(['"]?)acl\1(?![\w.])/iu.test(text);
	if (pattern === 'import acl') return /\bimport\s+acl(?![\w.])/iu.test(text);
	if (pattern === 'pyacl') return /\bpyacl\b/iu.test(text);
	return text.toLowerCase().includes(pattern.toLowerCase());
}
