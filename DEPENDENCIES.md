# 依赖、来源与适用条件

## 安装

运行时使用 Python 3.10+：

```bash
python -m pip install -r /skills/weekly-skill/requirements.txt
```

Python 包均为公开第三方依赖：`python-pptx>=1.0.2` 处理原生 PPTX、母版/版式和备注；`Pillow>=10.0` 读取来源图片尺寸；`PyMuPDF>=1.24` 重开 PDF、核对页数并在缺少 Poppler 时导出 PNG。本包不捆绑这些软件，也不包含二进制文件。发布前本机包元数据报告：python-pptx 1.0.2 为 MIT，Pillow 12.3.0 为 MIT-CMU，PyMuPDF 2.2 为 GNU AGPL-3.0 或 Artifex 商业双许可。使用者应遵守实际安装版本的许可证；这些外部依赖的许可证不被改写为本作品的许可证。

## 真实预览后端

至少需要一种实际 PPTX 渲染器：

- LibreOffice：命令 `soffice` 或 `libreoffice`，适用于 Linux、macOS、Windows。
- Windows Microsoft PowerPoint + PowerShell：通过 COM 打开实际交付 PPTX 并导出 PDF。

PNG 优先由 Poppler `pdftoppm` 从上述 PDF 生成；没有 Poppler 时使用 PyMuPDF。两种 PPTX 渲染器都不可用时不伪造预览：`result.json.status=partial`，并在 `previews/RENDER_UNAVAILABLE.txt` 与 `limitations/gaps` 中记录缺失条件。

## 文件来源与公开范围审查

- `SKILL.md`、`SUBMISSION.md`、`DEPENDENCIES.md`、`requirements.txt`、`references/*.md` 与 `scripts/**/*.py` 均为本版本为本题编写的说明或实现，未复制第三方代码、论文正文、模板或正式测试材料。
- `examples/*` 为本版本编写的明确标注合成接口示例，不包含正式案例、白板、测评结果或未经授权的研究资料。
- `GITHUB_URL.txt` 仅含用户指定的公开仓库 URL 和根文件 `SKILL.md`。
- 公开内容不包含本机模板、原始论文、运行时生成的 PPTX/PDF/PNG、`checks/`、日志、会话轨迹、账号信息或凭证。
- LibreOffice、PowerPoint、PowerShell 与 Poppler 仅作为使用者环境中的外部工具调用，不随本包分发；其软件许可由各自发行方规定。

## 适用条件与局限

- 事实、数字、样本量、图表和结论只能来自实际输入；Agent 负责阅读全文并编写计划，脚本负责确定性验证和生成。
- 模板模式保留输入模板的母版和版式；适配模式从原稿读取，`preserve` 可保留正文，输入文件从不覆写。
- 原始图以图片对象嵌入，原生文本和版式对象可编辑；位图内部曲线不会自动变成可编辑图表。
- 文本溢出检查是启发式提示，最终视觉效果必须查看真实 PDF/PNG；科学正确性不能由结构检查代替。
- 跨听众检查证明事实台账和来源登记未变、页面重点有变化，不替代人工核对每个讲稿措辞。
