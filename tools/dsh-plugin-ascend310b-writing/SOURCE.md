# Sources and attribution

This plugin adapts the DSH writing suite for textbooks and technical documentation.

## Bundled modules

| Component | Origin | License | Relationship |
| --- | --- | --- | --- |
| `lib/book`, tutorial-writing tools and skills | `zhouxzh/Ascend310B`, `tools/dsh-plugin-ascend310b-writing` | MIT | Copied working-tree implementation into the unified suite |
| `lib/diagram`, TikZ path audit skill | local `dsh-writing-neural-diagram-audit` companion | MIT | Promoted from companion plugin into the suite |
| `skills/ascend310b-writing-network-diagrams` | `zhouxzh/Ascend310B` project skill | MIT | Generalized ONNX/network diagram workflow with case-specific adapters |
| `skills/ascend310b-patent-disclosure`, `skills/ascend310b-diagram-design` | `zhouxzh/dsh-patent-writing` | MIT | Copied from the clean patent-writing repository; third-party notices retained in `THIRD_PARTY_NOTICES.md` |

The skill subdirectories retain their original license and source documents. Do not remove those files when packaging.
