"""Narrative contract validation and audience-invariance checks."""
from __future__ import annotations

import copy
import json
import math
import re
from pathlib import Path
from typing import Any, Iterable

from .common import TalkError, resolve_path, sha256, stable_id

ALLOWED_ROLES = {
    "title", "hook", "background", "question", "methods", "results",
    "discussion", "limitations", "conclusion", "summary", "acknowledgment",
}
FORBIDDEN_ROLES = {"backup", "appendix", "extra", "hidden"}
DECISIONS = {"keep", "drop", "merge"}
LEVELS = {"high", "medium", "low"}
EVIDENCE = {"strong", "moderate", "weak", "none"}


def _errors(errors: list[str]) -> None:
    if errors:
        raise TalkError("叙事计划未通过校验：\n- " + "\n- ".join(errors), code=2)


def _source_refs_valid(refs: Any, source_ids: set[str], where: str, errors: list[str]) -> None:
    if not isinstance(refs, list):
        errors.append(f"{where}.source_refs 必须是数组")
        return
    for index, ref in enumerate(refs):
        if not isinstance(ref, dict):
            errors.append(f"{where}.source_refs[{index}] 必须是对象")
            continue
        if ref.get("source_id") not in source_ids:
            errors.append(f"{where}.source_refs[{index}] 引用了未登记来源")
        if not str(ref.get("locator", "")).strip():
            errors.append(f"{where}.source_refs[{index}] 缺少可定位 locator")


def estimate_script_seconds(script: str, cjk_per_minute: int = 220, words_per_minute: int = 150) -> float:
    cjk = len(re.findall(r"[\u3400-\u9fff]", script))
    latin_words = len(re.findall(r"[A-Za-z0-9]+(?:[.+−–-][A-Za-z0-9]+)*", script))
    punctuation_pause = len(re.findall(r"[。！？；!?;]", script)) * 0.35
    return cjk * 60.0 / cjk_per_minute + latin_words * 60.0 / words_per_minute + punctuation_pause


def timing_report(plan: dict[str, Any]) -> dict[str, Any]:
    slides = plan.get("slides", [])
    speaking = sum(int(slide.get("speaking_seconds", 0)) for slide in slides)
    transitions = sum(int(slide.get("transition_seconds", 0)) for slide in slides)
    timing = plan.get("timing", {})
    qa = int(timing.get("qa_reserve_seconds", 0))
    buffer = int(timing.get("buffer_seconds", 0))
    total = speaking + transitions + qa + buffer
    return {
        "speaking_seconds": speaking,
        "transition_seconds": transitions,
        "qa_reserve_seconds": qa,
        "buffer_seconds": buffer,
        "planned_total_seconds": total,
        "required_total_seconds": plan.get("constraints", {}).get("duration_seconds"),
        "exact_match": total == plan.get("constraints", {}).get("duration_seconds"),
    }


def _constraint(case: dict[str, Any], key: str, default: Any = None) -> Any:
    if key in case:
        return case[key]
    constraints = case.get("constraints")
    if isinstance(constraints, dict) and key in constraints:
        return constraints[key]
    return default


def validate_plan(plan: dict[str, Any], case: dict[str, Any], bases: Iterable[Path],
                  *, enforce_case_audience: bool = True) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(plan, dict):
        raise TalkError("plan.json 顶层必须是对象")
    if plan.get("case_id") not in (None, case.get("case_id")):
        errors.append("plan.case_id 与 case.json 不一致")
    constraints = plan.get("constraints")
    if not isinstance(constraints, dict):
        errors.append("缺少 constraints 对象")
        constraints = {}
    duration = constraints.get("duration_seconds")
    count = constraints.get("slide_count")
    if not isinstance(duration, int) or duration <= 0:
        errors.append("constraints.duration_seconds 必须是正整数")
    if not isinstance(count, int) or count <= 0:
        errors.append("constraints.slide_count 必须是正整数")
    for key, expected in (("duration_seconds", _constraint(case, "duration_seconds")),
                          ("slide_count", _constraint(case, "slide_count"))):
        if expected is not None and constraints.get(key) != expected:
            errors.append(f"constraints.{key} 与 case.json 不一致")
    case_audience = _constraint(case, "audience")
    audience = plan.get("audience", {})
    if not isinstance(audience, dict) or not audience.get("id") or not audience.get("knowledge"):
        errors.append("audience 必须含 id、knowledge，并说明其知识与关注点")
    if enforce_case_audience and case_audience and audience.get("name", audience.get("id")) != case_audience:
        # A case audience label is authoritative; an agent may use a stable id plus the exact name.
        if audience.get("name") != case_audience and audience.get("id") != case_audience:
            errors.append("audience.name 或 id 必须与 case.json 的 audience 一致")
    if not str(plan.get("goal", "")).strip():
        errors.append("goal 不能为空")

    sources = plan.get("sources")
    if not isinstance(sources, list) or not sources:
        errors.append("sources 至少登记一个实际材料")
        sources = []
    source_ids = {source.get("id") for source in sources if isinstance(source, dict)}
    if len(source_ids) != len(sources) or None in source_ids:
        errors.append("sources.id 必须唯一且非空")
    resolved_sources: dict[str, Path] = {}
    for index, source in enumerate(sources):
        if not isinstance(source, dict):
            errors.append(f"sources[{index}] 必须是对象")
            continue
        path = resolve_path(source.get("path"), bases)
        if path is None or not path.is_file():
            errors.append(f"来源材料不存在：{source.get('path')}")
        else:
            resolved_sources[source["id"]] = path

    facts = plan.get("facts_ledger")
    if not isinstance(facts, list) or not facts:
        errors.append("facts_ledger 至少包含一条来源化事实")
        facts = []
    fact_ids: set[str] = set()
    for index, fact in enumerate(facts):
        if not isinstance(fact, dict):
            errors.append(f"facts_ledger[{index}] 必须是对象")
            continue
        fact_id = fact.get("fact_id")
        if not isinstance(fact_id, str) or not stable_id(fact_id):
            errors.append(f"facts_ledger[{index}].fact_id 缺失或格式无效")
        elif fact_id in fact_ids:
            errors.append(f"事实 ID 重复：{fact_id}")
        else:
            fact_ids.add(fact_id)
        if not str(fact.get("statement", "")).strip():
            errors.append(f"facts_ledger[{index}].statement 不能为空")
        if fact.get("status", "reported") not in {"reported", "inferred", "hypothesis", "conflicted"}:
            errors.append(f"facts_ledger[{index}].status 无效")
        _source_refs_valid(fact.get("source_refs"), source_ids, f"facts_ledger[{index}]", errors)
        if not fact.get("source_refs"):
            errors.append(f"facts_ledger[{index}] 必须有来源定位")

    selection = plan.get("selection")
    if not isinstance(selection, list) or not selection:
        errors.append("selection 必须记录保留、合并或舍弃及理由")
        selection = []
    candidate_ids: set[str] = set()
    for index, item in enumerate(selection):
        if not isinstance(item, dict):
            errors.append(f"selection[{index}] 必须是对象")
            continue
        candidate_id = item.get("candidate_id")
        if not isinstance(candidate_id, str) or not stable_id(candidate_id):
            errors.append(f"selection[{index}].candidate_id 无效")
        elif candidate_id in candidate_ids:
            errors.append(f"候选内容 ID 重复：{candidate_id}")
        else:
            candidate_ids.add(candidate_id)
        if item.get("necessity") not in LEVELS:
            errors.append(f"selection[{index}].necessity 必须为 high/medium/low")
        if item.get("evidence_strength") not in EVIDENCE:
            errors.append(f"selection[{index}].evidence_strength 无效")
        if not isinstance(item.get("time_cost_seconds"), int) or item.get("time_cost_seconds", 0) < 0:
            errors.append(f"selection[{index}].time_cost_seconds 必须为非负整数")
        if item.get("decision") not in DECISIONS:
            errors.append(f"selection[{index}].decision 无效")
        if not str(item.get("reason", "")).strip():
            errors.append(f"selection[{index}] 必须留下取舍理由")

    slides = plan.get("slides")
    if not isinstance(slides, list):
        errors.append("slides 必须是数组")
        slides = []
    if isinstance(count, int) and len(slides) != count:
        errors.append(f"页数必须精确为 {count}，当前为 {len(slides)}；不得增加备份页")
    slide_ids: set[str] = set()
    base_indices: list[int] = []
    for index, slide in enumerate(slides):
        where = f"slides[{index}]"
        if not isinstance(slide, dict):
            errors.append(f"{where} 必须是对象")
            continue
        slide_id = slide.get("slide_id")
        if not isinstance(slide_id, str) or not stable_id(slide_id):
            errors.append(f"{where}.slide_id 无效")
        elif slide_id in slide_ids:
            errors.append(f"页面 ID 重复：{slide_id}")
        else:
            slide_ids.add(slide_id)
        role = slide.get("role")
        if role not in ALLOWED_ROLES or role in FORBIDDEN_ROLES:
            errors.append(f"{where}.role={role!r} 无效；问答与备份内容写入备注，不占页")
        for key in ("title", "core_claim", "script"):
            if not str(slide.get(key, "")).strip():
                errors.append(f"{where}.{key} 不能为空")
        if not isinstance(slide.get("key_points"), list) or len(slide.get("key_points", [])) > 5:
            errors.append(f"{where}.key_points 必须是至多 5 条的数组")
        seconds = slide.get("speaking_seconds")
        transition_seconds = slide.get("transition_seconds", 0)
        if not isinstance(seconds, int) or seconds <= 0:
            errors.append(f"{where}.speaking_seconds 必须是正整数")
        if not isinstance(transition_seconds, int) or transition_seconds < 0:
            errors.append(f"{where}.transition_seconds 必须为非负整数")
        if isinstance(seconds, int):
            estimate = estimate_script_seconds(str(slide.get("script", "")))
            if estimate > seconds + 1:
                errors.append(f"{where} 讲稿估计需 {estimate:.1f}s，超过讲述预算 {seconds}s")
            elif estimate < seconds * 0.35 and seconds >= 30:
                warnings.append(f"{where} 讲稿明显短于预算，需确认是否留有图示讲解或停顿")
        if "transition" not in slide:
            errors.append(f"{where} 必须显式给出 transition（末页可为空字符串）")
        _source_refs_valid(slide.get("source_refs", []), source_ids, where, errors)
        if role not in {"title", "acknowledgment"} and not slide.get("source_refs") and not slide.get("fact_ids"):
            errors.append(f"{where} 内容页必须有 source_refs 或 fact_ids")
        unknown_facts = set(slide.get("fact_ids", [])) - fact_ids
        if unknown_facts:
            errors.append(f"{where} 引用了未登记事实：{sorted(unknown_facts)}")
        unknown_candidates = set(slide.get("candidate_ids", [])) - candidate_ids
        if unknown_candidates:
            errors.append(f"{where} 引用了未登记候选内容：{sorted(unknown_candidates)}")
        decisions = {item.get("candidate_id"): item.get("decision") for item in selection if isinstance(item, dict)}
        dropped_used = [cid for cid in slide.get("candidate_ids", []) if decisions.get(cid) == "drop"]
        if dropped_used:
            errors.append(f"{where} 不得重新引入已舍弃候选内容：{dropped_used}")
        if slide.get("risk_level") not in LEVELS:
            errors.append(f"{where}.risk_level 必须为 high/medium/low")
        qa = slide.get("qa", [])
        if slide.get("risk_level") == "high" and not qa:
            errors.append(f"{where} 高风险主张必须有问答、限制和无法回答边界")
        for q_index, item in enumerate(qa if isinstance(qa, list) else []):
            for key in ("question", "answer", "limitation", "unanswerable_boundary"):
                if not str(item.get(key, "")).strip():
                    errors.append(f"{where}.qa[{q_index}].{key} 不能为空")
            _source_refs_valid(item.get("source_refs"), source_ids, f"{where}.qa[{q_index}]", errors)
            if not item.get("source_refs"):
                errors.append(f"{where}.qa[{q_index}] 必须可定位到来源")
        if slide.get("base_index") is not None:
            if not isinstance(slide.get("base_index"), int) or slide["base_index"] < 1:
                errors.append(f"{where}.base_index 必须从 1 开始")
            else:
                base_indices.append(slide["base_index"])
        visual = slide.get("visual")
        if visual and visual.get("path"):
            visual_path = resolve_path(visual.get("path"), bases)
            if visual_path is None or not visual_path.is_file():
                errors.append(f"{where}.visual 图片不存在：{visual.get('path')}")

    used_candidates = {cid for slide in slides if isinstance(slide, dict) for cid in slide.get("candidate_ids", [])}
    for item in selection:
        if isinstance(item, dict) and item.get("decision") in {"keep", "merge"} and item.get("candidate_id") not in used_candidates:
            warnings.append(f"候选内容 {item.get('candidate_id')} 标记为 {item.get('decision')} 但未映射到页面")

    if len(base_indices) != len(set(base_indices)):
        errors.append("adapt 模式不能重复占用同一 base_index")
    timing = plan.get("timing", {})
    for key in ("qa_reserve_seconds", "buffer_seconds"):
        if not isinstance(timing.get(key), int) or timing.get(key) < 0:
            errors.append(f"timing.{key} 必须为非负整数")
    if isinstance(duration, int) and timing_report(plan)["planned_total_seconds"] != duration:
        errors.append(f"讲述+转场+问答预留+缓冲必须精确等于 {duration}s：{timing_report(plan)}")

    mode = plan.get("mode", "template")
    if mode not in {"template", "adapt"}:
        errors.append("mode 必须为 template 或 adapt")
    template = resolve_path(plan.get("template_path") or case.get("template"), bases)
    source_deck = resolve_path(plan.get("source_deck_path") or case.get("source_deck") or case.get("base_deck"), bases)
    if mode == "template":
        declared_template = plan.get("template_path") or case.get("template")
        if declared_template and (template is None or not template.is_file()):
            errors.append(f"声明的模板不存在：{declared_template}")
    else:
        if source_deck is None or not source_deck.is_file():
            errors.append("adapt 模式必须提供实际 source_deck_path，并从原稿副本开始")
        if any(slide.get("base_index") is None for slide in slides):
            # New slides are allowed; their layout still comes from the source deck.
            if not plan.get("default_layout"):
                errors.append("adapt 模式新增页面时必须指定 default_layout")

    _errors(errors)
    return {
        "warnings": warnings,
        "timing": timing_report(plan),
        "resolved_sources": resolved_sources,
        "template_path": template,
        "source_deck_path": source_deck,
        "source_hashes": {key: sha256(path) for key, path in resolved_sources.items()},
    }


def _canonical_facts(plan: dict[str, Any]) -> list[dict[str, Any]]:
    facts = copy.deepcopy(plan.get("facts_ledger", []))
    return sorted(facts, key=lambda item: item.get("fact_id", ""))


def _focus(plan: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "slide_id": slide.get("slide_id"),
            "role": slide.get("role"),
            "candidate_ids": slide.get("candidate_ids", []),
            "speaking_seconds": slide.get("speaking_seconds"),
            "core_claim": slide.get("core_claim"),
        }
        for slide in plan.get("slides", [])
    ]


def compare_audiences(primary: dict[str, Any], alternate: dict[str, Any]) -> dict[str, Any]:
    """Require identical facts/sources but a real change in emphasis, not just a label."""
    checks = {
        "different_audience": primary.get("audience", {}).get("id") != alternate.get("audience", {}).get("id"),
        "same_constraints": primary.get("constraints") == alternate.get("constraints"),
        "facts_unchanged": _canonical_facts(primary) == _canonical_facts(alternate),
        "source_registry_unchanged": primary.get("sources") == alternate.get("sources"),
        "emphasis_changed": _focus(primary) != _focus(alternate),
    }
    changed_ids = [
        old.get("slide_id") for old, new in zip(_focus(primary), _focus(alternate)) if old != new
    ]
    return {
        "status": "passed" if all(checks.values()) else "failed",
        "checks": checks,
        "primary_audience": primary.get("audience"),
        "alternate_audience": alternate.get("audience"),
        "changed_slide_ids": changed_ids,
        "fact_ledger_sha256": sha256_json(_canonical_facts(primary)),
        "interpretation": "仅证明跨版本事实台账与来源登记一致，且叙事重点发生变化；不证明科学内容本身正确。",
    }


def sha256_json(value: Any) -> str:
    import hashlib
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()
