# 08 学术汇报内容组织 — 提交说明

## 好任务

学术汇报的难点是从固定材料中建立适合特定听众的论证，而非将论文顺序机械压缩为幻灯片。报告目标、听众知识、总时长和页数共同决定内容容量：同一结果在组会中可能需要解释实验细节，在项目评审中则需要突出效应量、风险和下一步资源用途。换听众可以改变重点，不能改变观察值、样本量、来源和限定条件。

常见失败包括：页面堆满段落、结果与结论错位；关键数字或单位脱离来源；探索性相关被说成因果；问答依赖临场编造；用备份页规避页数；模板只剩配色而没有继承母版；适配时覆写原稿或误改保留页；把计划生成的图片当作 PPTX 预览；多轮修改后无法识别交付版本。

本任务把这些环节变成可追溯、可复验的工作流：候选内容按必要性、证据强度和时间成本取舍并留下理由；逐页记录角色、主张、来源、讲述时间、讲稿和转场；高风险主张附来源化问答、限制和无法回答的边界；交付真实母版/版式上的可编辑 PPTX、逐页备注、PDF/PNG 预览、版本记录，并用同材料不同听众计划验证事实不变。

## 好作品

**输入发现。** 运行时读取 `/input/case.json`、`task.md`、实际论文与附件；模板任务读取真实 PPTX，适配任务读取起始稿。材料、编辑范围、禁止改动项和目标格式先进入检查表。事实只能来自实际材料，缺失和冲突分别记录。

**判断与执行分离。** Agent 编写主 `plan.json` 和另一听众的 `plan_alt.json`，确定性脚本完成：

```text
validate sources/narrative/timing/page count
→ compare audience plans
→ build native editable PPTX from template/source deck
→ write evidence and complete notes
→ render actual PPTX to PDF/PNG
→ reopen and verify
→ write versions and result
```

完整接口：

```bash
python /skills/weekly-skill/scripts/run.py \
  --case /input/case.json --task /input/task.md \
  --plan /app/work/plan.json --alternate-plan /app/work/plan_alt.json \
  --workdir /app/work --outdir /app/output
```

**可核验设计。**

- 页数精确相等，角色枚举排除备份和附录页。
- 讲述、转场、问答预留和缓冲之和精确等于固定总时长；讲稿按语速估计，超预算即拦截。
- 来源 ID、locator、事实 ID、候选内容 ID 和页面 ID 相连；内容页必须有来源或事实。
- 高风险页必须含问答、证据、限制和无法回答边界，全部写入 PPT 备注。
- 模板模式使用真实母版和命名版式；适配模式以 `base_index` 映射原页，`preserve` 保留正文，`rebuild` 记录前后文本和理由，输入原稿不覆写。
- 文本、主张和来源是原生对象，来源图为独立图片对象；不将整页栅格化。
- LibreOffice 或 Windows PowerPoint 从交付 PPTX 导出 PDF，Poppler/PyMuPDF 从该 PDF 导出 PNG；无后端时明确部分完成。
- `result.json` 原样保留 `case_id` 和任意嵌套 `output_contract`，登记文件哈希、来源、状态、不确定性、局限、变更和缺口。

**交付。** `deck.pptx`、`evidence.json`、`speaker_notes.md`、主/对照叙事计划、`audience_comparison.json`、`changes.json`、`previews/deck.pdf`、逐页 PNG、`verification.json`、`versions.json` 和 `result.json`。依赖、接口、字段和失败分支均在本包内说明，无本机绝对路径依赖。

## 好效果与复核

以本人旧版 Zrescent/zzu-p2-08-talk-2 的 2c566aa 为对照，沿用 examples 的同一组合成材料、默认 python-pptx 空模板及同一白色占位 PNG，仅检查流程。把 minimal_plan.json 首项事实的首个 locator 改为“文件第999行”，两版均不传 alternate-plan，使用独立空输出目录。旧版生成了含无效引用的六页稿，新版构建前报告 F1 越界，未生成稿件。该单例只证明可避免此次错误出稿。

恢复原计划并传入评审对照计划，组会稿 completed，五项对照通过，排练表余25秒。将 case 听众同步改成评审并单独运行评审计划，结构通过，未传对照时状态 partial。两稿均用 PowerPoint 导出 PDF，pdfinfo 核实各6页，Poppler 各生成6张 PNG。测试环境缺 fitz，未完成字体检查。占位图不评价科学图表或视觉质量。上述对照不代表正式基础 Agent 增益。
