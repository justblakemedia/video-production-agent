"""Synthetic-only private review/feedback lifecycle, legacy pointer and aggregate regression."""
from pathlib import Path
import copy,json,tempfile,unittest
from unittest.mock import patch
import dispatch as d, fixture,cut_engine as w, review_state as rv
class ReviewFlow(unittest.TestCase):
 def test_hold_revise_exact_export(self):
  with tempfile.TemporaryDirectory() as td:
   host=Path(td);job="paper-demo";priv=host/"jobs"/job;priv.mkdir(parents=True,mode=0o700);src=priv/"sources"
   plan=fixture.make(src);(priv/"plans").mkdir();(host/"catalog").mkdir();(host/"trusted-events").mkdir()
   plans={}
   for i in range(1,4):
    name=f"v{i}";p=copy.deepcopy(plan);p["revision"]=name;p["concepts"][0]["cuts"][1]["out"]=3.2-i*.25;plans[name]=p;w.save(priv/"plans"/(name+".json"),p)
   w.save(host/"catalog"/(job+".json"),dict(client_id="north",mode="synthetic",versions={v:w.digest(p) for v,p in plans.items()}))
   def call(op,v,**kw):return d.dispatch(host,dict(op=op,work_id=job,version=v,**kw))
   def event(op,v,id,**kw):
    req=dict(op=op,work_id=job,version=v,plan_sha256=w.digest(plans[v]),**kw);w.save(host/"trusted-events"/(id+".json"),req)
    return call(op,v,event_id=id)
   def select(v):return dict(actor="fixture-reviewer",decision="select-for-private-draft",source_reference="internal test only",concept="place-first",plan_sha256=w.digest(plans[v]))
   def decide(v,id,sha,dis,**extra):
    args=dict(render_sha256=sha,role="independent-critic",disposition=dis,evidence=["Synthetic phone QA; no human approval"],owner="editor",notes=[{"at_ms":600,"reason":"Shorten the first shape hold."}]);args.update(extra);return event("review",v,id,**args)
   v="v1";call("prepare",v);h1=event("select",v,"choose-one",selection=select(v))["render_sha256"]
   self.assertEqual(call("history",v)["disposition"],"pending");decide(v,"waiting",h1,"pending")
   with self.assertRaisesRegex(ValueError,"exact render"):decide(v,"wrong-render","f"*64,"needs_changes")
   with self.assertRaisesRegex(ValueError,"timecoded"):decide(v,"bad-time",h1,"needs_changes",notes=[{"at_ms":300000,"reason":"Impossible time"}])
   def deliver(v,id,h):return event("deliver",v,id,render_sha256=h,role="private-owner",destination="owner-private-review")
   self.assertEqual(decide(v,"edit-hold",h1,"needs_changes")["state"],"needs_changes")
   self.assertEqual(call("review",v,event_id="edit-hold")["state"],"needs_changes")
   self.assertEqual(len(call("history",v)["decisions"]),2)
   with self.assertRaisesRegex(ValueError,"new version"):decide(v,"skip-change",h1,"pass")
   with self.assertRaisesRegex(ValueError,"not authorized"):deliver(v,"deliver-one",h1)
   call("prepare","v2");self.assertTrue(call("history","v1")["current"]);self.assertFalse(call("history","v2")["current"])
   def revise(v,prev,h,id,res):return event("revise",v,id,prior_version=prev,prior_render_sha256=h,selection=select(v),resolution=res)
   with self.assertRaisesRegex(ValueError,"resolve exact"):revise("v2","v1",h1,"no-remediation",{})
   res={"review_event":"edit-hold","owner":"editor","summary":"Trimmed the hold on the paper shape."}
   h2=revise("v2","v1",h1,"change-two",res)["render_sha256"];self.assertNotEqual(h1,h2)
   self.assertFalse(call("history","v1")["current"]);self.assertTrue(call("history","v2")["current"])
   self.assertEqual(call("history","v2")["predecessor"]["resolution"],res)
   with self.assertRaisesRegex(ValueError,"not the current"):decide("v1","obsolete",h1,"pass")
   decide("v2","approved",h2,"pass");self.assertEqual(call("history","v2")["state"],"reviewed")
   offline=priv/"withdrawn-originals";src.rename(offline)
   with self.assertRaisesRegex(ValueError,"negative review role"):decide("v2","forged-revocation",h2,"rights_hold",role="public-viewer")
   with self.assertRaisesRegex(ValueError,"exact render"):decide("v2","wrong-revocation","f"*64,"rights_hold",role="rights-owner")
   self.assertEqual(call("history","v2")["state"],"reviewed")
   with patch.object(w,"engine_stamp",return_value={"worker_sha256":"historical-check-only","editorial_sha256":"changed"}):
    decide("v2","rights-issue",h2,"rights_hold",role="rights-owner",owner="rights-owner",notes=[{"at_ms":0,"reason":"Record original asset rights before reuse."}])
   self.assertEqual(call("history","v2")["state"],"rights_hold");n=len(call("history","v2")["decisions"])
   self.assertEqual(call("review","v2",event_id="rights-issue")["state"],"rights_hold");self.assertEqual(len(call("history","v2")["decisions"]),n)
   with self.assertRaises((ValueError,OSError)):deliver("v2","deliver-two",h2)
   offline.rename(src)
   with patch.object(w,"render",side_effect=AssertionError("must not re-render held media")):
    self.assertEqual(call("revise","v2",event_id="change-two")["state"],"rights_hold")
    statefile=d.record(host/"state"/job,"v2");oldcut=priv/"renders"/statefile["render_id"];unavailable=priv/"withheld-cut";oldcut.rename(unavailable)
    with self.assertRaisesRegex(ValueError,"held render unavailable"):call("revise","v2",event_id="change-two")
    self.assertFalse(oldcut.exists());unavailable.rename(oldcut)
   with self.assertRaisesRegex(ValueError,"not authorized"):deliver("v2","deliver-two",h2)
   with self.assertRaisesRegex(ValueError,"new version"):decide("v2","no-late-pass",h2,"pass")
   call("prepare","v3")
   clear={"review_event":"rights-issue","owner":"rights-owner","summary":"Original geometric source clearance was rechecked."}
   with self.assertRaisesRegex(ValueError,"rights hold"):revise("v3","v2",h2,"absent-clearance",clear)
   clear["rights_evidence"]="Synthetic original source receipt";h3=revise("v3","v2",h2,"clear-three",clear)["render_sha256"]
   self.assertEqual(call("history","v2")["decisions"][-1]["render_sha256"],h2)
   self.assertEqual(call("history","v3")["disposition"],"pending")
   with self.assertRaisesRegex(ValueError,"not authorized"):deliver("v3","too-early",h3)
   decide("v3","pass-three",h3,"pass");self.assertEqual(deliver("v3","done-three",h3)["state"],"delivered")
   self.assertEqual(sum(d.dispatch(host,{"op":"status"})["counts"].values()),0)
 def test_one_current_work_id_or_explicit_unknown(self):
  with tempfile.TemporaryDirectory() as td:
   host=Path(td);(host/"catalog").mkdir();directory=host/"state"/"studio";directory.mkdir(parents=True)
   def row(v,state):return dict(work_id="studio",mode="private-owner",version=v,state=state,plan_sha256="hash-"+v)
   a,b=row("v9","reviewed"),row("v12","needs_changes");cat=dict(client_id="north",mode="private-owner",versions={"v9":"hash-v9","v12":"hash-v12"})
   w.save(host/"catalog"/"studio.json",cat);w.save(directory/"v9.json",a);w.save(directory/"v12.json",b)
   original=[(directory/(v+".json")).read_bytes() for v in ("v9","v12")]
   def status():return d.dispatch(host,{"op":"status"})["counts"]
   self.assertEqual(status()["unresolved_current"],1);self.assertEqual(sum(status().values()),1)
   w.save(host/"catalog"/"studio.json",dict(cat,current_version="v12"));self.assertEqual(status()["needs_changes"],1);self.assertEqual(sum(status().values()),1)
   d.atomic(directory/".current",rv.row_ref(b));self.assertEqual(status()["reviewed"],0)
   self.assertEqual(original,[(directory/(v+".json")).read_bytes() for v in ("v9","v12")])
   b["state"]="rights_hold";w.save(directory/"v12.json",b);self.assertEqual(status()["rights_hold"],1);self.assertEqual(status()["reviewed"],0);self.assertEqual(status()["delivered"],0)
   # Marker is never ignored: no contradictory success mid-write; recovery is a private operation.
   d.atomic(directory/".review-write",{"row":b,"pointer":rv.row_ref(b)})
   with self.assertRaisesRegex(ValueError,"incomplete private write"):status()
   rv.recover(directory,d.atomic);self.assertEqual(status()["rights_hold"],1)
if __name__=="__main__":unittest.main()
