---
name: academic-talk-content-director
description: 面向组会、开题、中期、答辩、项目或基金评审和同行会议，依据报告目标、听众知识、固定时长与页数组织科研汇报；从真实论文、附件、模板或起始稿形成有取舍理由、逐页证据、讲稿、转场与高风险问答的原生可编辑 PPTX，并生成真实 PDF/PNG 预览、跨听众事实一致性检查和版本记录。适用于“把论文做成学术汇报”“按指定听众/时长/页数重排或适配 PPT”“校验逐页证据与讲述预算”；不适用于单纯绘图、论文润色或海报设计。
---

# 学术汇报内容组织

把固定材料组织成可直接上台的学术演示，而不是把论文段落压缩到文本框。先从报告目标、听众知识、固定总时长和固定页数反推叙事，再按必要性、证据强度和时间成本保留、合并或舍弃内容。最终每页都有叙事角色、核心主张、来源定位、讲述秒数、讲稿和转场；高风险主张有可定位问答、限制和无法回答的边界。问答进入备注，不用备份页突破页数。

## 触发与边界

触发：从论文、实验记录、图表或已有 PPT 组织组会、开题、中期、答辩、项目/基金评审和同行会议汇报；改变听众、时长或页数并重排内容；适配原稿且要求证据、备注、版本和真实预览。

不触发：只做统计计算、单张图绘制、论文语言润色或海报设计。材料不足时如实报告，不根据题名、领域标签或常见研究套路补造内容。

## 运行约定与输入发现

评测器将本包安装到 `/skills/weekly-skill`。输入位于 `/input`，临时工作只能在 `/app/work`，成品写入 `/app/output`。所有包内资源由脚本以 `__file__` 定位，不依赖开发机路径。

1. 读取 `/input/case.json`、`/input/task.md`；若有 `/input/environment/resources.yaml`，据此选择实际可用工具。逐项解析 `output_contract` 和任务约束，最终 `result.json` 必须原样保留 `case_id` 与 `output_contract` 全字段。
2. 递归发现实际论文、正文提取、数据表、图件、模板 `.pptx` 和起始原稿 `.pptx`。不得凭预设文件名认定材料内容。PDF 按页提取并保留页码；图像、表格和补充材料记录真实路径。编辑/适配任务必须读取原稿正文、备注、母版和版式，后续从原稿对象开始，不重建一个冒名替代的新稿。
3. 在 `/app/work/input_checklist.json` 先列原始材料、来源 ID、编辑范围、禁止改动项、目标格式、听众、总时长和页数。输入文件不覆写；未标记修改的原稿正文不改。
4. Agent 负责阅读、科学判断和叙事计划；脚本负责确定性校验、PPTX 构建、渲染、重开检查和结果登记。单次预算 64 次模型请求、900 秒、每次含推理最多 16384 tokens；尽早保存首版与 `result.json`，预留渲染和修复时间。

## 执行顺序

### 1. 反推叙事并登记证据

按 `references/narrative_rules.md` 执行：

- 写出一句话报告目标，明确听众已有知识、需要作出的判断以及不熟悉的术语。
- 用页面角色搭建论证顺序，不默认沿用论文 IMRaD 顺序。结果、方法、背景和局限的占比服务于报告目标。
- 对每项候选内容记录 `necessity`、`evidence_strength`、`time_cost_seconds`、`decision` 和 `reason`。舍弃项也留理由；合并项说明并入何处。
- 建立 `facts_ledger`，逐字核对数字、单位、样本量、不确定度和限定词。区分 `reported`、`inferred`、`hypothesis`、`conflicted`；冲突保留双方来源，不擅自抹平。
- 用稳定 ID 连接来源定位、事实、候选内容、页面、备注和问答。 locator 必须能回到 PDF 页/图表/表行列或文本行段，而不是只写“论文中”。

### 2. 编写主计划与跨听众对照计划

按 `references/plan_schema.md` 写 `/app/work/plan.json`。另写 `/app/work/plan_alt.json`：同一材料、同一事实台账和来源登记、同一时长与页数，但使用有实际意义的另一听众，改变页面重点或时间配置。事实台账可包含两个版本共同使用的超集；通过页面 `fact_ids` 和候选内容分配改变重点，不得为了对照改动事实陈述或 locator。

硬约束：

- `slides` 数量精确等于固定页数，禁止 `backup`、`appendix`、`extra`、`hidden` 页面。
- 每页填写 `slide_id/role/title/core_claim/key_points/source_refs/fact_ids/speaking_seconds/transition_seconds/script/transition/risk_level/qa`。
- 总时长满足：所有讲述秒数 + 所有转场秒数 + 问答预留 + 缓冲 = 固定总时长。若问答不计入任务时长，将问答预留设为 0，不自行扩大预算。
- 中文讲稿按约 220 字/分钟、英文约 150 词/分钟估算；脚本会拦截超出讲述预算的讲稿。图示讲解和停顿计入讲述预算。
- 内容页必须有来源或事实 ID。标题、致谢等仪式页可无来源，但不得因此加入新事实。
- 高风险页至少一条问答，含 `question/answer/source_refs/limitation/unanswerable_boundary`。无法由材料回答的问题直接写边界，不编解释。

### 3. 调用确定性链路

```bash
python /skills/weekly-skill/scripts/run.py \
  --case /input/case.json --task /input/task.md \
  --plan /app/work/plan.json --alternate-plan /app/work/plan_alt.json \
  --workdir /app/work --outdir /app/output
```

退出码：0 表示已生成可交付成品（状态可为 `completed` 或带明确缺口的 `partial`）；2 表示输入、来源、时长、页数或跨听众契约无效；1 表示未预期执行错误；3 表示成品校验失败。任何情况下都读取 `/app/output/result.json` 判断真实状态，不能只看退出码或文件是否存在。

脚本顺序：校验主/对照计划与材料 → 写输入检查表 → 从真实模板或原稿构建 PPTX → 写逐页证据和备注 → 保存可编辑首版 → 从实际 PPTX 渲染 PDF/PNG → 重开 PPTX/PDF 检查 → 写版本与结果。运行日志为 `/app/work/run.log`。

### 4. 查看预览并修复

读取 `/app/output/verification.json`、`changes.json` 和 `previews/`。逐页观察真实 PNG，核对字体替换、文本溢出、图像裁切、来源可读性、页数、母版/版式和备注。结构报告的溢出项是启发式提示，必须用真实预览确认；结构检查不能证明科学正确性。

修复时优先调整 `plan.json` 并重跑。适配模式使用 `base_index` 指向原稿页，`edit_action=rebuild` 才改正文，`preserve` 保留正文并更新备注。新增页从原稿真实版式创建。不得覆写输入原稿；`changes.json` 记录 before/after、未改内容与回退方法。同一策略两次失败后换方法或报告阻塞。

## 模板、图像与渲染规则

- 模板模式打开实际 `.pptx`，使用其中命名母版/版式和占位符；模板原有页面只作为起始对象，最终删除未使用页。未提供模板时才使用 python-pptx 默认母版并设为 16:9，同时在局限中说明。
- 适配模式必须提供实际 `source_deck_path`。保留页正文不变；重建页和新增页仍继承原稿母版/版式。输入原稿哈希写入版本记录。
- 标题、核心主张、要点、来源和标记是原生可编辑文本；原始科研图以独立图片对象等比嵌入，不把整页压成图片。没有实际图件时不放假图或数据占位图。
- 真实 PDF 必须由 LibreOffice 或 Windows PowerPoint 从交付 PPTX 导出；PNG 再由该 PDF 生成。禁止用计划另行绘制的“预览”冒充 PPTX 渲染。
- 缺渲染器时保留 PPTX、证据和结构检查，写 `previews/RENDER_UNAVAILABLE.txt`，`status=partial`，明确人工渲染复核事项。

## 输出与复核

`/app/output` 标准交付：

| 文件 | 内容 |
|---|---|
| `deck.pptx` | 固定页数的原生可编辑演示，真实母版/版式，逐页完整备注 |
| `evidence.json` | 目标、听众、取舍、事实台账、逐页来源/讲稿/转场/问答 |
| `speaker_notes.md` | 便于排练和打印的逐页备注 |
| `narrative_plan.json` | 主叙事计划；有对照时另有 `alternate_narrative.json` |
| `audience_comparison.json` | 不同听众、同约束、事实与来源不变、重点实际变化的检查 |
| `changes.json` | 取舍、逐页 before/after、保留项、原稿哈希和回退方法 |
| `previews/deck.pdf`、`slide-*.png` | 从实际 PPTX 导出的真实预览 |
| `verification.json` | 页数、时长、备注、母版、可编辑文本、越界和渲染页数检查 |
| `versions.json` | 可编辑首版与验证版的哈希、状态和时间 |
| `result.json` | 原始 `case_id`、完整 `output_contract`、文件、来源、状态、局限、不确定性和变更 |

最终按 `references/result_schema.md` 检查：所有声明文件实际可打开；来源路径与哈希有效；页数和总时长相等；问答不占额外页；`completed` 仅用于真实 PDF/PNG、结构检查和跨听众对照均通过的情况。缺材料、无法判定、执行失败和部分完成必须区分，不写成成功。

## 失败分支

| 情形 | 处置 |
|---|---|
| 材料缺失或无法解析 | 退出 2；`status=failed` 或已有首版时 `partial`；在 `gaps/errors` 写明，不补造内容 |
| 页数、总时长、讲稿预算不符 | 退出 2；修改计划后重跑，不增加备份页或静默缩字 |
| 模板已声明但缺失、版式名不存在 | 退出 2；列出真实可用版式，不擅自替换模板 |
| 原稿缺失或 `base_index` 越界 | 停止适配，保留原文件并报告 |
| 跨听众事实或来源被改动 | 退出 2；恢复事实台账后重跑，只改变重点和取舍 |
| 渲染后端不可用 | 交付可编辑首版，`status=partial`，记录预览缺口 |
| PDF/PNG 页数不符、对象越界、无原生文本 | `verification.status=failed`，结果不标 `completed` |

最小可运行示例见 `examples/minimal_example.md`，依赖和适用条件见 `DEPENDENCIES.md`。
## 排练与原文复核

在 facts_ledger 的 locator 中按实际文件物理行号写“文件第5行”或“文件第6–7行”（含空行，从1开始）。UTF-8 Markdown 和 TXT 会核查范围和空引文，越界时按事实 ID 修正再运行。打开 rehearsal.json，把 evidence 中最多600字符的原文与对应页面的数值、分母、方向及不确定度逐项比对。manual 条目回到 PDF、图表或其他原件检查。定位成功不能证明语义一致。

按 cues 的 start、transition_at 和 next_at 秒数试讲。review_pace 表示每秒超过4个汉字或英文数字词的粗略提示。优先将次要方法移入问答，保留主结果的效应量和限制，重跑并实测。remaining 应覆盖答疑与缓冲。
