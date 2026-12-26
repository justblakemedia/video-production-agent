"""Real paper geometry private edit: remove 1,000 ms from one shot, not a clip selector simulation."""
from pathlib import Path
import tempfile,unittest,json,subprocess,hashlib
import dispatch as d, fixture,cut_engine as w,trim_candidate as t
class TrimTest(unittest.TestCase):
 def test_review_sensitive_speech_and_evidence(self):
  b={"asset":"s","in":0.0,"out":3.0,"beat":"detail","observation":"wide"}
  ev={"retained_observation":"tight"};base={"fixture":True}
  for x in (dict(b,speech=True),dict(b,captions=[{"text":"spoken"}]),dict(b,hold_last=1)):
   with self.assertRaisesRegex(ValueError,"manual editorial"):t.protect_trim(base,"synthetic",x,ev,2.0)
  with self.assertRaisesRegex(ValueError,"reviewed editorial span"):t.protect_trim({},"private-owner",dict(b),ev,2)
  observed=dict(id="wide",asset="s",subject="soup",visible_or_heard="Bowl with parsley",roles=["detail"],**{"in":0,"out":3})
  p={"editorial_version":2,"observations":[observed]}
  with self.assertRaisesRegex(ValueError,"retained source span"):t.protect_trim(p,"private-owner",dict(b),ev,2)
  p["observations"].append(dict(observed,id="tight",**{"out":2}))
  x=dict(b);t.protect_trim(p,"private-owner",x,ev,2);self.assertEqual(x["observation"],"tight")
  for change in (dict(subject="different"),dict(visible_or_heard="Different claim"),dict(asset="other"),dict(roles=["result"]),dict(out=2.5)):
   p["observations"][1]=dict(observed,id="tight",**{"out":2});p["observations"][1].update(change)
   with self.assertRaisesRegex(ValueError,"retained source span"):t.protect_trim(p,"private-owner",dict(b),ev,2)
 def test_edit_one_second_then_new_review(self):
  with tempfile.TemporaryDirectory() as td:
   host=Path(td);job="paper-one-second";pvt=host/"jobs"/job;pvt.mkdir(mode=0o700,parents=True);(pvt/"plans").mkdir()
   (host/"catalog").mkdir();(host/"trusted-events").mkdir();p=fixture.make(pvt/"sources");p["revision"]="v1";w.save(pvt/"plans/v1.json",p)
   w.save(host/"catalog"/(job+".json"),dict(mode="synthetic",client_id=p["client"],versions={"v1":w.digest(p)}))
   def call(op,v,**extras):return d.dispatch(host,dict(op=op,work_id=job,version=v,**extras))
   def event(op,v,id,**extra):
    plan=d.record(pvt/"plans",v);w.save(host/"trusted-events"/(id+".json"),dict(op=op,work_id=job,version=v,plan_sha256=w.digest(plan),**extra));return call(op,v,event_id=id)
   def choose(plan):return dict(actor="fixture-reviewer",decision="select-for-private-draft",source_reference="Internal geometry only",concept="place-first",plan_sha256=w.digest(plan))
   def export(v):
    row=d.record(host/"state"/job,v);return pvt/"renders"/row["render_id"]/"draft.mp4"
   def frames(file):
    return int(subprocess.check_output(["ffprobe","-v","error","-count_frames","-select_streams","v:0","-show_entries","stream=nb_read_frames","-of","csv=p=0",file]))
   def pixels(file,n):
    data=subprocess.check_output(["ffmpeg","-nostdin","-v","error","-i",file,"-vf","select=eq(n\\,"+str(n)+")","-frames:v","1","-f","rawvideo","-pix_fmt","rgb24","-threads","1","-"])
    return hashlib.sha256(data).hexdigest()
   call("prepare","v1");h1=event("select","v1","select-one",selection=choose(p))["render_sha256"];original=export("v1");original_bytes=original.read_bytes()
   te=dict(op="stage-tail-trim",work_id=job,prior_version="v1",target_version="v2",prior_plan_sha256=w.digest(p),prior_render_sha256=h1,concept="place-first",cut_index=1,asset="s1",source_in_ms=200,source_out_ms=3200,trim_tail_ms=1000,role="private-editor",source_reference="Internal fixture request remove 1s from second shot",retained_observation=None)
   def stage(id,e):
    w.save(host/"trusted-events"/(id+".json"),e);return t.trim(host,{"work_id":job,"event_id":id})
   with self.assertRaisesRegex(ValueError,"exact prior"):stage("bad-source",dict(te,prior_render_sha256="f"*64))
   with self.assertRaisesRegex(ValueError,"timebase mismatch"):stage("bad-range",dict(te,source_out_ms=3300))
   with self.assertRaisesRegex(ValueError,"100–1500"):stage("excess",dict(te,trim_tail_ms=2000))
   with self.assertRaisesRegex(ValueError,"expected trusted"):stage("external",dict(te,url="elsewhere"))
   receipt=stage("trim-request",te);self.assertEqual(receipt,stage("trim-request",te));self.assertFalse(receipt["publication_authorized"]);self.assertTrue(call("history","v1")["current"])
   p2=d.record(pvt/"plans","v2");self.assertEqual(p2["concepts"][0]["cuts"][1]["out"],2.2)
   self.assertEqual(call("prepare","v2")["state"],"awaiting_selection")
   with self.assertRaisesRegex(ValueError,"event binding|unavailable"):call("revise","v2",event_id="select-one")
   h2=event("revise","v2","select-two",selection=choose(p2),prior_version="v1",prior_render_sha256=h1)["render_sha256"]
   revised=export("v2");self.assertNotEqual(h1,h2);self.assertEqual(original.read_bytes(),original_bytes);self.assertEqual(call("history","v2")["state"],"awaiting_critic")
   fb,fa=frames(original),frames(revised);db=w.inspect(original)["duration"];da=w.inspect(revised)["duration"]
   self.assertEqual((fb,fa),(270,240));self.assertAlmostEqual(db-da,1,delta=.055)
   self.assertEqual(pixels(original,45),pixels(revised,45));self.assertEqual(pixels(original,200),pixels(revised,170))
   self.assertEqual(receipt,stage("trim-request",te));self.assertEqual(call("revise","v2",event_id="select-two")["render_sha256"],h2)
   with self.assertRaisesRegex(ValueError,"drift"):stage("trim-request",dict(te,trim_tail_ms=750))
   self.assertEqual(call("history","v1")["current"],False)
   self.assertFalse((pvt/"delivery").exists());print("1-second private trim",fb,"->",fa,"frames;",db,"->",da,"seconds; old",h1,"new",h2,"matching picture frames 45/45 and 200/170")
if __name__=="__main__":unittest.main()
