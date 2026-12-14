# result.json 与验收记录

`result.json` 是状态事实源，不能由文件名或退出码代替。顶层至少包含：

- `case_id`：与输入完全相同。
- `output_contract`：输入对象的深拷贝，所有已知和未知字段原样保留。
- `skill`：名称和版本。
- `status`：`running/deck_built/completed/partial/failed`。
- `artifacts`：实际存在文件的相对路径、字节数和 SHA-256。
- `sources`：实际来源 ID、路径和 SHA-256；未通过验证的来源明确标记。
- `uncertainties`：无法由材料或当前工具确定的事项。
- `limitations`：方法和成品适用边界。
- `changes`：逐页动作、原页索引和理由。
- `gaps`：未完成交付或验证缺口。
- `errors`：结构化的 `category/message`。
- `timing`：讲述、转场、问答、缓冲和固定总时长。
- `render`：后端、状态、PDF/PNG 数量和限制。
- `verification`：结构检查状态、错误和警告。
- `audience_comparison`：跨听众五项检查及解释。
- `versions`：首版与验证版的哈希和状态。

## 状态判定

- `completed`：PPTX、真实 PDF/PNG、结构验证和跨听众对照均通过，无交付缺口。
- `partial`：已有可编辑 PPTX 等可用成果，但渲染、跨听众对照或其他必要验证未完成；必须写明缺口。
- `failed`：输入或执行失败，未形成可交付 PPTX。异常计划不得留下伪造的 deck。

`running` 和 `deck_built` 是中间状态，脚本尽早已写入磁盘；异常中断时调用方应读取并补充最终状态。

## verification.json

重开实际 PPTX 检查：固定页数、母版存在、每页布局名、原生文本、完整备注标记、对象边界、疑似整页图片、文本框溢出启发式。重开实际 PDF 检查页数并记录全稿字体；若 PPTX 显式字体未在 PDF 字体名中出现，给出可能替换的警告并要求查看真实预览；PNG 检查数量和非空文件。

`verification.status=passed` 不表示科学内容正确，也不保证所有文本框在任何字体环境下都不溢出。科学正确性由逐条来源复核保证，视觉质量由真实 PDF/PNG 观察保证。

## versions.json 与 changes.json

`v1-editable` 记录计划、可编辑首版哈希；`v2-verified` 记录最终 deck/PDF 哈希、渲染与验证状态。`changes.json` 另保存模板/原稿路径、原稿哈希、每页 before/after 文本、正文是否变化、取舍决定、未改内容和回退说明。

版本哈希用于识别交付文件，不是可复现性得分的替代。时间戳为实际 UTC 执行时间，不能预填。

## 跨听众检查

五项均为真才通过：`different_audience`、`same_constraints`、`facts_unchanged`、`source_registry_unchanged`、`emphasis_changed`。输出 `changed_slide_ids` 和事实台账哈希。它验证的是叙事一致性，不是对正式对照案例的评分。
