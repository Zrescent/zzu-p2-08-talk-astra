"""Reopen and inspect the delivered PPTX and its actual render outputs."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from pptx import Presentation
from pptx.util import Emu, Pt


def _estimated_text_overflow(shape: Any) -> float | None:
    if not getattr(shape, "has_text_frame", False) or not shape.text.strip():
        return None
    if shape.width <= 0 or shape.height <= 0:
        return None
    width_in = shape.width / 914400
    height_in = shape.height / 914400
    required_points = 0.0
    for paragraph in shape.text_frame.paragraphs:
        text = paragraph.text
        if not text:
            continue
        sizes = [run.font.size.pt for run in paragraph.runs if run.font.size is not None]
        font_size = max(sizes or [18.0])
        # Conservative mixed CJK/Latin width estimate; flagged values require visual review.
        units = sum(1.0 if "\u3400" <= char <= "\u9fff" else 0.53 for char in text)
        chars_per_line = max(1.0, width_in * 72.0 / (font_size * 0.95))
        lines = max(1, int((units + chars_per_line - 1) // chars_per_line))
        required_points += lines * font_size * 1.22 + 4
    available_points = height_in * 72.0
    return required_points / available_points if available_points else None


def verify_deck(deck_path: Path, plan: dict[str, Any], render: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    prs = Presentation(str(deck_path))
    expected_count = plan["constraints"]["slide_count"]
    if len(prs.slides) != expected_count:
        errors.append(f"PPTX 页数 {len(prs.slides)} != {expected_count}")
    slide_reports = []
    explicit_fonts: set[str] = set()
    slide_width, slide_height = prs.slide_width, prs.slide_height
    for index, slide in enumerate(prs.slides, start=1):
        spec = plan["slides"][index - 1]
        page_errors: list[str] = []
        page_warnings: list[str] = []
        notes = slide.notes_slide.notes_text_frame.text
        for marker in ("SLIDE_ID:", "CORE_CLAIM:", "TIMING:", "SOURCES:", "SCRIPT:", "TRANSITION:", "QA_AND_BOUNDARIES:"):
            if marker not in notes:
                page_errors.append(f"备注缺少 {marker}")
        if f"SLIDE_ID: {spec['slide_id']}" not in notes:
            page_errors.append("备注 slide_id 与计划不一致")
        native_text = sum(1 for shape in slide.shapes if getattr(shape, "has_text_frame", False) and shape.text.strip())
        pictures = sum(1 for shape in slide.shapes if shape.shape_type == 13)
        if native_text == 0:
            page_errors.append("页面没有原生可编辑文本")
        for shape in slide.shapes:
            if getattr(shape, "has_text_frame", False):
                for paragraph in shape.text_frame.paragraphs:
                    for run in paragraph.runs:
                        if run.font.name:
                            explicit_fonts.add(run.font.name)
            if shape.left < -1000 or shape.top < -1000 or shape.left + shape.width > slide_width + 1000 or shape.top + shape.height > slide_height + 1000:
                page_errors.append(f"对象越界：{getattr(shape, 'name', shape.shape_type)}")
            if shape.shape_type == 13 and shape.width * shape.height > slide_width * slide_height * 0.9 and native_text < 2:
                page_errors.append("疑似整页图片，不能满足原生可编辑要求")
            ratio = _estimated_text_overflow(shape)
            if ratio is not None and ratio > 1.18:
                page_warnings.append(f"文本框可能溢出（估计需求/可用高度={ratio:.2f}）：{getattr(shape, 'name', 'textbox')}")
        errors.extend(f"第 {index} 页：{message}" for message in page_errors)
        warnings.extend(f"第 {index} 页：{message}" for message in page_warnings)
        slide_reports.append({
            "index": index, "slide_id": spec["slide_id"],
            "layout": slide.slide_layout.name, "native_text_shapes": native_text,
            "pictures": pictures, "notes_characters": len(notes),
            "errors": page_errors, "warnings": page_warnings,
        })
    if len(prs.slide_masters) < 1:
        errors.append("PPTX 未包含母版")

    pdf_page_count = None
    rendered_fonts: list[str] = []
    pdf_path = Path(render["pdf"]) if render.get("pdf") else None
    if pdf_path and pdf_path.is_file():
        try:
            import fitz
            document = fitz.open(pdf_path)
            pdf_page_count = len(document)
            for page in document:
                for font in page.get_fonts(full=True):
                    if len(font) > 3:
                        rendered_fonts.append(str(font[3]))
            document.close()
            if pdf_page_count != expected_count:
                errors.append(f"PDF 页数 {pdf_page_count} != {expected_count}")
        except Exception as exc:
            warnings.append(f"PDF 重开检查失败：{exc}")
    if rendered_fonts and explicit_fonts:
        key = lambda name: re.sub(r"[^a-z0-9]", "", name.lower())
        for font in sorted(explicit_fonts):
            if not any(key(font) in key(actual) for actual in rendered_fonts):
                warnings.append(f"PDF 未检测到 PPTX 显式字体 {font!r}，可能发生字体替换，需查看真实预览")

    png_paths = [Path(path) for path in render.get("png", [])]
    if render.get("status") == "rendered":
        if len(png_paths) != expected_count:
            errors.append(f"PNG 页数 {len(png_paths)} != {expected_count}")
        for path in png_paths:
            if not path.is_file() or path.stat().st_size < 1000:
                errors.append(f"PNG 无效或为空：{path}")
    else:
        warnings.append("未完成真实 PDF/PNG 全链路；当前结构检查不能替代视觉验收")
    return {
        "status": "passed" if not errors else "failed",
        "passed": not errors,
        "errors": errors,
        "warnings": warnings,
        "slide_count": len(prs.slides),
        "master_count": len(prs.slide_masters),
        "pdf_page_count": pdf_page_count,
        "png_count": len(png_paths),
        "pdf_fonts": sorted(set(rendered_fonts)),
        "pptx_explicit_fonts": sorted(explicit_fonts),
        "slides": slide_reports,
        "scope": "检查页数、备注、可编辑文本、对象边界、母版与真实渲染页数；文本溢出为启发式提示，科学正确性仍需逐条对照来源。",
    }
