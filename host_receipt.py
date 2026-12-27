"""Record a separately observed host run. Never accept claims from stdin or issue decisions."""
import copy
import fcntl
import json
import os
import sys

sys.dont_write_bytecode = True
import benchmark
import cut_engine as w
import dispatch as d
import drive_batch
import host_route as route
import producer_packet
import research
import review_state as review
import workspace as ws

PLAYBACK = {"continuous_sound_on","muted_opening","phone_size","decoded_full_export"}


def bind_run(event, packet, output):
    role = event["role"]
    fields = {"op","operator","work_id","version","role","principal","run_id","trace_id",
              "isolated_context","route_sha256","artifact_sha256","output_sha256",
              "skill_reads","context_reads"}
    if role == "critic":
        fields.add("playback")
    w.need(set(event)==fields and event["op"]=="attest-run" and event["operator"]==ws.OPERATOR
           and event["isolated_context"] is True and role in {"research","editor","critic"}
           and event["route_sha256"]==w.digest(packet) and event["output_sha256"]==w.digest(output)
           and event["skill_reads"]=={k:v["blob"] for k,v in packet["role_packets"][role].items()}
           and event["context_reads"]=={k:v["sha256"] for k,v in packet["inputs"].items()},
           "missing isolated host observation or changed route, reads or output")
    return {k:w.key(event[k]) for k in ("principal","run_id","trace_id")}


def research_result(host, catalog, packet, docs, event, output, trace):
    ver = packet["version"]
    ref = event["run_id"]
    refs = catalog.setdefault("research_runs",{}).setdefault(ver,[])
    if ref not in refs:
        refs.append(ref)
    w.need(1<=len(refs)<=3 and refs[-1]==ref and len(set(refs))==len(refs),
           "research chain complete or out of order")
    previous = None
    if len(refs)>1:
        prior = route.load_record(host/"trusted-runs",refs[-2])
        previous = w.digest(prior)
        old = route.load_record(host/"runner-traces",prior["trace_id"])
        w.need(prior["trace_sha256"]==w.digest(old) and old["research_checks"]["decision"]=="revise"
               and prior["artifact_sha256"]!=packet["research_sha256"], "new corrected brief required")
    w.need(event["artifact_sha256"]==packet["research_sha256"]
           and event["principal"]!=docs["brief"]["strategy"]["author"]
           and output.get("work_id")==packet["work_id"] and output.get("version")==ver
           and output.get("resolves")==previous and output.get("decision") in {"pass","revise"},
           "research author, brief or predecessor mismatch")
    if output["decision"]=="revise":
        w.need(len(refs)<3 and review.text(output.get("correction"),240),"bounded research correction required")
        trace.update(route_snapshot=packet,brief_snapshot=research.build(packet,docs,host=host))
    else:
        w.need(output.get("dimensions")==dict.fromkeys(
            ("source","goal","scope","voice","limitations"),"PASS"), "incomplete research check")
    trace["research_checks"] = output


def editorial_result(host, private, catalog, packet, docs, event, output, trace, identity):
    v = packet["version"]
    job = packet["work_id"]
    brief = route.research_gate(host,catalog,packet,docs)
    route.distinct_reviewer(brief,identity)
    editor = event["role"]=="editor"
    plan = output if editor else d.record(private/"plans",v)
    pin = w.digest(plan)
    route.match_plan(plan,packet,docs)
    w.need(plan.get("fixture") is not True and all(
        docs["shoot"]["files"].get(s["id"])==s["file"] for s in plan["sources"]),
        "plan outside authorized shoot")
    producer_packet.inventory(private,packet,docs)
    w.validate(plan,private/"sources",require_editorial=True)
    ref = event["run_id"]
    if editor:
        w.need(pin==event["artifact_sha256"] and catalog["versions"].setdefault(v,pin)==pin
               and catalog.setdefault("editor_runs",{}).setdefault(v,ref)==ref,
               "editor or plan changed. Use a new version")
        return
    rows = host/"state"/job
    w.need(review.active(rows,catalog)==v,"critic needs the current version")
    row = d.record(rows,v)
    sha = row["render_sha256"]
    w.need(row["state"]=="awaiting_critic" and event["artifact_sha256"]==sha
           and row["plan_sha256"]==pin,"critic must assess the exact pending export")
    author = route.runtime_receipt(host,catalog["editor_runs"][v],"editor",packet,pin)
    w.need(row["routing"]==dict(editor=author,research=brief,packet_sha256=w.digest(packet))
           and all(author[k]!=identity[k] for k in identity),"independent critic and current route required")
    folder = d.verify_render_receipt(private,row)
    w.historical_export(folder,sha)
    duration = round(w.inspect(folder/"draft.mp4")["duration"]*1000)
    playback = event["playback"]
    w.need(set(playback)==PLAYBACK and all(value is True for value in playback.values()),
           "host-observed playback required")
    if set(output)=={"revision_notes"}:
        notes = output["revision_notes"]
        w.need(isinstance(notes,list) and 1<=len(notes)<=8 and all(
            set(n)=={"at_ms","reason"} and type(n["at_ms"]) is int and 0<=n["at_ms"]<duration
            and review.text(n["reason"],240) for n in notes), "timecoded revision notes required")
        trace.update(revision_notes=notes,playback=playback)
    else:
        w.need(set(output)=={"dimensions","creative","verdict","render_sha256"},
               "critic output cannot supply playback observations")
        checks = dict(output,**playback)
        route.pass_checks(checks,sha)
        benchmark.creative(checks["creative"],duration)
        trace["export_checks"] = checks
    w.need(catalog.setdefault("critic_runs",{}).setdefault(v,ref)==ref,
           "critic receipt already assigned")


def record(event_id):
    w.need(not ws.LAB,"private operator workspace required")
    home = ws.bind(ws.HOME)
    event = route.load_record(home/"trusted-events",event_id)
    job, v, run = (w.key(event[k]) for k in ("work_id","version","run_id"))
    w.need(v!="current","use an exact version")
    private = d.root_ok(home/"jobs"/job)
    rows = home/"state"/job
    rows.mkdir(mode=0o700,parents=True,exist_ok=True)
    # Serialize cross-job receipt IDs as well as the per-job catalog and state.
    with (home/"trusted-runs"/".lock").open("a") as registry, (rows/".lock").open("a") as lock:
        fcntl.flock(registry,fcntl.LOCK_EX)
        fcntl.flock(lock,fcntl.LOCK_EX)
        w.need(not (rows/".review-write").exists(),"recover interrupted review first")
        original = route.load_record(home/"catalog",job)
        w.need(original["client_id"]==ws.CLIENT and original["mode"]=="private-owner",
               "private catalog required")
        packet, docs = route.route(home,job,v,original)
        drive_batch.read_current(home,packet,docs)
        output = route.load_record(private/"runner-outputs",run)
        identity = bind_run(event,packet,output)
        catalog = copy.deepcopy(original)
        common = dict(role=event["role"],principal=identity["principal"],run_id=run,
                      route_sha256=event["route_sha256"],artifact_sha256=event["artifact_sha256"],
                      attestation_id=event_id,attestation_sha256=w.digest(event))
        trace = dict(common,issuer="private-host-adapter",skill_reads=event["skill_reads"],
                     context_reads=event["context_reads"])
        if event["role"]=="research":
            research_result(home,catalog,packet,docs,event,output,trace)
        else:
            editorial_result(home,private,catalog,packet,docs,event,output,trace,identity)
        receipt = dict(common,schema=1,trace_id=identity["trace_id"],trace_sha256=w.digest(trace),
                       evidence_kind="host-observed-run",observed_skill_reads=event["skill_reads"],
                       observed_context_reads=event["context_reads"])
        files = [(home/"runner-traces"/(identity["trace_id"]+".json"),trace),
                 (home/"trusted-runs"/(run+".json"),receipt)]
        if event["role"]=="editor":
            files.insert(0,(private/"plans"/(v+".json"),output))
        for path, value in files:
            w.need(not path.exists() or w.digest(w.read(path))==w.digest(value),
                   "immutable receipt, trace or plan conflict")
        w.need(all(len(json.dumps(obj,ensure_ascii=False).encode())<=128*1024
                   for obj in (catalog,trace,receipt)), "host record too large")
        ws.bind(home)
        w.need(route.load_record(home/"catalog",job)==original
               and route.load_record(home/"trusted-events",event_id)==event
               and route.load_record(private/"runner-outputs",run)==output
               and route.route(home,job,v,original)==(packet,docs),"host observations changed")
        drive_batch.read_current(home,packet,docs)
        # Write immutable dependencies first. A retry can finish an interrupted identical write.
        for path,value in files:
            if not path.exists():
                path.parent.mkdir(mode=0o700,exist_ok=True)
                d.atomic(path,value)
        route.runtime_receipt(home,run,event["role"],packet,event["artifact_sha256"])
        if event["role"]=="research" and output["decision"]=="pass":
            route.research_gate(home,catalog,packet,docs)
        if catalog!=original:
            d.atomic(home/"catalog"/(job+".json"),catalog)
        return dict(state="host-attested-not-identity-certified",run_ref=run,
                    receipt_sha256=w.digest(receipt),publication_authorized=False)


if __name__=="__main__":
    os.umask(0o077)
    try:
        w.need(len(sys.argv)==2,"supply one trusted attestation event ID")
        print(json.dumps(record(sys.argv[1])))
    except (OSError,KeyError,ValueError,TypeError,AttributeError,StopIteration) as exc:
        reason = str(exc) if isinstance(exc,ValueError) else "check the host attestation and assigned files"
        print(json.dumps(dict(state="held",reason=reason,publication_authorized=False)))
        sys.exit(1)
