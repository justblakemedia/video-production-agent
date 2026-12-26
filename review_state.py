"""Durable private review decisions and one active version per production job. No network or publishing."""
from pathlib import Path
import cut_engine as w
STATES=("awaiting_selection","awaiting_critic","needs_changes","rights_hold","reviewed","delivered","unresolved_current")
DISP={"pending":"awaiting_critic","needs_changes":"needs_changes","rights_hold":"rights_hold","pass":"reviewed"}
OWNERS={"editor","producer","rights-owner","independent-critic","private-owner"}
def text(x,n):
    return isinstance(x,str) and 0<len(x.strip())<=n and len(x)<=n and not any(ord(c)<32 or ord(c)==127 for c in x)
def row_ref(row):return {k:row[k] for k in ("work_id","version","mode","plan_sha256")}
def paths(d):
    return {p.stem:p for p in d.glob("*.json") if p.name!="current.json" and not p.is_symlink()}
def check(row,job,v,catalog):
    w.need(row["work_id"]==job and row["version"]==v and row["mode"]==catalog["mode"] and catalog["versions"].get(v)==row["plan_sha256"],"catalog mode or version drift")
    w.need(row["state"] in STATES[:-1],"invalid workflow state")
def active(d,catalog):
    rows=paths(d); job=d.name;p=d/".current"
    if p.exists():
        w.need(not p.is_symlink(),"invalid current version pointer");ref=w.read(p);v=w.key(ref["version"])
        w.need(v in rows,"current version row missing");row=w.read(rows[v]);check(row,job,v,catalog)
        w.need(ref==row_ref(row),"current version pointer drift");return v
    # Legacy snapshots have no ordering metadata. Never pick the newest lexically or by mtime.
    for v,file in rows.items():check(w.read(file),job,v,catalog)
    if len(rows)==1:return next(iter(rows))
    v=catalog.get("current_version")
    if v is not None:w.need(v in rows,"unverified legacy current version");return v
    return None if not rows else "?"
def recover(d,atomic):
    wal=d/".review-write"
    if not wal.exists():return
    w.need(not wal.is_symlink(),"invalid pending transaction")
    t=w.read(wal);row=t["row"];v=w.key(row["version"])
    w.need(row["work_id"]==d.name and v!="current","invalid pending row")
    ptr=t["pointer"];w.need(ptr is None or ptr["work_id"]==d.name,"invalid pending pointer")
    atomic(d/(v+".json"),row)
    if ptr is not None:atomic(d/".current",ptr)
    wal.unlink()
def commit(d,row,ptr,atomic):
    # One local writer and per-job flock. WAL replay completes an interrupted row+pointer pair.
    atomic(d/".review-write",{"row":row,"pointer":ptr});recover(d,atomic)
def decision(event,row,event_id,duration_ms):
    evidence=event.get("evidence")
    w.need(isinstance(evidence,list) and 1<=len(evidence)<=8 and all(text(x,240) for x in evidence),"critic evidence missing or unbounded")
    v=event.get("disposition")
    if v is None and event.get("verdict")=="pass-private-review":v="pass"
    else:w.need("verdict" not in event,"supply one review disposition")
    w.need(v in DISP and (event["role"]=="independent-critic" or (v=="rights_hold" and event["role"]=="rights-owner")),"review disposition or role invalid")
    who=event.get("owner","independent-critic" if v=="pass" else None);w.need(who in OWNERS,"bounded follow-up owner required")
    notes=event.get("notes",[]); w.need(isinstance(notes,list) and len(notes)<=8 and (notes or v not in ("needs_changes","rights_hold")),"timecoded review reasons required")
    for n in notes:
        w.need(isinstance(n,dict) and set(n)=={"at_ms","reason"} and type(n["at_ms"]) is int and 0<=n["at_ms"]<duration_ms and text(n["reason"],240),"invalid timecoded review reason")
    return {"event_id":event_id,"render_sha256":row["render_sha256"],"disposition":v,"owner":who,"notes":notes,"evidence":evidence,"role":event["role"]}
def resolution(e,old):
    if old["state"] == "needs_changes" and "creative_retries" in old:
        w.need(old["creative_retries"] < 2, "creative retry limit reached, hold for owner")
    if old["state"] not in ("needs_changes","rights_hold"):return
    doc=e.get("resolution",{});w.need(isinstance(doc,dict) and doc.get("review_event")==old.get("critic_reference") and doc.get("owner") in OWNERS and text(doc.get("summary"),240),"revision must resolve exact prior review")
    if old["state"]=="rights_hold":w.need(doc.get("owner")=="rights-owner" and text(doc.get("rights_evidence"),240),"rights hold requires trusted clearance evidence for new version")
