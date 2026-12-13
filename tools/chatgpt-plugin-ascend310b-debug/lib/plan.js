import { matchesAclImport } from './shared/acl-symptom.js';
import { ENTRIES } from './shared/knowledge.js';

const aclSymptoms = ENTRIES.find(entry => entry.id === 'acl-import-failed').symptoms;
const LAYERS = Object.freeze({
	device: ['运行 `npu-smi info`、检查 `/dev/davinci*` 和内核模块。', '设备节点或 npu-smi 缺失时停止，不进入模型、精度或性能层。'],
	cann: ['确认启动进程实际加载的 CANN、驱动、Python 与 `acl` 路径。', '缺少 acl 或环境未激活时记录 observed-fail，不添加 CPU 回退。'],
	conversion: ['保存 ATC 原始日志，并核对 ONNX 输入名、shape、dtype 与 ATC 参数。', 'ATC 非零退出时停止；不要伪造 OM 或换成别的模型。'],
	load: ['核对 OM/权重 SHA-256、加载器版本和输入输出契约。', '加载失败时先报告该版本组合，不泛化为硬件不支持。'],
	contract: ['以真实输入验证预处理、dtype、布局、输出解释和字节数。', '数值不一致时停止性能比较。'],
	service: ['检查 CANN 环境、监听进程、健康接口和一次真实 NPU 请求。', 'HTTP 健康不等于实际推理通过。'],
	performance: ['记录 warmup、loops、repeats、P50/P95 和闭环时延。', '只报告实际测得的档位，8T 与 20T 不合并。']
});

function classify(symptom) {
	const text = String(symptom ?? '').toLowerCase();
	if (aclSymptoms.some(pattern => matchesAclImport(text, pattern))) return 'cann';
	if (/(davinci|npu-smi|device|设备节点|err_ret)/u.test(text)) return 'device';
	if (/(cann|atc --version|undefined symbol)/u.test(text)) return 'cann';
	if (/(atc|ez\d+|onnx|转换)/u.test(text)) return 'conversion';
	if (/(\.om|load|加载|exit 139|segmentation)/u.test(text)) return 'load';
	if (/(shape|dtype|输入|输出|数值|结果全错)/u.test(text)) return 'contract';
	if (/(http|health|api|服务|推理失败)/u.test(text)) return 'service';
	if (/(p50|p95|latency|性能|慢|timeout)/u.test(text)) return 'performance';
	return 'device';
}

export function buildDebugPlan(symptom, area = undefined) {
	const first = area && LAYERS[area] ? area : classify(symptom);
	const order = Object.keys(LAYERS);
	const start = order.indexOf(first);
	const selected = order.slice(Math.max(0, start));
	return {
		area: first,
		evidence: 'inferred',
		steps: selected.map((layer, position) => ({ layer, order: position + 1, actions: LAYERS[layer] })),
		text: [
			'## 分层调试计划',
			`- 症状：${symptom || '未提供；从 device 层开始。'}`,
			`- 起始层：${first}`,
			...selected.flatMap((layer, position) => [`${position + 1}. ${layer}`, ...LAYERS[layer].map((item) => `   - ${item}`)]),
			'- 结论必须标记为 documented、inferred、observed-pass、observed-fail 或 untested。'
		].join('\n')
	};
}
