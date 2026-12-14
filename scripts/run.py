#!/usr/bin/env python3
"""Single deterministic entry point.

Example:
  python scripts/run.py --case /input/case.json --task /input/task.md \
    --plan /app/work/plan.json --alternate-plan /app/work/plan_alt.json \
    --workdir /app/work --outdir /app/output
"""
from __future__ import annotations

import argparse
import copy
import logging
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from talkdeck import __version__
from talkdeck.build import build_deck, write_evidence_and_notes
from talkdeck.common import TalkError, dump_json, file_record, load_json, resolve_path, sha256, utc_now
from talkdeck.rehearse import rehearse
from talkdeck.plan import compare_audiences, validate_plan
from talkdeck.render import render_previews
from talkdeck.verify import verify_deck


def _base_result(case: dict[str, Any]) -> dict[str, Any]:
    return {
        "case_id": case.get("case_id"),
        "output_contract": copy.deepcopy(case.get("output_contract")),
        "skill": {"name": "academic-talk-content-director", "version": __version__},
        "status": "running",
        "artifacts": [],
        "sources": [],
        "uncertainties": [],
        "limitations": [],
        "changes": [],
        "gaps": [],
        "errors": [],
        "started_utc": utc_now(),
    }


def _write_result(outdir: Path, result: dict[str, Any]) -> None:
    dump_json(outdir / "result.json", result)


def _artifact_list(outdir: Path) -> list[dict[str, Any]]:
    paths = [outdir / "deck.pptx", outdir / "evidence.json", outdir / "speaker_notes.md",
             outdir / "narrative_plan.json", outdir / "alternate_narrative.json",
             outdir / "changes.json", outdir / "verification.json",
             outdir / "audience_comparison.json", outdir / "versions.json", outdir / "previews/deck.pdf"]
    paths.extend(sorted((outdir / "previews").glob("slide-*.png")))
    paths.append(outdir / "previews/RENDER_UNAVAILABLE.txt")
    return [file_record(path, outdir) for path in paths if path.is_file()]


def _configure_logging(workdir: Path) -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.FileHandler(workdir / "run.log", mode="w", encoding="utf-8"),
                  logging.StreamHandler(sys.stdout)],
        force=True,
    )


def run(args: argparse.Namespace) -> int:
    case_path = Path(args.case).resolve()
    plan_path = Path(args.plan).resolve()
    workdir = Path(args.workdir).resolve()
    outdir = Path(args.outdir).resolve()
    workdir.mkdir(parents=True, exist_ok=True)
    outdir.mkdir(parents=True, exist_ok=True)
    _configure_logging(workdir)
    case: dict[str, Any] = {}
    plan: dict[str, Any] = {}
    result = _base_result(case)
    try:
        case = load_json(case_path)
        if not isinstance(case, dict):
            raise TalkError("case.json 顶层必须是对象")
        result = _base_result(case)
        _write_result(outdir, result)  # Early, recoverable status before expensive work.
        task_path = Path(args.task).resolve() if args.task else case_path.parent / "task.md"
        if not task_path.is_file():
            raise TalkError(f"缺少 task.md：{task_path}", category="missing_input")
        plan = load_json(plan_path)
        alternate = load_json(Path(args.alternate_plan).resolve()) if args.alternate_plan else None
        bases = [case_path.parent, plan_path.parent, workdir, Path("/input")]
        logging.info("Validate narrative, sources, fixed timing and page count")
        validation = validate_plan(plan, case, bases)
        dump_json(outdir / "rehearsal.json", rehearse(plan, validation))
        if alternate is not None:
            alternate_validation = validate_plan(alternate, case, bases, enforce_case_audience=False)
            comparison = compare_audiences(plan, alternate)
            if comparison["status"] != "passed":
                raise TalkError("跨听众复验失败：" + str(comparison["checks"]))
        else:
            alternate_validation = None
            comparison = {"status": "not_run", "checks": {}, "limitation": "未提供 alternate plan，未执行跨听众事实不变性复验。"}
        dump_json(outdir / "audience_comparison.json", comparison)

        checklist = {
            "case_id": case.get("case_id"),
            "task_md": {"path": str(task_path), "sha256": sha256(task_path)},
            "materials": [{"id": source.get("id"), "path": str(validation["resolved_sources"].get(source.get("id"))),
                           "sha256": validation["source_hashes"].get(source.get("id"))}
                          for source in plan.get("sources", [])],
            "edit_scope": {"mode": plan.get("mode", "template"), "base_indices": [s.get("base_index") for s in plan["slides"]]},
            "do_not_modify": ["输入论文/附件", "模板文件", "起始原稿", "未标记 rebuild/create 的保留页正文"],
            "target_formats": ["native_editable_pptx", "evidence_json", "speaker_notes_md", "real_pdf_png", "versions_json"],
            "fixed_constraints": plan.get("constraints"),
        }
        dump_json(workdir / "input_checklist.json", checklist)
        result["sources"] = checklist["materials"]
        result["uncertainties"] = copy.deepcopy(plan.get("uncertainties", []))
        result["limitations"] = copy.deepcopy(plan.get("limitations", []))
        if plan.get("mode", "template") == "template" and validation.get("template_path") is None:
            result["limitations"].append("未提供模板；使用 python-pptx 默认母版并设为16:9，不代表指定机构模板。")
        result["timing"] = validation["timing"]
        result["planning_warnings"] = validation["warnings"]
        dump_json(outdir / "narrative_plan.json", plan)
        if alternate is not None:
            dump_json(outdir / "alternate_narrative.json", alternate)
        write_evidence_and_notes(plan, outdir)

        logging.info("Build editable PPTX from real template/source deck")
        deck_path = outdir / "deck.pptx"
        changes = build_deck(plan, validation, bases, deck_path)
        changes["selection_decisions"] = copy.deepcopy(plan.get("selection", []))
        changes["unchanged"] = ["所有输入材料与原稿", "preserve 页面正文", "母版和未选用版式"]
        dump_json(outdir / "changes.json", changes)
        result["status"] = "deck_built"
        result["changes"] = [{"slide_id": item["slide_id"], "action": item["action"],
                              "base_index": item.get("base_index"), "reason": item.get("reason")}
                             for item in changes["slide_actions"]]
        result["artifacts"] = _artifact_list(outdir)
        _write_result(outdir, result)
        versions = [{
            "version": "v1-editable", "created_utc": utc_now(),
            "deck_sha256": sha256(deck_path), "plan_sha256": sha256(plan_path),
            "alternate_plan_sha256": sha256(args.alternate_plan) if args.alternate_plan else None,
            "description": "原生可编辑首版，已写逐页备注与证据。",
        }]

        logging.info("Render the actual PPTX")
        render = render_previews(deck_path, outdir / "previews", workdir)
        logging.info("Reopen and verify PPTX/PDF/PNG")
        verification = verify_deck(deck_path, plan, render)
        verification["planning_warnings"] = validation["warnings"]
        verification["timing"] = validation["timing"]
        verification["audience_comparison"] = comparison.get("status")
        dump_json(outdir / "verification.json", verification)
        versions.append({
            "version": "v2-verified", "created_utc": utc_now(),
            "deck_sha256": sha256(deck_path), "pdf_sha256": render.get("pdf_sha256"),
            "verification_status": verification["status"], "render_status": render["status"],
            "description": "重开成品并核对结构、页数、备注、母版和真实预览。",
        })
        dump_json(outdir / "versions.json", versions)

        result["render"] = {key: value for key, value in render.items() if key not in {"png", "pdf"}}
        result["render"]["pdf"] = "previews/deck.pdf" if render.get("pdf") else None
        result["render"]["png_count"] = len(render.get("png", []))
        result["verification"] = {"status": verification["status"], "errors": verification["errors"],
                                  "warnings": verification["warnings"]}
        result["audience_comparison"] = comparison
        result["versions"] = versions
        result["limitations"].extend(render.get("limitations", []))
        if alternate is None:
            result["limitations"].append(comparison["limitation"])
            result["gaps"].append("缺少跨听众对照计划")
        if render["status"] != "rendered":
            result["gaps"].append("真实 PDF/PNG 预览未完整生成")
        if not verification["passed"]:
            result["gaps"].append("成品结构或渲染校验未通过")
        result["status"] = "completed" if verification["passed"] and render["status"] == "rendered" and alternate is not None else "partial"
        result["artifacts"] = _artifact_list(outdir)
        result["completed_utc"] = utc_now()
        _write_result(outdir, result)
        logging.info("Finished with status %s", result["status"])
        return 0 if result["status"] in {"completed", "partial"} else 3
    except TalkError as exc:
        logging.error("%s", exc)
        result["status"] = "failed" if not (outdir / "deck.pptx").is_file() else "partial"
        result["errors"].append({"category": exc.category, "message": str(exc)})
        result["gaps"].append("输入或叙事契约未通过，未伪造缺失内容")
        result["sources"] = result.get("sources") or [
            {"id": source.get("id"), "path": source.get("path"), "status": "declared_not_validated"}
            for source in plan.get("sources", []) if isinstance(source, dict)
        ] if isinstance(plan, dict) else []
        result["artifacts"] = _artifact_list(outdir)
        result["completed_utc"] = utc_now()
        _write_result(outdir, result)
        return exc.code
    except Exception as exc:
        logging.exception("Unexpected runtime failure")
        result["status"] = "failed" if not (outdir / "deck.pptx").is_file() else "partial"
        result["errors"].append({"category": "execution_error", "message": f"{type(exc).__name__}: {exc}"})
        result["gaps"].append("执行中断；已保留可用文件和原始输入")
        result["artifacts"] = _artifact_list(outdir)
        result["completed_utc"] = utc_now()
        _write_result(outdir, result)
        return 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True, help="/input/case.json")
    parser.add_argument("--task", help="/input/task.md；默认与 case.json 同目录")
    parser.add_argument("--plan", required=True, help="Agent 阅读实际材料后编写的 plan.json")
    parser.add_argument("--alternate-plan", help="同材料、同时长页数的另一听众 plan；用于事实不变性复验")
    parser.add_argument("--workdir", required=True, help="临时目录，通常 /app/work")
    parser.add_argument("--outdir", required=True, help="交付目录，通常 /app/output")
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())

