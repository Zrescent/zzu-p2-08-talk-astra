# plan.json 契约

完整合成示例见 `../examples/minimal_plan.json`。以下是字段规范，不是可复制的正式案例答案。

## 顶层字段

| 字段 | 类型与要求 |
|---|---|
| `case_id` | 与 case.json 完全一致 |
| `title` | 演示标题 |
| `mode` | `template` 或 `adapt` |
| `template_path` | 模板模式的真实 PPTX；无模板时为 `null` |
| `source_deck_path` | 适配模式必填的实际起始稿 |
| `default_layout` | 文件中实际存在的版式名；页面可用 `layout` 覆盖 |
| `goal` | 报告目标与希望听众作出的判断 |
| `audience` | `id/name/knowledge/decision`；主版本与 case 的听众一致 |
| `constraints` | `duration_seconds`、`slide_count`、`language`；与 case 一致 |
| `timing` | 非负整数 `qa_reserve_seconds`、`buffer_seconds` |
| `sources` | 实际材料登记，至少一项 |
| `facts_ledger` | 事实、推断、假设和冲突台账，至少一项 |
| `selection` | 候选内容及三判据取舍，至少一项 |
| `slides` | 页级计划，数量精确等于 `slide_count` |
| `uncertainties` | 尚未确定或需人工确认的事项数组 |
| `limitations` | 方法、材料和交付的适用边界数组 |

相对路径按 case.json 所在目录、plan.json 所在目录、工作目录、`/input` 依次解析。优先使用 `/input` 中的真实路径。来源和图片必须实际存在。

## sources 与 source_refs

```json
{
  "id": "mat",
  "path": "paper.pdf",
  "kind": "pdf",
  "title": "实际材料标题"
}
```

每个引用至少包含：

```json
{"source_id": "mat", "locator": "p.6, Fig. 2B", "kind": "figure"}
```

可另加 `claim`、`status`、`table_row`、`object_id`。脚本强制检查 `source_id` 已登记且 locator 非空；Agent 必须保证定位确实支持主张。

## facts_ledger

```json
{
  "fact_id": "F2",
  "statement": "保留原始数值、单位、样本条件和限定词的陈述",
  "status": "reported",
  "source_refs": [{"source_id": "mat", "locator": "p.6, Fig. 2B"}]
}
```

`fact_id` 使用字母开头，仅含字母、数字、点、下划线或连字符，最长 64 字符。`status` 为 `reported/inferred/hypothesis/conflicted`。跨听众版本比较完整事实对象，包括 ID、陈述、状态和来源。

## selection

每项包含：

- `candidate_id`：稳定 ID。
- `title`：候选内容名称。
- `necessity`：`high/medium/low`。
- `evidence_strength`：`strong/moderate/weak/none`。
- `time_cost_seconds`：非负整数，表示解释成本。
- `decision`：`keep/merge/drop`。
- `reason`：具体取舍理由。

页面的 `candidate_ids` 必须指向已登记项。`drop` 项不应再出现在页面中；若需要提及舍弃理由，可在结论或备注中说明，不重新引入其未核实数值。

## slides

每页必填：

```json
{
  "slide_id": "S4",
  "role": "results",
  "title": "页面标题",
  "core_claim": "本页唯一核心主张",
  "key_points": ["至多五条"],
  "candidate_ids": ["C3"],
  "fact_ids": ["F2"],
  "source_refs": [{"source_id": "mat", "locator": "p.6, Fig. 2B"}],
  "layout": "Title and Content",
  "visual": {"kind": "source_figure", "path": "figure.png", "caption": "真实来源图说明"},
  "speaking_seconds": 55,
  "transition_seconds": 5,
  "script": "可直接上台的口述文本",
  "transition": "为什么进入下一页",
  "risk_level": "high",
  "qa": [],
  "base_index": 4,
  "edit_action": "rebuild",
  "edit_reason": "适配时记录修改理由"
}
```

规则：

- `role` 仅限 `title/hook/background/question/methods/results/discussion/limitations/conclusion/summary/acknowledgment`。
- `visual` 可省略；没有实际图片时不要提供假路径。图片只作为独立对象，不代替原生文本。
- `base_index` 仅适配模式使用，从 1 开始且不可重复；新增页省略或设为 `null`。
- `edit_action` 为 `create/rebuild/preserve`。适配默认 `rebuild`；`preserve` 保留正文，只更新备注。
- 标题和致谢页可无来源；其他页必须有 `source_refs` 或 `fact_ids`。
- 末页 `transition` 可为空字符串，但字段不能省略。

高风险页的 `qa` 至少包含：

```json
{
  "question": "具体质疑",
  "answer": "材料能够支持的回答",
  "source_refs": [{"source_id": "mat", "locator": "p.6, Fig. 2B; p.10, Limitations"}],
  "limitation": "具体证据限制",
  "unanswerable_boundary": "现有材料无法回答的具体问题"
}
```

## 时间恒等式

令第 $i$ 页讲述时间为 $s_i$，转场时间为 $t_i$，问答预留为 $q$，缓冲为 $b$，任务总时长为 $T$，页数为 $N$。校验要求：

$$
\sum_{i=1}^{N}s_i+\sum_{i=1}^{N}t_i+q+b=T
$$

讲稿估算使用时间只与 $s_i$ 比较；转场文本和停顿不能免费加入。中文默认 220 字/分钟，英文默认 150 词/分钟，另计句末标点停顿。估算是排练提示，不替代真人计时。
