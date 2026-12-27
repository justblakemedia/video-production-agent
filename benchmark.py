"""Local evaluation of host-verified evidence. No provider or publication capability."""
import re
from statistics import median
from common import need
from review_state import text

DIMENSIONS = ("emotion","story","rhythm","voice","b_roll","captions","branding","mix","cta","rights")


# Each technical/creative trace check and each timestamped finding is mandatory.
TRACE_MAP = {
    "story": ("emotion", "story", "cta"),
    "visuals": ("b_roll", "branding"),
    "pacing": ("rhythm",),
    "audio": ("voice", "mix"),
    "text-accessibility": ("captions",),
    "factual-alignment": ("story", "rights"),
    "technical-integrity": ("mix", "captions"),
}


def creative(report, duration_ms):
    need(isinstance(report,dict) and set(report)==set(DIMENSIONS), "timecoded creative review required")
    reasons=set()
    for key in DIMENSIONS:
        item=report[key]
        need(isinstance(item,dict) and item.get("decision")=="pass"
             and type(item.get("at_ms")) is int and 0 <= item["at_ms"] < duration_ms
             and text(item.get("reason"),320) and len(item["reason"].split())>=4
             and item["reason"].strip().casefold() not in reasons,
             "timecoded reason or correction required for "+key)
        reasons.add(item["reason"].strip().casefold())


def pin(value):
    return isinstance(value,str) and re.fullmatch("[0-9a-f]{64}",value)


def comparable(a,b):
    """Age-matched descriptive rates only. Caller independently reconciles native post to export."""
    for row in (a,b):
        need(text(row.get("post"),128) and pin(row.get("render_sha256"))
             and text(row.get("account"),128) and text(row.get("format"),64)
             and row.get("distribution")=="organic" and row.get("age_days")==7
             and row.get("metric") in ("saves","shares","comments")
             and type(row.get("value")) is int and row["value"]>=0
             and type(row.get("views")) is int and row["views"]>0
             and type(row.get("seconds")) is int and row["seconds"]>0, "missing verified observation")
    need(all(a[k]==b[k] for k in ("format","metric","account")) and a["post"]!=b["post"]
         and a["render_sha256"]!=b["render_sha256"]
         and max(a["seconds"],b["seconds"])<=1.2*min(a["seconds"],b["seconds"]), "unmatched posts")
    return tuple(r["value"]/r["views"] for r in (a,b))


def compare(rows):
    """Private pilot, 3–5 distinct jobs, after unblinding. Minutes include one correction."""
    need(3<=len(rows)<=5 and len({r["job"] for r in rows})==len(rows)
         and len({r["source_sha256"] for r in rows})==len(rows),"need 3–5 distinct jobs")
    savings=[]
    votes=0
    for r in rows:
        need(all(r.get(k) is True for k in ("cleared","blind","matched"))
             and all(pin(r.get(k+"_sha256")) for k in ("source","brief","correction","manual","assisted"))
             and r["manual_sha256"]!=r["assisted_sha256"]
             and all(type(r.get(k)) is int and r[k]>=0 for k in
                     ("manual_minutes","assisted_minutes","wait_minutes","critical_defects"))
             and min(r["manual_minutes"],r["assisted_minutes"])>0
             and r.get("preference") in ("assisted","manual","tie"),"unmatched or incomplete pilot")
        votes+=int(r["preference"]=="assisted")-int(r["preference"]=="manual")
        savings.append(100*(r["manual_minutes"]-r["assisted_minutes"])/r["manual_minutes"])
    value=median(savings)
    return dict(median_saving_pct=value,preference_margin=votes,
                candidate=value>=30 and votes>=0 and not any(r["critical_defects"] for r in rows))
