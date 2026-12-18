/**
 * DSH Host entry for the Ascend 310B writing plugin.
 *
 * This is a thin DSH registration layer around the same operations used by
 * tools/chatgpt-plugin-ascend310b-writing. Tool behavior stays in the shared
 * operations module and its lib/book, lib/diagram and lib/drivers code.
 */

import { defineTool } from '@deepseek-ai/dsh-tools';
import { invoke } from '../mcp/operations.js';
import { WRITING_TOOL_SPECS } from './tool-specs.js';

export const name = 'dsh-plugin-ascend310b-writing';
export const inject = ['tools'];

function withConfiguredRoot(args, config) {
	if (args.root !== undefined && args.root !== null && args.root !== '') return args;
	const root = config?.tutorialRoot ?? config?.repoRoot;
	return typeof root === 'string' && root.trim() !== '' ? { ...args, root } : args;
}

export function apply(ctx, config = {}) {
	for (const spec of WRITING_TOOL_SPECS) {
		ctx.tools.register(
			defineTool({
				name: spec.name,
				description: spec.description,
				parameters: spec.parameters,
				output: {
					schema: {
						type: 'object',
						additionalProperties: true,
						properties: {
							text: { type: 'string', required: true }
						}
					},
					render: (_args, value) => [
						{
							type: 'text',
							text: typeof value?.text === 'string' ? value.text : JSON.stringify(value)
						}
					]
				},
				async execute(args) {
					return invoke(spec.name, withConfiguredRoot(args ?? {}, config));
				},
				presentCall: (args) => ({
					card: 'generic',
					title: spec.title,
					kind: 'other',
					rawInput: args
				})
			})
		);
	}
}
