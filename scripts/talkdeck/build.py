"""Build editable slides on real PowerPoint masters/layouts."""
from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt
from PIL import Image

from .common import TalkError, resolve_path, sha256

DARK = RGBColor(31, 45, 61)
MUTED = RGBColor(82, 96, 109)
ACCENT = RGBColor(30, 98, 150)
WHITE = RGBColor(255, 255, 255)
PALE = RGBColor(235, 242, 247)


def _slide_text(slide: Any) -> str:
    chunks = []
    for shape in slide.shapes:
        if getattr(shape, "has_text_frame", False):
            chunks.append(shape.text)
    return "\n".join(chunks)


def _remove_slide(prs: Presentation, slide: Any) -> None:
    slide_id = slide.slide_id
    for slide_id_element in list(prs.slides._sldIdLst):
        if int(slide_id_element.id) == slide_id:
            rel_id = slide_id_element.rId
            prs.part.drop_rel(rel_id)
            prs.slides._sldIdLst.remove(slide_id_element)
            return


def _clear_shapes(slide: Any) -> None:
    for shape in list(slide.shapes):
        element = shape._element
        element.getparent().remove(element)


def _layout(prs: Presentation, name: str | None) -> Any:
    if name:
        for layout in prs.slide_layouts:
            if layout.name == name:
                return layout
        available = [layout.name for layout in prs.slide_layouts]
        raise TalkError(f"模板中不存在版式 {name!r}；可用版式：{available}", code=2)
    if not prs.slide_layouts:
        raise TalkError("模板没有可用版式", code=2)
    return prs.slide_layouts[min(1, len(prs.slide_layouts) - 1)]


def _set_textbox_text(shape: Any, text: str, size: float, *, bold: bool = False,
                      color: RGBColor = DARK, align: PP_ALIGN = PP_ALIGN.LEFT) -> None:
    frame = shape.text_frame
    frame.clear()
    frame.word_wrap = True
    frame.margin_left = Inches(0.05)
    frame.margin_right = Inches(0.05)
    frame.margin_top = Inches(0.03)
    frame.margin_bottom = Inches(0.03)
    paragraph = frame.paragraphs[0]
    paragraph.alignment = align
    run = paragraph.add_run()
    run.text = text
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color


def _add_text(slide: Any, left: float, top: float, width: float, height: float,
              text: str, size: float, **kwargs: Any) -> Any:
    shape = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    _set_textbox_text(shape, text, size, **kwargs)
    return shape


def _add_picture_contain(slide: Any, path: Path, left: float, top: float,
                         width: float, height: float) -> Any:
    with Image.open(path) as image:
        pixel_width, pixel_height = image.size
    if pixel_width <= 0 or pixel_height <= 0:
        raise TalkError(f"图片尺寸无效：{path}")
    scale = min(width / pixel_width, height / pixel_height)
    actual_width = pixel_width * scale
    actual_height = pixel_height * scale
    return slide.shapes.add_picture(
        str(path), Inches(left + (width - actual_width) / 2),
        Inches(top + (height - actual_height) / 2),
        width=Inches(actual_width), height=Inches(actual_height),
    )


def _format_refs(refs: list[dict[str, Any]]) -> str:
    return "；".join(f"{ref.get('source_id')}:{ref.get('locator')}" for ref in refs) or "无（仪式页）"


def slide_notes(slide: dict[str, Any], index: int, facts: dict[str, dict[str, Any]]) -> str:
    refs = slide.get("source_refs", [])
    if not refs:
        refs = [ref for fact_id in slide.get("fact_ids", []) for ref in facts[fact_id].get("source_refs", [])]
    lines = [
        f"SLIDE_ID: {slide['slide_id']}",
        f"PAGE: {index}",
        f"ROLE: {slide['role']}",
        f"CORE_CLAIM: {slide['core_claim']}",
        f"TIMING: speaking={slide['speaking_seconds']}s; transition={slide.get('transition_seconds', 0)}s",
        f"SOURCES: {_format_refs(refs)}",
    ]
    fact_lines = [f"- {fact_id}: {facts[fact_id]['statement']}" for fact_id in slide.get("fact_ids", [])]
    if fact_lines:
        lines.extend(["FACTS:", *fact_lines])
    lines.extend(["SCRIPT:", slide["script"], "TRANSITION:", slide.get("transition", "")])
    qa = slide.get("qa", [])
    lines.append("QA_AND_BOUNDARIES:")
    if not qa:
        lines.append("无专项高风险问答；仍不得超出上述来源与事实台账作答。")
    for item in qa:
        lines.extend([
            f"Q: {item['question']}", f"A: {item['answer']}",
            f"EVIDENCE: {_format_refs(item.get('source_refs', []))}",
            f"LIMITATION: {item['limitation']}",
            f"UNANSWERABLE_BOUNDARY: {item['unanswerable_boundary']}",
        ])
    return "\n".join(lines)


def _build_body(slide: Any, spec: dict[str, Any], prs: Presentation, bases: list[Path],
                facts: dict[str, dict[str, Any]]) -> None:
    width = prs.slide_width / Inches(1)
    height = prs.slide_height / Inches(1)
    margin = max(0.48, width * 0.045)
    title = slide.shapes.title
    if title is not None:
        title.left, title.top = Inches(margin), Inches(0.38)
        title.width, title.height = Inches(width - 2 * margin), Inches(0.72)
        _set_textbox_text(title, spec["title"], 28 if len(spec["title"]) < 34 else 24, bold=True)
    else:
        _add_text(slide, margin, 0.38, width - 2 * margin, 0.72,
                  spec["title"], 28 if len(spec["title"]) < 34 else 24, bold=True)
    # Role marker and claim are native text; the master/layout remains inherited.
    _add_text(slide, margin, 0.10, 2.6, 0.22, f"{spec['role'].upper()}  ·  {spec['slide_id']}",
              9, bold=True, color=ACCENT)
    _add_text(slide, margin, 1.18, width - 2 * margin, 0.66,
              spec["core_claim"], 19 if len(spec["core_claim"]) < 60 else 17,
              bold=True, color=ACCENT)

    visual = spec.get("visual") or {}
    visual_path = resolve_path(visual.get("path"), bases) if visual.get("path") else None
    has_visual = visual_path is not None and visual_path.is_file()
    body_top = 2.05
    body_height = height - body_top - 0.67
    body_width = width * 0.49 if has_visual else width - 2 * margin
    body = slide.shapes.add_textbox(Inches(margin), Inches(body_top),
                                    Inches(body_width - (0.22 if has_visual else 0)), Inches(body_height))
    frame = body.text_frame
    frame.clear()
    frame.word_wrap = True
    frame.margin_left = Inches(0.04)
    frame.margin_right = Inches(0.04)
    points = spec.get("key_points") or ["（本页以口述与来源图表为主）"]
    for point_index, point in enumerate(points):
        paragraph = frame.paragraphs[0] if point_index == 0 else frame.add_paragraph()
        paragraph.space_after = Pt(11)
        paragraph.line_spacing = 1.12
        run = paragraph.add_run()
        run.text = f"• {point}"
        run.font.size = Pt(18 if len(points) <= 4 else 16)
        run.font.color.rgb = DARK
    if has_visual:
        figure_left = margin + body_width + 0.18
        figure_width = width - margin - figure_left
        caption_height = 0.45
        _add_picture_contain(slide, visual_path, figure_left, body_top,
                             figure_width, body_height - caption_height)
        _add_text(slide, figure_left, height - 1.02, figure_width, 0.35,
                  visual.get("caption", "来源图；原始图不改数据"), 10, color=MUTED,
                  align=PP_ALIGN.CENTER)
    refs = spec.get("source_refs", [])
    if not refs:
        refs = [ref for fact_id in spec.get("fact_ids", []) for ref in facts[fact_id].get("source_refs", [])]
    _add_text(slide, margin, height - 0.43, width - 2 * margin, 0.24,
              "来源｜" + _format_refs(refs), 8.5, color=MUTED)


def build_deck(plan: dict[str, Any], validation: dict[str, Any], bases: list[Path],
               output_path: Path) -> dict[str, Any]:
    mode = plan.get("mode", "template")
    template = validation.get("template_path")
    source_deck = validation.get("source_deck_path")
    if mode == "adapt":
        prs = Presentation(str(source_deck))
    elif template:
        prs = Presentation(str(template))
    else:
        prs = Presentation()
        prs.slide_width = Inches(13.333333)
        prs.slide_height = Inches(7.5)
    original_slides = list(prs.slides)
    original_text = {slide.slide_id: _slide_text(slide) for slide in original_slides}
    original_by_index = {index + 1: slide for index, slide in enumerate(original_slides)}
    facts = {fact["fact_id"]: fact for fact in plan.get("facts_ledger", [])}
    used_slide_ids: list[int] = []
    ordered_slides: list[Any] = []
    actions: list[dict[str, Any]] = []

    for index, spec in enumerate(plan["slides"], start=1):
        base_index = spec.get("base_index") if mode == "adapt" else None
        if base_index:
            if base_index > len(original_slides):
                raise TalkError(f"base_index={base_index} 超出原稿页数 {len(original_slides)}")
            slide = original_by_index[base_index]
            action = spec.get("edit_action", "rebuild")
        else:
            layout_name = spec.get("layout") or plan.get("default_layout")
            slide = prs.slides.add_slide(_layout(prs, layout_name))
            action = "create"
        if action not in {"create", "rebuild", "preserve"}:
            raise TalkError(f"未知 edit_action：{action}")
        before = original_text.get(slide.slide_id, "")
        if action in {"create", "rebuild"}:
            if action == "rebuild":
                _clear_shapes(slide)
            _build_body(slide, spec, prs, bases, facts)
        # Even preserved pages receive complete notes; their body and layout are untouched.
        slide.notes_slide.notes_text_frame.text = slide_notes(spec, index, facts)
        used_slide_ids.append(slide.slide_id)
        ordered_slides.append(slide)
        actions.append({
            "slide_id": spec["slide_id"], "base_index": base_index,
            "action": action, "before_text": before,
            "after_text": _slide_text(slide),
            "body_changed": action in {"create", "rebuild"},
            "reason": spec.get("edit_reason", "按听众与叙事约束组织；保留事实与来源"),
        })

    # Remove unused template/original pages only after base_index resolution.
    for slide in list(prs.slides):
        if slide.slide_id not in used_slide_ids:
            _remove_slide(prs, slide)
    # Reorder XML slide IDs to match the narrative plan without rasterizing any page.
    id_elements = {int(element.id): element for element in list(prs.slides._sldIdLst)}
    for element in list(prs.slides._sldIdLst):
        prs.slides._sldIdLst.remove(element)
    for slide_id in used_slide_ids:
        prs.slides._sldIdLst.append(id_elements[slide_id])

    prs.core_properties.title = plan.get("title") or plan.get("goal", "学术汇报")
    prs.core_properties.subject = f"听众：{plan.get('audience', {}).get('name', plan.get('audience', {}).get('id'))}"
    prs.core_properties.comments = "由 academic-talk-content-director 生成；事实与边界见逐页备注。"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(output_path))
    return {
        "mode": mode,
        "template_path": str(template) if template else None,
        "source_deck_path": str(source_deck) if source_deck else None,
        "source_deck_sha256": sha256(source_deck) if source_deck else None,
        "master_count": len(prs.slide_masters),
        "layouts_used": [slide.slide_layout.name for slide in prs.slides],
        "slide_actions": actions,
        "rollback": "以 source_deck_path 的原文件和 source_deck_sha256 校验后重新运行；输入原稿从未写入。",
    }


def write_evidence_and_notes(plan: dict[str, Any], output_dir: Path) -> None:
    from .common import dump_json
    evidence = {
        "case_id": plan.get("case_id"),
        "goal": plan.get("goal"),
        "audience": plan.get("audience"),
        "constraints": plan.get("constraints"),
        "timing": plan.get("timing"),
        "selection": plan.get("selection"),
        "facts_ledger": plan.get("facts_ledger"),
        "sources": plan.get("sources"),
        "slides": plan.get("slides"),
        "uncertainties": plan.get("uncertainties", []),
        "limitations": plan.get("limitations", []),
        "note": "所有页面合计即固定页数；问答仅置于备注，不含备份页。",
    }
    dump_json(output_dir / "evidence.json", evidence)
    lines = [
        "# 逐页讲稿、证据与转场", "",
        f"- 报告目标：{plan.get('goal')}",
        f"- 听众：{plan.get('audience', {}).get('name', plan.get('audience', {}).get('id'))}",
        f"- 固定约束：{plan['constraints']['slide_count']} 页，{plan['constraints']['duration_seconds']} 秒", "",
    ]
    facts = {fact["fact_id"]: fact for fact in plan.get("facts_ledger", [])}
    for index, slide in enumerate(plan["slides"], start=1):
        refs = slide.get("source_refs", [])
        if not refs:
            refs = [ref for fact_id in slide.get("fact_ids", []) for ref in facts[fact_id].get("source_refs", [])]
        lines.extend([
            f"## {index}. {slide['title']}（{slide['slide_id']}）", "",
            f"- 叙事角色：{slide['role']}",
            f"- 核心主张：{slide['core_claim']}",
            f"- 讲述：{slide['speaking_seconds']} 秒；转场：{slide.get('transition_seconds', 0)} 秒",
            f"- 来源：{_format_refs(refs)}", "",
            "**讲稿**", "", slide["script"], "",
            "**转场**", "", slide.get("transition", "") or "（结束）", "",
        ])
        for item in slide.get("qa", []):
            lines.extend([
                "**高风险问答与边界**", "",
                f"- 问：{item['question']}", f"- 答：{item['answer']}",
                f"- 证据：{_format_refs(item.get('source_refs', []))}",
                f"- 限制：{item['limitation']}", f"- 无法回答：{item['unanswerable_boundary']}", "",
            ])
    (output_dir / "speaker_notes.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")
