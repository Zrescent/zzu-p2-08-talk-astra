"""Build a rehearsal sheet with verifiable evidence excerpts."""
import re
from .common import TalkError


def rehearse(plan, validation):
    evidence, cues = {}, []
    for fact in plan["facts_ledger"]:
        rows = evidence[fact["fact_id"]] = []
        for ref in fact["source_refs"]:
            path = validation["resolved_sources"][ref["source_id"]]
            loc = ref["locator"]
            row = dict(ref, check="manual")
            rows.append(row)
            match = re.search(r"文件第(\d+)(?:[-–至](\d+))?行", loc)
            if match and path.suffix.lower() in (".md", ".txt"):
                lines = path.read_text(encoding="utf-8-sig").splitlines()
                a, b = int(match[1]), int(match[2] or match[1])
                if not 1 <= a <= b <= len(lines):
                    raise TalkError(f"{fact['fact_id']} 引文越界 {loc}")
                excerpt = "\n".join(lines[a-1:b])
                if not excerpt.strip():
                    raise TalkError(f"{fact['fact_id']} 引文为空 {loc}")
                row.update(check="located", excerpt=excerpt[:600])
    clock = 0
    for page in plan["slides"]:
        seconds = page["speaking_seconds"]
        units = len(re.findall(r"[\u3400-\u9fff]|[a-zA-Z0-9.]+", page["script"]))
        clock += seconds
        cues.append(dict(page=page["slide_id"], start=clock-seconds,
                         transition_at=clock, next_at=clock+page["transition_seconds"],
                         units_per_min=round(60*units/max(seconds, 1)),
                         review_pace=units > seconds*4, facts=page.get("fact_ids", []),
                         cue=page.get("transition")))
        clock += page["transition_seconds"]
    return dict(evidence=evidence, cues=cues, remaining=plan["constraints"]["duration_seconds"]-clock)
