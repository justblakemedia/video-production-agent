"""Run two independent private jobs through the real stdin CLI; no live accounts or external platforms."""
from pathlib import Path
import copy,json,os,shutil,subprocess,sys,tempfile,unittest
import fixture, cut_engine as w
HERE=Path(__file__).resolve().parent

class CloudFlow(unittest.TestCase):
    def test_two_jobs(self):
        with tempfile.TemporaryDirectory() as td:
            host=Path(td);(host/"catalog").mkdir();(host/"trusted-events").mkdir();(host/"jobs").mkdir()
            bundle=host/"fixture-source";p=fixture.make(bundle)
            def call(op,good=True,**fields):
                req=dict(op=op,**fields)
                r=subprocess.run([sys.executable,str(HERE/"dispatch.py"),str(host)],input=json.dumps(req),text=True,capture_output=True)
                if good:self.assertEqual(r.returncode,0,r.stderr);return json.loads(r.stdout)
                self.assertNotEqual(r.returncode,0);return r.stderr
            self.assertEqual(call("status")["counts"]["delivered"],0)
            for job in ["sample-a","sample-b"]:
                private=host/"jobs"/job;private.mkdir(mode=0o700);shutil.copytree(bundle,private/"sources");(private/"plans").mkdir()
                orig=copy.deepcopy(p);orig["revision"]=job+" initial";revision=copy.deepcopy(orig);revision["revision"]=job+" trim scene 2";revision["concepts"][0]["cuts"][1]["out"]=1.7
                versions={"a":orig,"b":revision}
                w.save(host/"catalog"/(job+".json"),dict(client_id="north",mode="synthetic",versions={v:w.digest(q) for v,q in versions.items()}))
                before=None
                for v,q in versions.items():
                    w.save(private/"plans"/(v+".json"),q);arg=dict(work_id=job,version=v)
                    pr=call("prepare",**arg);self.assertEqual(len(pr["choices"]),3);self.assertEqual(pr,call("prepare",**arg))
                    self.assertIn("unexpected",call("select",False,event_id="wrong",actor="operator-north",**arg))
                    self.assertIn("unavailable",call("select",False,event_id="unknown",**arg))
                    def event(op,extra):
                        ident=job+"-"+v+"-"+op
                        e=dict(op=op,**arg,plan_sha256=w.digest(q),**extra);w.save(host/"trusted-events"/(ident+".json"),e)
                        return dict(**arg,event_id=ident)
                    selection=dict(actor="fixture-reviewer",decision="select-for-private-draft",source_reference="synthetic host acceptance selection; not the owner",concept="place-first",plan_sha256=w.digest(q))
                    op="select" if v=="a" else "revise"
                    info=dict(selection=selection)
                    if before:info=dict(selection=selection,prior_version="a",prior_render_sha256=before)
                    req=event(op,info);result=call(op,**req);self.assertEqual(result,call(op,**req));digest=result["render_sha256"]
                    if v=="b":self.assertNotEqual(before,digest)
                    ra=event("review",dict(render_sha256=digest,role="independent-critic",verdict="pass-private-review",evidence=["synthetic test assertion only, not a human review"]))
                    da=event("deliver",dict(render_sha256=digest,role="private-owner",destination="owner-private-review"))
                    self.assertIn("not authorized",call("deliver",False,**da));call("review",**ra);self.assertEqual(call("deliver",**da),call("deliver",**da))
                    self.assertEqual(w.sha(private/"delivery"/(digest+".mp4")),digest)
                    before=digest
            self.assertEqual(call("status"),{"schema":3,"publication_authorized":False,"counts":{"awaiting_selection":0,"awaiting_critic":0,"needs_changes":0,"rights_hold":0,"reviewed":0,"delivered":0,"unresolved_current":0}})
            # Same protected catalog, unexpected retrospective promotion never authorizes anything.
            catalog=host/"catalog"/"sample-b.json";original=w.read(catalog);tampered=dict(original,mode="private-owner");w.save(catalog,tampered)
            self.assertIn("drift",call("status",False));self.assertIn("drift",call("prepare",False,work_id="sample-b",version="a"))
            self.assertIn("drift",call("deliver",False,work_id="sample-b",version="b",event_id="sample-b-b-deliver"));w.save(catalog,original)
            self.assertEqual(call("prepare",work_id="sample-b",version="a")["mode"],"synthetic")
            self.assertIn("unknown",call("publish",False,work_id="sample-b",version="b"))
            # A misconfigured fresh job must not install a fixture in the production review lane.
            private=host/"jobs"/"misrouted";private.mkdir(mode=0o700);(private/"plans").mkdir()
            w.save(private/"plans"/"a.json",orig)
            w.save(host/"catalog"/"misrouted.json",dict(client_id="north",mode="private-owner",versions={"a":w.digest(orig)}))
            self.assertIn("fixture/catalog mode drift",call("prepare",False,work_id="misrouted",version="a"))
            self.assertEqual(call("status")["counts"]["awaiting_selection"],0)
if __name__=="__main__":unittest.main()
