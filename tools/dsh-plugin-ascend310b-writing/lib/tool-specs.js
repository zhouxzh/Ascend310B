/**
 * Tool contracts shared with the ChatGPT writing plugin.
 *
 * The descriptions and parameter shapes mirror mcp/server.js there. The DSH
 * Host entry registers these through defineTool; pure tests can inspect them
 * without the DSH runtime package.
 */

const root = {
	type: 'string',
	description: 'Ascend310 教材仓库的绝对路径。省略时使用 TUTORIAL_WRITING_ROOT。'
};
const scope = {
	type: 'string',
	enum: ['all', 'book', 'experiment', 'appendix', 'presentation', 'misc'],
	description: '只报告所选稿件；省略时为全仓库。'
};
const maxFindings = {
	type: 'integer',
	description: '排序后返回的最大问题数。'
};

export const WRITING_TOOL_SPECS = [
	{
		name: 'ascend310b_writing_audit',
		title: '审计教材',
		description:
			'指定 scope 时仅报告对应稿件的问题，省略时检查全仓库。检查 Markdown、冻结标题、锚点、链接、图片、站点配置、课件和交叉产物；rev 可额外检查提交树断链。',
		parameters: {
			root,
			scope,
			rev: { type: 'string', description: '可选提交范围，例如 HEAD。' },
			maxFindings
		}
	},
	{
		name: 'ascend310b_writing_record_audit',
		title: '审计学习记录',
		description: '检查仓库 tmp/ 下的一份 Markdown 学习实验记录，不套用教材冻结标题规则。',
		parameters: {
			root,
			file: { type: 'string', required: true, description: '仓库内 tmp/ 下的 Markdown 记录相对路径。' },
			maxFindings
		}
	},
	{
		name: 'ascend310b_writing_deck_render',
		title: '检查课件渲染',
		description: '用真实浏览器检查已生成 Marp 课件的裁切和图片加载情况。',
		parameters: {
			root,
			deck: { type: 'string', description: '可选课件名，例如 10-chapter1；省略时检查全部。' }
		}
	},
	{
		name: 'ascend310b_writing_page_layout',
		title: '检查网页排版',
		description: '检查本地 VuePress 页面在桌面、平板横屏和平板竖屏视口的溢出；人工视觉验收仍须完成。',
		parameters: {
			root,
			url: { type: 'string', required: true, description: '本地 VuePress 页面 URL。' },
			viewports: { type: 'string', description: '逗号分隔的 WIDTHxHEIGHT 视口列表。' }
		}
	},
	{
		name: 'ascend310b_writing_render',
		title: '检查 PDF 渲染',
		description: '读取 LaTeX 构建日志、缺字形、引用、页面溢出、产物新鲜度和源锚点映射。',
		parameters: {
			root,
			logPath: { type: 'string', description: '可选 LaTeX 构建日志路径。' }
		}
	},
	{
		name: 'ascend310b_writing_push_check',
		title: '检查推送门槛',
		description: '检查提交树断链、正文审计、产物状态，并明确提示仍需用户确认本地预览；不会执行 push。',
		parameters: {
			root,
			rev: { type: 'string', description: '要检查的提交，默认 HEAD。' }
		}
	},
	{
		name: 'ascend310b_writing_ci',
		title: '查看 Pages 构建',
		description: '通过已登录的 gh CLI 读取 GitHub Pages 工作流运行状态和失败步骤。',
		parameters: {
			root,
			runId: { type: 'string', description: '可选 GitHub Actions 运行编号。' }
		}
	},
	{
		name: 'ascend310b_writing_progress',
		title: '统计写作进度',
		description: '统计章节字数、标题、图片、代码块、阅读时间和 sidebar 覆盖。',
		parameters: { root, scope }
	},
	{
		name: 'ascend310b_writing_toolchain',
		title: '检查写作工具链',
		description: '检查本机 bash、pandoc、LaTeX、Python、pnpm 等构建依赖，不执行构建。',
		parameters: { root }
	},
	{
		name: 'ascend310b_writing_style',
		title: '检查文风',
		description: '诊断营销腔、空转套话、元话语和对话残留；命中项需要人工判断。',
		parameters: { root, scope }
	},
	{
		name: 'ascend310b_writing_build',
		title: '构建教材产物',
		description: '默认只预检；confirm: true 才启动后台构建，并在完成后检查产物。仅在用户要求生成产物时使用。',
		parameters: {
			root,
			target: { type: 'string', enum: ['latex', 'site', 'all'], description: '构建目标，默认 latex。' },
			confirm: { type: 'boolean', description: '只有明确要求生成产物时才传 true。' }
		}
	},
	{
		name: 'ascend310b_writing_build_status',
		title: '查看构建任务',
		description: '按 jobId 查看构建状态和最近日志；cancel: true 可停止正在运行的构建。',
		parameters: {
			jobId: { type: 'string', required: true, description: '构建任务编号。' },
			cancel: { type: 'boolean', description: '传 true 可停止正在运行的构建。' }
		}
	},
	{
		name: 'ascend310b_writing_neural_diagram_audit',
		title: '审计神经网络框图',
		description: '检查 TikZ 连线与模块/文字框冲突、路径交叉和 layout source hash 漂移。',
		parameters: {
			source: { type: 'string', required: true, description: 'TikZ 源文件路径。' },
			layout: { type: 'string', description: '可选 layout sidecar 路径。' },
			margin: { type: 'number', description: '可选安全边距数值。' },
			suggest: { type: 'boolean', description: '传 false 可关闭绕行建议。' },
			requireHash: { type: 'boolean', description: '传 true 时要求 layout 与源文件 hash 一致。' }
		}
	}
];

export const WRITING_TOOL_NAMES = Object.freeze(WRITING_TOOL_SPECS.map((spec) => spec.name));
