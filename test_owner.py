"""Generated clips, simulated Drive and host identities. No real grants or network services."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone

HERE = Path(__file__).resolve().parent


class Driver:
    def __init__(self, src, files):
        self.src = src
        self.files = files
        self.reads = []
        self.bad = False
        self.corrupt = False
        self.interrupt = None
        self.changed = False

    def observe(self, binding, ids):
        self.assert_ids(ids)
        stamp = datetime.now(timezone.utc).isoformat()
        shared = dict(trashed=False, source_visibility_status="permission_metadata_available",
                      permissions=[dict(type="user", emailAddress="owner@example.test", role="owner")])
        folder = dict(shared, id=binding["raw_folder_id"], mime_type="application/vnd.google-apps.folder",
                      observed_at=stamp)
        event = dict(calendar_id="calendar", i_cal_uid="shoot", status="confirmed",
                     start="2026-01-01T10:00:00Z", end="2026-01-01T11:00:00Z", observed_at=stamp)
        rows = []
        for key, item in self.files.items():
            rows.append(dict(shared, id=key, file_or_folder="file", mime_type="video/mp4",
                         modified_time=event["end"], parent_ids=[folder["id"]],
                         size=(self.src/item["file"]).stat().st_size,
                         sha256_checksum=item["sha256"], can_download=True))
        if self.changed and self.reads:
            rows[0]["trashed"] = True
        if self.bad:
            rows[0]["can_download"] = False
        return event, folder, dict(complete=True, observed_at=stamp, files=rows)

    def assert_ids(self, ids):
        assert set(ids) == set(self.files)

    def chunks(self, key):
        self.reads.append(key)
        data = (self.src/self.files[key]["file"]).read_bytes()
        if self.interrupt:
            self.interrupt()
        yield (b"!" + data[1:]) if self.corrupt else data


def setup_shoot(src, plan, kit=None):
    import workspace as ws, drive_batch as batch, cut_engine as w
    import test_host_route as cases, test_research
    c = cases.Routes("test_plan_alone_does_not_offer_choices")
    c.h = ws.HOME
    c.j = c.h/"jobs/test"
    for folder in ("catalog", "trusted-events", "trusted-runs", "runner-traces", "context/objects",
                   "jobs/test/plans", "jobs/test/route"):
        (c.h/folder).mkdir(parents=True, exist_ok=True)
    c.p = plan
    c.artifacts = {}
    c.create()
    test_research.stage(c)
    c.docs["analytics"]["owner"] = ws.CLIENT
    if kit:
        c.docs["brand"]["brand_kit_sha256"] = kit
        plan["brand_kit_sha256"] = kit
    driver = Driver(src, {"generated-id-"+a["id"]:a for a in plan["sources"]})
    assets, files = {}, {}
    for key, a in driver.files.items():
        aid = batch.asset_id(key)
        assets[aid], files[aid] = a["sha256"], a["file"]
        for b in plan["observations"] + [b for concept in plan["concepts"] for b in concept["cuts"]]:
            if b["asset"] == a["id"]:
                b["asset"] = aid
        a.update(id=aid, client=ws.CLIENT)
    plan["client"] = ws.CLIENT
    c.docs["shoot"].update(assets=assets, files=files, drive_ids={batch.asset_id(k):k for k in driver.files})
    c.docs["rights"].update(expires=int(time.time())+1800, assets={
        k:dict(sha256=v,private_edit=True,uses=["review"]) for k,v in assets.items()})
    binding = dict(schema=1, assignment_id="one-shoot", client=ws.CLIENT, owner_project=ws.PROJECT,
                   calendar_id="calendar", event_uid="shoot", occurrence_start="2026-01-01T10:00:00Z",
                   raw_folder_id="named-folder", audience={"owner@example.test":"owner"},
                   **{k+"_revision":c.docs[k]["revision"] for k in ("brief","brand","rights")})
    evt,folder,listing = driver.observe(binding,driver.files)
    expected = {r["id"]:dict(size=r["size"],sha256=r["sha256_checksum"],modified_time=r["modified_time"])
                for r in listing["files"]}
    sha = batch.digest(batch.snapshot(binding,evt,folder,listing,listing,expected,c.docs))
    job = "desk-"+sha[:28]
    c.docs["shoot"]["drive_batch"] = dict(binding=binding,seal=dict(
        trusted_host_event=True, actor="owner@example.test", assignment_id="one-shoot",
        shoot_completed=True, manifest_digest=sha, at=evt["observed_at"]))
    c.j.rename(c.h/"jobs"/job)
    c.j = c.h/"jobs"/job
    c.job = job
    for key,doc in c.docs.items():
        doc["work_id"] = job
        c.update_doc(key)
    c.idx["assignments"][job] = c.idx["assignments"].pop("test")
    c.save("context/current",c.idx)
    c.sc["job"] = job
    c.save("jobs/"+job+"/route/v1",c.sc)
    c.cat.update(routing={"v1":w.digest(c.sc)}, versions={}, editor_runs={}, research_runs={})
    c.save("catalog/"+job,c.cat)
    return c,driver


def intake(c,driver):
    import drive_batch as batch
    return batch.stage(c.h,c.job,"v1",driver)


def simulated_host(action,src):
    import cut_engine as w
    c,driver=setup_shoot(src,w.read(src/"study.json"))
    driver.bad=True
    try:
        intake(c,driver)
    except ValueError:
        pass
    else:
        raise AssertionError("revoked download")
    assert not driver.reads
    driver.bad=False
    if action=="intake":
        for how in ("corrupt","withdraw"):
            def withdraw():
                c.save("context/current",dict(c.idx,objects={}))
            driver.interrupt=withdraw if how=="withdraw" else None
            driver.corrupt=how=="corrupt"
            driver.reads.clear()
            try:
                intake(c,driver)
            except ValueError:
                pass
            else:
                raise AssertionError(how)
            assert len(driver.reads)==1 and not (c.j/"sources").exists()
            c.save("context/current",c.idx)
        driver.interrupt=None
        driver.reads.clear()
    driver.changed=True
    try:
        intake(c,driver)
    except ValueError:
        pass
    else:
        raise AssertionError("changed during download")
    assert not (c.j/"sources").exists()
    driver.changed=False
    proof=intake(c,driver)
    count=len(driver.reads)
    assert proof==intake(c,driver) and count==len(driver.reads)
    assert proof["job_id"]==c.job and proof["verified_sources"]==3
    assert not proof["publication_authorized"]
    if action=="intake":
        driver.bad=True
        try:
            intake(c,driver)
        except ValueError:
            pass
        else:
            raise AssertionError("provider revoked")
        assert not (c.h/"drive-batches"/(c.job+".json")).exists(),"old permission still authoritative"
    print(c.job,flush=True)
    if action=="review":
        revision(c,"v1")
        for prior,target in (("v1","v2"),("v2","v3")):
            if sys.stdin.readline().strip()!=target:
                return
            revision(c,target,prior)
        sys.stdin.readline()


def run_host(tenant,action,src):
    p=subprocess.run([sys.executable,__file__,action,src,tenant],
                     text=True,capture_output=True,timeout=100)
    if p.returncode:
        raise AssertionError(p.stderr[-1200:])
    return p.stdout.strip()


def study(src):
    import fixture, cut_engine as w, editorial
    p=fixture.make(src)
    p.pop("fixture")
    p.update(usage="review",intent="organic",editorial_version=2,observations=[])
    for a in p["sources"]:
        a["allowed_uses"]=["review"]
    labels=["Four sides","Six spokes","Paper star"]
    for i,concept in enumerate(p["concepts"]):
        concept.update(template="detail-reveal",viewer_question=["How many sides?","How many spokes?",
                       "Where are the points?"][i],creative_tags=["shapes"],limitation="Generated shapes only",
                       pacing_decision="Let the viewer count the edges",channel_strategy="save-for-later",
                       ending="Compare the star with the first study",review_question="Are the edges clear?")
        for j,cut in enumerate(concept["cuts"]):
            name=labels[int(cut["asset"][-1])]
            rid=f"study-{i}-{j}"
            role=editorial.RECIPES["detail-reveal"][j]
            cut.update(observation=rid,beat=role,overlay=name,evidence=name)
            obs=dict(id=rid,asset=cut["asset"],subject="geometry",visible_or_heard=name,roles=[role],
                     review_reference="Generated study",audio_observation="reviewed-ambient-only",
                     **{"in":cut["in"],"out":cut["out"]})
            p["observations"].append(obs)
            if j==1:
                p["observations"].append(dict(obs,id=rid+"-short",out=cut["out"]-1))
    w.save(src/"study.json",p)


class Owner(unittest.TestCase):
    def test_exact_drive_transfer_preflight_recheck_and_replay(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            study(root/"generated")
            run_host("north","intake",root/"generated")


def revision(c,version,prior=None):
    """Simulate the trusted operator and role traces for this generated job only."""
    import workspace as ws, cut_engine as w, dispatch as d, trim_candidate
    job=c.job
    def call(op,**args):
        return d.dispatch(c.h,dict(op=op,work_id=job,version=version,**args))
    if prior:
        old=d.record(c.h/"state"/job,prior)
        decision=d.record(c.j/"owner-requests",prior)
        assert decision["render_sha256"]==old["render_sha256"]
        assert decision["action"]==("trim:1:1000" if version=="v2" else "restore")
        event=dict(op="stage-tail-trim" if version=="v2" else "stage-restore-trim",
                   work_id=job,role="private-editor",prior_version=prior,target_version=version,
                   prior_plan_sha256=old["plan_sha256"],prior_render_sha256=old["render_sha256"],
                   concept="place-first",source_reference="Generated test only",**decision["fields"])
        event.update(operator=ws.OPERATOR, owner_request_sha256=w.digest(decision))
        c.save("trusted-events/t"+version,event)
        req=dict(op="stage-owner-request",work_id=job,version=prior,event_id="t"+version)
        assert d.dispatch(c.h,req)==d.dispatch(c.h,req)
        c.p=d.record(c.j/"plans",version)
        c.cat=d.record(c.h/"catalog",job)
        c.sc["version"]=version
        c.save("jobs/"+job+"/route/"+version,c.sc)
        c.cat["routing"][version]=w.digest(c.sc)
        c.save("catalog/"+job,c.cat)
    packet=call("route")
    rid="qc-"+version
    c.receipt(packet,"research",packet["research_sha256"],rid,"sim-research","run-"+rid)
    trace=d.record(c.h/"runner-traces","tr-"+rid)
    trace["research_checks"]=dict(work_id=job,version=version,decision="pass",
        dimensions=dict.fromkeys(("source","goal","scope","voice","limitations"),"PASS"))
    c.save("runner-traces/tr-"+rid,trace)
    run=d.record(c.h/"trusted-runs",rid)
    c.save("trusted-runs/"+rid,dict(run,trace_sha256=w.digest(trace)))
    c.cat["research_runs"][version]=[rid]
    c.save("catalog/"+job,c.cat)
    if not prior:
        assert call("inspect-drive-sources")["stills"]==9
    c.p["research_sha256"]=packet["research_sha256"]
    pin=w.digest(c.p)
    c.save("jobs/"+job+"/plans/"+version,c.p)
    c.cat["versions"][version]=pin
    c.cat["editor_runs"][version]="editor-"+version
    c.receipt(packet,"editor",pin,"editor-"+version,"sim-editor","edit-"+version)
    c.save("catalog/"+job,c.cat)
    assert len(call("prepare")["choices"])==3
    select=dict(actor=ws.OPERATOR,plan_sha256=pin,concept="place-first",decision="select-for-private-draft",
                source_reference="Synthetic host. No live owner.")
    op="revise" if prior else "select"
    event=dict(work_id=job,op=op,version=version,plan_sha256=pin,selection=select)
    if prior:
        event.update(prior_version=prior,prior_render_sha256=old["render_sha256"])
    c.save("trusted-events/"+version,event)
    result=call(op,event_id=version)
    assert result==call(op,event_id=version)
    row=d.record(c.h/"state"/job,version)
    exports=d.record(c.h,"owner-access")["exports"] if prior else []
    exports.append(dict(version=version,selection_event=version,render_sha256=row["render_sha256"],
                        receipt_sha256=row["render_receipt_sha256"]))
    d.atomic(c.h/"owner-access.json",dict(tenant=ws.CLIENT,project=ws.PROJECT,operator=ws.OPERATOR,
             work_id=job,decision="local-review-only",expires=int(time.time())+900,exports=exports))
    print(version,flush=True)


def start_operator(src,tenant="north", *, solo=False):
    return subprocess.Popen([sys.executable,__file__,"review",src,tenant,
                             *(["solo-operator"] if solo else [])],stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE,text=True)


def launch(home):
    p=subprocess.Popen([sys.executable,HERE/"owner_review.py"],env=dict(os.environ,CUTDESK_HOME=str(home)),
                       stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    url=p.stdout.readline().strip()
    if not url.startswith("http://127.0.0.1:"):
        p.terminate()
        raise AssertionError(p.communicate()[1][-1300:])
    return p,url


def stop(p):
    if p.poll() is not None:
        return
    p.terminate()
    p.communicate(timeout=10)


def request(url,path,cookie="",body=None,byte_range=None,foreign=False):
    origin=url.split("/cut-desk/")[0]
    conn=http.client.HTTPConnection(origin.split("//")[1],timeout=12)
    headers={"Origin":"https://other.invalid" if foreign else origin,"X-Desk":"1","Cookie":cookie,
             "Content-Type":"application/json"}
    if byte_range:
        headers["Range"]=byte_range
    if isinstance(body,dict):
        body=json.dumps(body)
    elif body:
        headers["Content-Type"]="application/x-www-form-urlencoded"
    conn.request("GET" if body is None else "POST","/cut-desk/"+path,body,headers)
    resp=conn.getresponse()
    data=resp.read()
    assert "no-store" in resp.getheader("Cache-Control")
    conn.close()
    return resp,data


def login(url,home):
    form="code="+(home/"unlock").read_text().strip()
    assert request(url,"login",body=form,foreign=True)[0].status==403
    resp,_=request(url,"login",body=form)
    assert resp.status==303
    assert request(url,"login",body=form)[0].status==403
    return resp.getheader("Set-Cookie").split(";")[0]


class Review(unittest.TestCase):
    def test_owner_request_requires_separate_event_and_exact_grant(self):
        import cut_engine as w
        from test_portable import invoke
        with tempfile.TemporaryDirectory() as temp:
            src = Path(temp)/"generated"
            study(src)
            host = start_operator(src, solo=True)
            self.addCleanup(stop,host)
            job = host.stdout.readline().strip()
            home = src.parent/"north"
            self.assertEqual(host.stdout.readline().strip(),"v1")
            prior = home/"state"/job/"v1.json"
            original = prior.read_bytes()
            for version, target, action in (("v1","v2","trim:1:1000"), ("v2","v3","restore"),
                                             ("v3","v4","revise")):
                app,url = launch(home)
                try:
                    cookie = login(url,home)
                    data = json.loads(request(url,"state",cookie)[1])
                    parent = data["jobs"][-1]["id"]
                    status, body = request(url,"submit",cookie,dict(parent=parent,action=action))
                    self.assertEqual(status.status,202)
                finally:
                    stop(app)
                def stage():
                    return invoke(home,home,"stage-owner-request",work_id=job,version=version,event_id="t"+target)
                self.assertNotEqual(stage().returncode,0)
                row = w.read(home/"state"/job/(version+".json"))
                decision = w.read(home/"jobs"/job/"owner-requests"/(version+".json"))
                self.assertEqual(w.digest(decision),json.loads(body)["id"])
                path = home/"trusted-events"/("t"+target+".json")
                event = dict(work_id=job,operator="operator-north",prior_version=version,target_version=target,
                             concept=decision["concept"],prior_render_sha256=row["render_sha256"],
                             prior_plan_sha256=row["plan_sha256"],role="private-editor",
                             source_reference="Synthetic operator review",owner_request_sha256="0"*64,
                             **decision["fields"])
                event["op"] = {"v2":"stage-tail-trim","v3":"stage-restore-trim",
                               "v4":"stage-revision-proposal"}[target]
                w.save(path,event)
                self.assertNotEqual(stage().returncode,0)
                self.assertFalse((home/"jobs"/job/"plans"/(target+".json")).exists())
                if target=="v4":
                    path.unlink()
                    cmd = [sys.executable, HERE/"owner_approve.py", "--confirm-owner-decision",
                           "approve-owner-request", "t"+target, row["render_sha256"], job, version,
                           w.digest(decision), target, "--revision-brief", "Review the opening shot."]
                    approved = subprocess.run(cmd, env=dict(os.environ, CUTDESK_HOME=str(home)),
                                              capture_output=True, text=True)
                    self.assertEqual(approved.returncode, 0, approved.stderr)
                    self.assertFalse(json.loads(approved.stdout)["publication_authorized"])
                    self.assertEqual(w.read(path)["origin"], "solo-owner-chat")
                    grant = home/"owner-access.json"
                    valid = w.read(grant)
                    w.save(grant,dict(valid,expires=1))
                    self.assertNotEqual(stage().returncode,0)
                    w.save(grant,valid)
                    result=stage()
                    self.assertEqual(result.returncode,0,result.stderr)
                    self.assertEqual(json.loads(result.stdout)["state"],"proposal_needs_editor")
                    self.assertFalse((home/"state"/job/"v4.json").exists())
                    self.assertFalse((home/"jobs"/job/"plans/v4.json").exists())
                else:
                    host.stdin.write(target+"\n")
                    host.stdin.flush()
                    self.assertEqual(host.stdout.readline().strip(),target)
                self.assertEqual(prior.read_bytes(),original)

    def test_owner_playback_isolation_ranges_and_withdrawal(self):
        with tempfile.TemporaryDirectory() as temp:
            src=Path(temp)/"generated"
            study(src)
            runs=[]
            for tenant in ("north","south"):
                op=start_operator(src,tenant)
                self.addCleanup(stop,op)
                job=op.stdout.readline().strip()
                self.assertTrue(job.startswith("desk-"))
                self.assertEqual(op.stdout.readline().strip(),"v1")
                home=src.parent/tenant
                grant=home/"owner-access.json"
                raw=grant.read_bytes()
                grant.write_text(json.dumps(dict(json.loads(raw),operator="other")))
                self.assertNotEqual(subprocess.run([sys.executable,HERE/"owner_review.py"],
                    env=dict(os.environ,CUTDESK_HOME=str(home)),capture_output=True,timeout=10).returncode,0)
                grant.write_bytes(raw)
                app,url=launch(home)
                self.addCleanup(stop,app)
                cookie=login(url,home)
                resp,data=request(url,"state",cookie)
                self.assertEqual(resp.status,200)
                item=json.loads(data)["jobs"][0]
                name="reference/"+item["id"]
                paths=["state",name+".mp4",name+"-poster.webp",name+"-strip.webp",name+"-wave.json"]
                for path in paths:
                    self.assertEqual(request(url,path)[0].status,403)
                    self.assertEqual(request(url,path,cookie)[0].status,200)
                resp,video=request(url,paths[1],cookie)
                self.assertEqual(hashlib.sha256(video).hexdigest(),item["spec"]["sha256"])
                for header,lo,hi in [("bytes=1-88",1,89),("bytes=-100",len(video)-100,len(video)),
                                     ("bytes=90-",90,len(video))]:
                    r,b=request(url,paths[1],cookie,byte_range=header)
                    self.assertEqual((r.status,b),(206,video[lo:hi]))
                    self.assertEqual(r.getheader("Content-Range"),f"bytes {lo}-{hi-1}/{len(video)}")
                for header in ("bytes=0-1,4-7","bytes=-0","bytes=99999999999-","bytes=9-1"):
                    self.assertEqual(request(url,paths[1],cookie,byte_range=header)[0].status,416)
                self.assertEqual(request(url,"../owner-access.json",cookie)[0].status,404)
                self.assertEqual(request(url,"submit",cookie,dict(parent=item["id"],action="publish"))[0].status,400)
                if runs:
                    other_url,other_cookie,other_paths,*_=runs[0]
                    self.assertEqual(request(url,"state",other_cookie)[0].status,403)
                    self.assertEqual(request(other_url,paths[1],other_cookie)[0].status,404)
                runs.append((url,cookie,paths,home,job,app))
            for url,cookie,paths,home,job,app in runs:
                for first,(file,mutate) in enumerate([
                    (home/"owner-access.json",lambda g:g.update(expires=1)),
                    (home/"drive-batches"/(job+".json"),lambda g:g["after"]["files"][0].update(can_download=False)),
                    (home/"context/current.json",lambda g:g["objects"].pop("rights")),
                    (home/"state"/job/"v1.json",lambda g:g.update(state="rights_hold"))],1):
                    self.assertEqual(request(url,"state",cookie)[0].status,200)
                    raw=file.read_bytes()
                    value=json.loads(raw)
                    mutate(value)
                    file.write_text(json.dumps(value))
                    paths=paths[first:]+paths[:first]
                    for path in paths:
                        self.assertEqual(request(url,path,cookie)[0].status,403)
                    stop(app)
                    file.write_bytes(raw)
                    app,url=launch(home)
                    self.addCleanup(stop,app)
                    cookie=login(url,home)
                    item=json.loads(request(url,"state",cookie)[1])["jobs"][0]
                    name="reference/"+item["id"]
                    paths=["state",name+".mp4",name+"-poster.webp",name+"-strip.webp",name+"-wave.json"]
                (home/"owner-access.json").unlink()
                self.assertEqual(request(url,"state",cookie)[0].status,403)


if __name__=="__main__":
    os.umask(0o077)
    from test_portable import profile
    src=Path(sys.argv[2])
    # Only create a fresh disposable profile under the generated lab.
    lab=Path(os.environ["CUTDESK_HOME"])
    if not (__debug__ and json.loads((lab/"profile.json").read_text())["mode"]=="lab"
            and src.resolve()==src and src.is_relative_to(lab) and src.parent.is_relative_to(lab)
            and sys.argv[3] in ("north","south")):
        raise SystemExit("generated lab required")
    home=profile(src.parent,sys.argv[3])
    if sys.argv[4:] == ["solo-operator"]:
        path = home/"profile.json"
        path.write_text(json.dumps(dict(json.loads(path.read_text()), mode="solo-operator")))
    os.environ["CUTDESK_HOME"]=str(home)
    simulated_host(sys.argv[1],src)
