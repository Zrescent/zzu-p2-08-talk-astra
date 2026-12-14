# 最小调用示例

本目录全部内容是明确标注的合成输入，用于验证接口，不包含正式赛题答案。`minimal_plan.json` 面向研究组会，`minimal_plan_alt.json` 面向项目评审；二者共享完全相同的事实台账和来源登记，但改变核心表达和讲述时间。

## 输入

- `minimal_case.json`：6 页、300 秒，含任意嵌套 `output_contract` 字段以测试完整保留。
- `minimal_task.md`：任务说明。
- `material.md`：合成研究材料。
- `minimal_plan.json`、`minimal_plan_alt.json`：主计划与跨听众对照计划。
- 另需真实 `template.pptx` 和 `figure.png`。自测脚本现场生成这两个合成二进制输入；提交包不捆绑二进制。

## 完整调用

将上述文本放入评测输入目录，并提供模板与图片后：

```bash
python /skills/weekly-skill/scripts/run.py \
  --case /input/case.json --task /input/task.md \
  --plan /app/work/plan.json --alternate-plan /app/work/plan_alt.json \
  --workdir /app/work --outdir /app/output
```

## 预期输出

有 LibreOffice 或 Windows PowerPoint 时，正常路径 `result.json.status=completed`：`deck.pptx` 为 6 页，讲述 250 秒、转场 25 秒、问答 15 秒、缓冲 10 秒；PDF 和 PNG 都是 6 页。`audience_comparison.json` 的五项检查全部为真。

没有 PPTX 渲染器时，预期 `status=partial`，仍有 PPTX、证据、备注和结构检查，但不会生成虚假的 PDF/PNG。超页、缺材料或对照版本改动事实时，预期退出码 2、`status=failed`，且不生成 `deck.pptx`。

本地结果见 SUBMISSION.md。

