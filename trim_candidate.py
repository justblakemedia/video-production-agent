"""Stage one conservative private tail trim through the existing catalog. Not a public or paid endpoint."""
import workspace

import copy,fcntl,json,os,sys
from pathlib import Path
import dispatch as d,cut_engine as w,review_state as review

def protect_trim(p,mode,b,ev,end):
    w.need(end-b["in"]>=.65 and not b.get("speech") and not b.get("captions") and not b.get("hold_last"),"short, spoken, captioned or held cut needs manual editorial review")
    if p.get("editorial_version")==2:
        obs={o["id"]:o for o in p["observations"]};was=obs.get(b.get("observation"),{});keep=obs.get(ev["retained_observation"],{})
        w.need(keep and keep["id"]!=was.get("id") and keep["asset"]==b["asset"] and keep.get("subject")==was.get("subject") and keep.get("visible_or_heard")==was.get("visible_or_heard") and b["beat"] in keep.get("roles",[]) and keep["in"]<=b["in"] and abs(keep["out"]-end)<.000001,"review retained source span before trimming an evidence-backed beat")
        b["observation"]=keep["id"]
    else:w.need(mode=="synthetic" and p.get("fixture") is True and ev["retained_observation"] is None,"production trim needs reviewed editorial span")

def restore(host, private, rowdir, row, base, cat, ev):
    """Undo only the verified trim that produced the current rough cut."""
    edit_id = w.key(ev["trim_event_id"])
    edit = d.record(host / "trusted-events", edit_id)
    previous = row.get("predecessor") or {}
    w.need(edit.get("op") == "stage-tail-trim" and edit["work_id"] == ev["work_id"]
           and edit["target_version"] == row["version"] and edit["concept"] == ev["concept"]
           and edit["prior_version"] == previous.get("version")
           and edit["prior_render_sha256"] == previous.get("render_sha256")
           and base.get("trim_edit") == w.digest(edit)
           and d.record(private / "trim-receipts", edit_id) == packet(edit, edit_id, base),
           "not the selected trim")
    original = d.record(rowdir, edit["prior_version"])
    review.check(original, ev["work_id"], edit["prior_version"], cat)
    w.need(original["state"] != "rights_hold" and original["engine"] == w.engine_stamp()
           and original["render_sha256"] == previous["render_sha256"]
           and original["plan_sha256"] == edit["prior_plan_sha256"], "original unavailable")
    folder = d.verify_render_receipt(private, original)
    w.historical_export(folder, original["render_sha256"])
    plan = w.read(folder / "plan.json")
    w.need(w.digest(plan) == original["plan_sha256"] and plan["sources"] == base["sources"]
           and w.read(folder / "selection.json")["concept"] == ev["concept"],
           "original source or concept drift")
    return plan


def check_scope(host, job, version, cat, plan, row):
    if cat["mode"] == "internal-proof":
        workspace.bind(host, lab_only=True)
    if cat["mode"] != "private-owner":
        return
    packet, docs = d.routing.route(host, job, version, cat)
    w.need(w.digest(packet) == row["routing"]["packet_sha256"], "edit scope changed")
    d.drive_batch.read_current(host, packet, docs)
    d.routing.match_plan(plan, packet, docs)
    w.need(d.routing.research_gate(host,cat,packet,docs)==row["routing"].get("research"),
           "research review changed")
    if not workspace.LAB:
        d.producer_packet.inventory(host/"jobs"/job,packet,docs)


def trim(host,req):
    host=d.root_ok(workspace.bind(host)); w.need(isinstance(req,dict) and set(req)=={"work_id","event_id"},"only a trusted work/event reference is accepted")
    job=w.key(req["work_id"]);eid=w.key(req["event_id"]);ev=d.record(host/"trusted-events",eid)
    fields={"op","work_id","prior_version","target_version","prior_plan_sha256","prior_render_sha256","concept","cut_index","asset","source_in_ms","source_out_ms","trim_tail_ms","role","source_reference","retained_observation"}
    undo = ev.get("op") == "stage-restore-trim"
    if undo:
        fields = {"op", "work_id", "prior_version", "target_version", "prior_plan_sha256",
                  "prior_render_sha256", "concept", "role", "source_reference", "trim_event_id"}
    w.need(set(ev)==fields and (undo or ev["op"]=="stage-tail-trim") and ev["work_id"]==job and ev["role"]=="private-editor" and review.text(ev["source_reference"],240),"expected trusted, independently sourced trim event")
    v=w.key(ev["target_version"]);old=w.key(ev["prior_version"]);w.need(old!=v and v!="current" and old!="current","new distinct version required")
    private=d.root_ok(host/"jobs"/job);rowdir=host/"state"/job;w.need(rowdir.is_dir(),"prepare and render source cut first")
    with (rowdir/".lock").open("a+") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX);review.recover(rowdir,d.atomic)
        cat=d.record(host/"catalog",job);w.need(cat["client_id"]==workspace.CLIENT and cat["mode"] in d.MODES,"invalid job scope")
        w.need(workspace.LAB or cat["mode"]=="private-owner","private trim requires reviewed host route")
        if not workspace.LAB:
            source=d.record(rowdir,old)
            review.check(source,job,old,cat)
            w.need(source["state"]!="rights_hold","rights hold")
            check_scope(host,job,old,cat,d.record(private/"plans",old),source)
        folder=private/"trim-receipts";folder.mkdir(mode=0o700,exist_ok=True);store=folder/(eid+".json")
        if store.exists():
            receipt=d.record(folder,eid);target=d.record(private/"plans",v)
            w.need(receipt==packet(ev,eid,target) and cat["versions"].get(v)==w.digest(target) and target.get("trim_edit")==w.digest(ev),"trim event or staged plan drift")
            return receipt
        w.need(review.active(rowdir,cat)==old,"cannot edit a stale version")
        row=d.record(rowdir,old);review.check(row,job,old,cat)
        w.need(row["state"] in ("awaiting_critic","needs_changes","reviewed","delivered") and row.get("engine")==w.engine_stamp(),"review historical engine or resolve rights hold first")
        w.need(row["plan_sha256"]==ev["prior_plan_sha256"] and row["render_sha256"]==ev["prior_render_sha256"],"exact prior plan/export required")
        previous=d.verify_render_receipt(private, row);w.historical_export(previous,row["render_sha256"])
        base=d.record(private/"plans",old);w.need(w.digest(base)==ev["prior_plan_sha256"] and base==w.read(previous/"plan.json"),"source plan drift")
        w.need(w.read(previous/"selection.json")["concept"]==ev["concept"],"not the original selected concept")
        w.need(base.get("export_profile", "review-720") == "review-720", "edit the rough cut first")
        check_scope(host, job, old, cat, base, row)
        if undo:
            p = restore(host, private, rowdir, row, base, cat, ev)
        else:
            p=copy.deepcopy(base);c=next(x for x in p["concepts"] if x["id"]==ev["concept"]);idx=ev["cut_index"]
            w.need(type(idx) is int and 0<=idx<len(c["cuts"]),"unknown cut index");b=c["cuts"][idx];edl=w.read(previous/"edit-list.json")
            w.need(edl["cuts"]==c["cuts"] and b["asset"]==ev["asset"] and all(type(ev[k]) is int for k in ("source_in_ms","source_out_ms","trim_tail_ms")) and abs(ev["source_in_ms"]-b["in"]*1000)<.001 and abs(ev["source_out_ms"]-b["out"]*1000)<.001,"original edit list, asset or timebase mismatch")
            delta=ev["trim_tail_ms"];w.need(100<=delta<=1500,"tail trim must be 100–1500 ms");end=(ev["source_out_ms"]-delta)/1000
            protect_trim(p,cat["mode"],b,ev,end)
            b["out"]=end
        p["revision"] = v
        p["trim_edit"] = w.digest(ev)
        check_scope(host, job, old, cat, p, row)
        w.validate(p,private/"sources",require_editorial=cat["mode"]=="private-owner")
        target=private/"plans"/(v+".json");h=w.digest(p)
        w.need(v not in cat["versions"] or cat["versions"][v]==h,"target version already catalogued")
        w.need(not target.exists() or w.read(target)==p,"target plan already exists")
        # Store immutable candidate file before catalog pin. An interrupted identical event can resume.
        if not target.exists():d.atomic(target,p)
        cat["versions"][v]=h;d.atomic(host/"catalog"/(job+".json"),cat)
        receipt=packet(ev,eid,p);d.atomic(store,receipt);return receipt
def packet(ev,eid,p):
    return dict(work_id=ev["work_id"],version=ev["target_version"],event_id=eid,event_sha256=w.digest(ev),plan_sha256=w.digest(p),base_render_sha256=ev["prior_render_sha256"],concept=ev["concept"],trim_tail_ms=ev.get("trim_tail_ms"),state="staged_needs_selection_and_new_critic",publication_authorized=False)
if __name__=="__main__":
    os.umask(0o077)
    try:
        raw=sys.stdin.read(2049);w.need(len(sys.argv)==2 and len(raw)<=2048,"trusted host and small event reference required");print(json.dumps(trim(sys.argv[1],json.loads(raw))))
    except (ValueError,KeyError,OSError,StopIteration) as e:sys.exit("HELD: "+str(e))
