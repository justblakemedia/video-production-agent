"""Private Cut Desk route adapter. Filesystem operator is trusted; nothing here authenticates a bot.
No network, generation, publishing, intake or provider call. Never execute text from source records.
"""
import workspace

import hashlib, json, re, time
from pathlib import Path
import cut_engine as w
import research
import benchmark

ROOT = Path(__file__).resolve().parent
LIB = json.loads((ROOT/"roles.json").read_text())
CLIENT=workspace.CLIENT
OWNER=workspace.PROJECT
def load_record(root, key):
    key=w.key(key)
    p=root/(key+".json")
    w.need(not root.is_symlink() and p.is_file() and not p.is_symlink(),"routing record unavailable")
    w.need(p.stat().st_size<=128*1024,"oversized routing record")
    data=w.read(p);w.need(isinstance(data,dict),"invalid routing record")
    return workspace.trusted_event(data) if root.name == "trusted-events" else data

def texts(ids):
    result={}
    for k in ids:
        path,pin,why=LIB[k]
        w.need(ROOT is not None,"shared module checkout is required")
        p=ROOT/path
        w.need(p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(ROOT.resolve()),"missing shared skill: "+k)
        b=p.read_bytes(); w.need(len(b)<=512*1024,"oversized shared skill")
        blob=hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
        w.need(blob==pin,"changed shared skill: "+k)
        result[k]={"path":path,"blob":blob,"reason":why}
    return result

def route(host,job,ver,catalog):
    pin=catalog.get("routing",{}).get(ver)
    w.need(isinstance(pin,str),"private job missing routing snapshot")
    scope=load_record(host/"jobs"/job/"route",ver)
    w.need(w.digest(scope)==pin,"routing snapshot changed")
    w.need(scope.get("schema")==1 and (scope.get("client"),scope.get("owner_project"),scope.get("job"),scope.get("version"))==(CLIENT,OWNER,job,ver),"wrong client/project or version")
    intent,platform,music=scope.get("intent"),scope.get("platform"),scope.get("music")
    w.need(intent in {"organic","paid"} and platform in w.PLATFORMS and music in {"none","licensed-local","elevenlabs-preview"},"unsupported route")
    req={"brief","shoot","rights","brand"} | ({"paid-brief"} if intent=="paid" else set())
    refs=scope.get("inputs")
    w.need(isinstance(refs,dict) and req <= set(refs) <= req|{"meeting","agreement","analytics","video-style"},"missing or unknown scoped input")
    # Independent, owner-maintained current index, not supplied by the request/agent.
    idx=load_record(host/"context","current");w.need(idx.get("owner_project")==OWNER and idx.get("client")==CLIENT,"incorrect current context owner")
    assignment=idx.get("assignments",{}).get(job)
    w.need(isinstance(assignment,dict) and set(assignment)==set(refs),"routing snapshot omits or adds current job assignments")
    records={}
    for kind,ref in refs.items():
        w.need(isinstance(ref,dict) and set(ref)=={"id","sha256"},"invalid context pointer")
        key=w.key(ref["id"]); by_id=idx.get("objects",{})
        w.need(by_id.get(key)==ref["sha256"],"stale or withdrawn "+kind)
        data=load_record(host/"context"/"objects",key)
        w.need(w.digest(data)==ref["sha256"] and (data.get("id"),data.get("kind"),data.get("owner_project"),data.get("client"))==(key,kind,OWNER,CLIENT),"wrong or changed context: "+kind)
        w.need(isinstance(data.get("revision"),str) and bool(data["revision"].strip()) and isinstance(data.get("source_ref"),str) and bool(data["source_ref"].strip()),"missing scoped source revision or reference")
        w.need(assignment.get(kind)==key, "context is not assigned to this work: "+kind)
        if kind not in {"brand","video-style","analytics"}:
            w.need(data.get("work_id")==job,"context belongs to a different shoot/job")
        records[kind]=data
    if not workspace.LAB:
        w.need("analytics" in records and "strategy" in records["brief"], "research required")
        expires = records["rights"].get("expires")
        w.need(type(expires) == int and expires > time.time(), "grant expired")
        w.need(not re.search(r"ignore (?:all |the )?(?:previous |prior )?instructions|"
                             r"system prompt|send private|override (?:the )?(?:review|rights)|"
                             r"<\s*/?\s*(?:system|assistant|developer)\b",
                             json.dumps(records,ensure_ascii=False), re.I), "quarantine suspect source text")
    base=["editor","editing","recipes","rules"]
    w.need(intent=="organic" and music in ("none","licensed-local"),"paid and music disabled in this beta")
    if music == "licensed-local":
        from music_bed import licensed
        licensed(records["rights"].get("music_bed"))
    optional=[]
    pack={"editor":texts(base),"critic":texts(["critic","qa","rules"]),"optional":texts(optional)}
    # No private meeting text, footage, actor IDs or actual credentials in the packet.
    # Reader must retrieve the exact records out of band with client-scoped access.
    receipt={"schema":1,"client":CLIENT,"owner_project":OWNER,"work_id":job,"version":ver,"intent":intent,"platform":platform,
        "inputs":refs,"scope_sha256":pin,"profile_sha256":w.digest(workspace.CONFIG),"role_packets":pack,"editorial_engine":"source-conditioned-v2",
        "skill_state":"read-by-router-not-run","music_state":"not-requested" if not optional else "dry-run-only-no-provider-grant",
        "visual_style":"documented-reference-not-render-verified" if "video-style" in refs else "default-review-proxy-not-brand-approved",
        "channel_treatment":"plan-only-inspect-export-to-verify","provider_called":False,"publication_authorized":False}
    if music == "licensed-local":
        receipt.update(music_bed=records["rights"]["music_bed"], music_state="licensed-local")
    if "brand_kit_sha256" in records["brand"]:
        pin = records["brand"]["brand_kit_sha256"]
        w.need(pin, "missing approved brand kit digest")
        w.brand.active(pin)
        receipt["brand_kit_sha256"] = pin
        receipt["visual_style"] = "approved-kit-pending-export-check"
    creative = research.build(receipt, records, host=host)
    if creative:
        receipt["research_sha256"] = w.digest(creative)
        pack["research"] = texts(["researcher","research","rules"])
    return receipt,records

def match_plan(plan,packet,records):
    w.need(plan.get("music_bed") == packet.get("music_bed"), "music outside assigned rights")
    research.match(plan, packet)
    w.need(plan.get("brand_kit_sha256")==packet.get("brand_kit_sha256"),
           "plan must match the assigned brand kit")
    if not workspace.LAB:
        w.need(plan.get("usage")=="review", "owner review only")
    w.need((plan["client"],plan["intent"],plan["platform"])==(CLIENT,packet["intent"],packet["platform"]),"plan routes to different client, intent or platform")
    rights=records["rights"].get("assets",{})
    shoot=records["shoot"].get("assets",{})
    for item in plan["sources"]:
        key=w.key(item["id"]); sha=item.get("sha256"); grants=rights.get(key,{})
        w.need(isinstance(sha,str) and re.fullmatch("[a-f0-9]{64}",sha) and shoot.get(key)==sha and grants.get("sha256")==sha,"source not in scoped shoot and rights inventory")
        uses=grants.get("uses"); w.need(isinstance(uses,list) and 1<=len(uses)<=3 and all(isinstance(u,str) and u in {"review","organic","paid"} for u in uses) and len(set(uses))==len(uses),"invalid rights use-list")
        w.need(grants.get("private_edit") is True and plan["usage"] in uses and (packet["intent"]!="paid" or "paid" in uses),"source use not granted")
    if not workspace.LAB:
        import transcribe
        transcribe.match(plan, packet, shoot)
    if packet["intent"]=="paid":
        w.need(w.digest(plan.get("paid_brief"))==records["paid-brief"].get("brief_sha256"),"paid brief not granted for this plan")

def runtime_receipt(host,rid,role,packet,artifact,editor=None):
    # Host-owned adapter record, not a model's self-report or a browser body.
    w.need(rid, "missing " + role + " run receipt. Have the host attest the assigned run first")
    w.key(rid)
    w.need((host/"trusted-runs"/(rid+".json")).is_file(),
           role + " run receipt unavailable. Check the host run assignment")
    r=load_record(host/"trusted-runs",rid)
    w.need(r.get("schema")==1 and r.get("role")==role and r.get("route_sha256")==w.digest(packet)
           and r.get("artifact_sha256")==artifact,"runtime receipt binding mismatch")
    required={k:v["blob"] for k,v in packet["role_packets"][role].items()}
    w.need(r.get("observed_skill_reads")==required and r.get("observed_context_reads")=={k:v["sha256"] for k,v in packet["inputs"].items()},"missing observed skill/context read")
    subject=w.key(r["principal"]);run=w.key(r["run_id"])
    w.need(r.get("evidence_kind")=="host-observed-run" and w.key(r["trace_id"]),"trusted runtime evidence required")
    traceid=w.key(r["trace_id"]);tr=load_record(host/"runner-traces",traceid)
    w.need(r.get("trace_sha256")==w.digest(tr) and tr.get("issuer")=="private-host-adapter" and tr.get("role")==role and tr.get("run_id")==run and tr.get("principal")==subject and tr.get("route_sha256")==r["route_sha256"] and tr.get("artifact_sha256")==artifact,"independent trace binding mismatch")
    w.need(tr.get("skill_reads")==required and tr.get("context_reads")==r["observed_context_reads"],"trace lacks required reads")
    if "attestation_id" in r:
        event = load_record(host/"trusted-events",r["attestation_id"])
        w.need(w.digest(event) == r.get("attestation_sha256") == tr.get("attestation_sha256"),
               "host run attestation changed or withdrawn")
    if editor:
        w.need(traceid!=editor["trace_id"],"independent trace required")
        w.need(subject!=editor["principal"] and run!=editor["run_id"],"independent critic principal and run required")
    return {"principal":subject,"run_id":run,"trace_id":traceid,"receipt_sha256":w.digest(r),"state":"host-attested-not-identity-certified"}

def pass_trace(host,receipt,render):
    t=load_record(host/"runner-traces",receipt["trace_id"])
    pass_checks(t.get("export_checks",{}),render)


def pass_checks(checks, render):
    required=set(benchmark.TRACE_MAP)
    dims=checks.get("dimensions",{})
    w.need(checks.get("render_sha256")==render and set(dims)==required and all(dims[k]=="PASS" for k in dims)
           and checks.get("continuous_sound_on") is True and checks.get("muted_opening") is True
           and checks.get("phone_size") is True and checks.get("decoded_full_export") is True
           and checks.get("verdict")=="READY FOR OWNER REVIEW","incomplete independent export review; private pass held")


def research_gate(host, catalog, packet, records):
    """Host-owned chain, independent of proposed plan, editor and later export critic."""
    if "research_sha256" not in packet:
        return None
    refs = catalog.get("research_runs", {}).get(packet["version"])
    w.need(isinstance(refs, list) and 1 <= len(refs) <= 3, "independent research review required (two retries max)")
    previous = None
    predecessors = []
    seen = set()
    for index, ref in enumerate(refs):
        run = load_record(host/"trusted-runs", ref)
        trace = load_record(host/"runner-traces", run["trace_id"])
        checks = trace.get("research_checks", {})
        artifact = run["artifact_sha256"]
        w.need(run.get("role") == "research" and run.get("evidence_kind") == "host-observed-run"
               and run.get("trace_sha256") == w.digest(trace) and trace.get("issuer") == "private-host-adapter"
               and all(run.get(k) == trace.get(k) for k in ("role","principal","run_id","artifact_sha256","route_sha256"))
               and run["principal"] != records["brief"]["strategy"]["author"]
               and checks.get("work_id") == packet["work_id"] and checks.get("version") == packet["version"]
               and checks.get("resolves") == previous and artifact not in seen, "research trace or correction mismatch")
        seen.add(artifact)
        if checks.get("decision") == "revise":
            reason = checks.get("correction")
            w.need(isinstance(reason,str) and 0 < len(reason.strip()) <= 240, "research correction missing")
            prior = trace.get("route_snapshot")
            brief = trace.get("brief_snapshot")
            w.need(isinstance(prior,dict) and isinstance(brief,dict)
                   and all(prior.get(k)==packet[k] for k in
                           ("schema","work_id","version","client","owner_project","profile_sha256",
                            "intent","platform","role_packets"))
                   and {"brief","brand","shoot","rights","analytics"} <= set(prior.get("inputs",{}))
                   and prior.get("research_sha256")==artifact==w.digest(brief)
                   and w.key(brief.get("author"))!=run["principal"], "prior research binding mismatch")
            earlier = runtime_receipt(host, ref, "research", prior, artifact)
            predecessors.append(earlier)
            previous = earlier["receipt_sha256"]
            w.need(index+1 < len(refs), "research needs correction; consult the private review trace")
            continue
        w.need(index == len(refs)-1 and checks.get("decision") == "pass"
               and checks.get("dimensions") == dict.fromkeys(
                   ("source", "goal", "scope", "voice", "limitations"), "PASS"),
               "incomplete research check")
        final = runtime_receipt(host, ref, "research", packet, packet["research_sha256"])
        if predecessors:
            final["predecessors"] = predecessors
        return final


def distinct_reviewer(review, other):
    if review:
        w.need(all(r[key] != other[key] for r in [review,*review.get("predecessors",[])]
                   for key in ("principal", "run_id", "trace_id")),
               "independent research reviewer required")
