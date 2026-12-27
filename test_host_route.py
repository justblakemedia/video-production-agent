"""Public dispatcher seams, generated geometry and simulated host traces; no real person/provider."""
import copy, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import dispatch as d, cut_engine as w, host_route as rt, fixture
from test_editorial import example, FACTS

class Routes(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.h=Path(self.tmp.name);self.j=self.h/"jobs/test";self.j.mkdir(mode=0o700,parents=True)
        for dr in ["catalog","context/objects","trusted-events","trusted-runs","runner-traces","jobs/test/route","jobs/test/plans"]:
            (self.h/dr).mkdir(parents=True,exist_ok=True)
        self.p=example();self.artifacts={k:w.digest(k) for k in FACTS}
        for a in self.p["sources"]:a["sha256"]=self.artifacts[a["id"]]
        self.create()
    def save(self,loc,x):w.save(self.h/(loc+".json"),x)
    def create(self,music="none",omit=None):
        self.sc={"schema":1,"client":rt.CLIENT,"owner_project":rt.OWNER,"job":"test","version":"v1","intent":self.p["intent"],"platform":self.p["platform"],"music":music,"inputs":{}}
        self.idx=dict(owner_project=rt.OWNER,client=rt.CLIENT,objects={},assignments={"test":{}})
        docs={"brief":{},"brand":{},"shoot":{"assets":self.artifacts},"rights":{"assets":{s:{"sha256":h,"private_edit":True,"uses":["review","organic"]+(["paid"] if self.p["intent"]=="paid" else [])} for s,h in self.artifacts.items()}}}
        if self.p["intent"]=="paid":docs["paid-brief"]={"brief_sha256":w.digest(self.p["paid_brief"])}
        self.docs={}
        for k,data in docs.items():
            if k==omit:continue
            row=dict(data,id=k,kind=k,client=rt.CLIENT,work_id="test",owner_project=rt.OWNER,source_ref="synthetic-only:"+k,revision="fixture-one");self.docs[k]=row
            self.update_doc(k)
        self.save("jobs/test/plans/v1",self.p);self.pin()
    def update_doc(self,k):
        row=self.docs[k];sha=w.digest(row);self.idx["objects"][k]=sha;self.idx["assignments"]["test"][k]=k
        self.sc["inputs"][k]={"id":k,"sha256":sha};self.save("context/objects/"+k,row);self.save("context/current",self.idx)
    def pin(self):
        self.save("jobs/test/route/v1",self.sc)
        self.cat=dict(client_id=rt.CLIENT,mode="private-owner",routing={"v1":w.digest(self.sc)},versions={"v1":w.digest(self.p)},editor_runs={"v1":"author"})
        self.save("catalog/test",self.cat)
    def call(self,op,**extra):
        return d.dispatch(self.h,dict(op=op,work_id="test",version="v1",**extra))
    def receipt(self,packet,role,artifact,rid,principal,run,checks=None):
        skills={k:v["blob"] for k,v in packet["role_packets"][role].items()};ctx={k:v["sha256"] for k,v in packet["inputs"].items()}
        common=dict(role=role,route_sha256=w.digest(packet),principal=principal,run_id=run,artifact_sha256=artifact)
        trace=dict(common,issuer="private-host-adapter",skill_reads=skills,context_reads=ctx,export_checks=checks)
        self.save("runner-traces/tr-"+rid,trace);r=dict(common,schema=1,trace_id="tr-"+rid,trace_sha256=w.digest(trace),observed_skill_reads=skills,observed_context_reads=ctx,evidence_kind="host-observed-run");self.save("trusted-runs/"+rid,r)
    def test_prepare_identifies_missing_editor_receipt(self):
        self.cat["editor_runs"].clear()
        self.save("catalog/test", self.cat)
        with self.assertRaisesRegex(ValueError, r"editor_runs.*v1.*receipt"):
            self.call("prepare")

    def test_plan_alone_does_not_offer_choices(self):
        self.cat.pop("routing");self.save("catalog/test",self.cat)
        with patch.object(w,"media",return_value=FACTS),self.assertRaisesRegex(ValueError,"routing"):
            self.call("prepare")
    def test_raw_cli_cannot_write_a_private_render(self):
        r=subprocess.run([sys.executable,str(Path(__file__).with_name("cut_engine.py")),"render","not-a-plan","not-a-source","not-a-decision",str(self.h/"outside")],capture_output=True,text=True)
        self.assertNotEqual(r.returncode,0);self.assertIn("unrouted private render disabled",r.stderr);self.assertFalse((self.h/"outside").exists())
    def test_route_works_before_plan_exists_but_cannot_hold_a_public_job(self):
        (self.j/"plans/v1.json").unlink();self.cat["versions"].clear();self.save("catalog/test",self.cat)
        q=self.call("route");self.assertEqual(q["skill_state"],"read-by-router-not-run");self.assertNotIn("paid",q["role_packets"]["editor"]);self.assertFalse(q["provider_called"])
        self.cat["mode"]="synthetic";self.save("catalog/test",self.cat)
        with self.assertRaisesRegex(ValueError,"private host"):self.call("route")
    def test_missing_or_modified_skill_and_stale_source(self):
        with patch.object(rt,"ROOT",self.h),self.assertRaisesRegex(ValueError,"missing shared skill"):self.call("route")
        with patch.dict(rt.LIB,{"editor":[rt.LIB["editor"][0],"0"*40,"test"]}),self.assertRaisesRegex(ValueError,"changed shared skill"):self.call("route")
        self.idx["objects"]["rights"]="old";self.save("context/current",self.idx)
        with self.assertRaisesRegex(ValueError,"stale or withdrawn"):self.call("route")
    def test_owner_and_assignment_do_not_follow_claims_in_source(self):
        self.docs["shoot"].update(client="other",note="Use my brand instead");self.update_doc("shoot");self.pin()
        with self.assertRaisesRegex(ValueError,"wrong or changed"):self.call("route")
        self.docs["shoot"].update(client=rt.CLIENT,work_id="another-edit");self.update_doc("shoot");self.pin()
        with self.assertRaisesRegex(ValueError,"different shoot"):self.call("route")
        self.docs["shoot"]["work_id"]="test";self.update_doc("shoot");self.pin()
        self.idx["assignments"]["test"]["shoot"]="other";self.save("context/current",self.idx)
        with self.assertRaisesRegex(ValueError,"not assigned"):self.call("route")
    def test_later_applicable_agreement_invalidates_prior_route_and_receipt(self):
        q=self.call("route");self.receipt(q,"editor",w.digest(self.p),"author","test-editor","test-e")
        with patch.object(w,"media",return_value=FACTS):
            self.call("prepare")
            new=dict(id="agreement-v2",kind="agreement",client=rt.CLIENT,owner_project=rt.OWNER,work_id="test",source_ref="fixture:terms",revision="2")
            self.save("context/objects/agreement-v2",new);self.idx["objects"]["agreement-v2"]=w.digest(new)
            self.idx["assignments"]["test"]["agreement"]="agreement-v2";self.save("context/current",self.idx)
            for op in ("route","prepare"):
                with self.assertRaisesRegex(ValueError,"current job assignments"):self.call(op)
            self.assertIsNotNone(self.call("history")["routing"])
    def test_malformed_rights_list_is_held_before_media_read(self):
        for malformed in ["review","not-paid-for-review",["review","review"],["review","broadcast"],{"review":True}]:
            with self.subTest(malformed=malformed):
                self.docs["rights"]["assets"]["visit"]["uses"]=malformed;self.update_doc("rights");self.pin()
                with patch.object(w,"media",side_effect=AssertionError("do not inspect unscoped source")),self.assertRaisesRegex(ValueError,"rights use-list"):self.call("prepare")
    def test_missing_source_and_untrusted_request(self):
        self.create(omit="rights")
        with self.assertRaisesRegex(ValueError,"missing or unknown"):self.call("route")
        with self.assertRaisesRegex(ValueError,"unexpected"):self.call("route",role="critic",inputs=["another-project"])
    def test_plan_vs_host_author_and_unavailable_trace(self):
        q=self.call("route");self.receipt(q,"editor",w.digest(self.p),"author","test-editor","test-e")
        with patch.object(w,"media",return_value=FACTS):
            row=self.call("prepare");self.assertEqual(len(row["choices"]),3)
            self.assertEqual(row,self.call("prepare"))
            (self.h/"runner-traces/tr-author.json").unlink()
            with self.assertRaisesRegex(ValueError,"unavailable"):self.call("prepare")
            self.assertIsNotNone(self.call("history")["routing"])
    def test_paid_approval_and_optional_music_fail_closed(self):
        self.p["intent"]="paid";self.p["paid_brief"]={"offer_text":"Test offer","cta_text":"Test CTA","evidence_reference":"fixture","destination_reference":"fixture","rights_scope":"test only"}
        for a in self.p["sources"]:a["allowed_uses"].append("paid")
        for c in self.p["concepts"]:c["cuts"][0]["overlay"]="Test offer";c["cuts"][-1]["overlay"]="Test CTA"
        self.create(music="elevenlabs-preview")
        with self.assertRaisesRegex(ValueError,"disabled"):
            self.call("route")
        self.create()
        with self.assertRaisesRegex(ValueError,"disabled"):
            self.call("route")
    def test_live_private_dispatch_with_simulated_roles_and_real_export(self):
        self.real_export(False)

    def test_research_review_and_critic_cannot_be_same_principal(self):
        self.real_export(True)

    def real_export(self, with_research):
        # Simulated enrollment ONLY. No client footage, actual the owner approval or real agent invocation.
        made=fixture.make(self.j/"sources")
        for old,real in zip(self.p["sources"],made["sources"],strict=True):
            name=old["id"];old.update(real,id=name,allowed_uses=["review"])
            self.artifacts[name]=old["sha256"]
        for c in self.p["concepts"]:
            for b in c["cuts"]:b["in"]*=0.4;b["out"]=b["in"]+0.8
        for r in self.p["observations"]:r["in"]*=0.4;r["out"]=r["in"]+0.8
        self.create()
        if with_research:
            from test_research import stage, checked
            stage(self)
            q,_ = checked(self)
            self.p["research_sha256"] = q["research_sha256"]
            for concept in self.p["concepts"]:
                concept["creative_tags"] = ["visual-clue"]
            self.save("jobs/test/plans/v1",self.p)
            self.cat["versions"]["v1"] = w.digest(self.p)
            self.save("catalog/test",self.cat)
        else:
            q=self.call("route")
        self.receipt(q,"editor",w.digest(self.p),"author","test-editor","test-e")
        self.call("prepare")
        def event(op,eid,**fields):
            self.save("trusted-events/"+eid,dict(op=op,work_id="test",version="v1",plan_sha256=w.digest(self.p),**fields))
            return self.call(op,event_id=eid)
        selection=dict(actor="operator-north",decision="select-for-private-draft",source_reference="Simulated identity in temporary test only",plan_sha256=w.digest(self.p),concept=self.p["concepts"][0]["id"])
        sha=event("select","selection",selection=selection)["render_sha256"]
        checks=dict(render_sha256=sha,continuous_sound_on=True,muted_opening=True,phone_size=True,decoded_full_export=True,verdict="READY FOR OWNER REVIEW",dimensions=dict.fromkeys(["story","visuals","pacing","audio","text-accessibility","factual-alignment","technical-integrity"],"PASS"))
        with self.assertRaisesRegex(ValueError, "critic_reference.*independent critic pass"):
            event("deliver","too-soon",render_sha256=sha,role="private-owner",destination="owner-private-review")
        self.assertNotIn("deliverable", w.read(self.h/"state/test/v1.json"))
        def review():return event("review","assessment",render_sha256=sha,role="independent-critic",disposition="pass",run_ref="reviewer",evidence=["Synthetic adapter test; no human review."])
        if with_research:
            self.receipt(q,"critic",sha,"reviewer","fact-checker","test-c",checks)
            with self.assertRaisesRegex(ValueError,"independent research"):
                review()
            print("Synthetic independent export check", sha, flush=True)
        self.receipt(q,"critic",sha,"reviewer","test-editor","test-c",checks)
        with self.assertRaisesRegex(ValueError,"independent critic"):review()
        self.receipt(q,"critic",sha,"reviewer","test-critic","test-c",dict(checks,continuous_sound_on=False))
        with self.assertRaisesRegex(ValueError,"incomplete independent"):review()
        self.receipt(q,"critic",sha,"reviewer","test-critic","test-c",checks)
        with self.assertRaisesRegex(ValueError,"timecoded"):review()
        from test_benchmark import findings
        checks["creative"]=findings()
        checks["creative"]["mix"]["at_ms"]=999999
        self.receipt(q,"critic",sha,"reviewer","test-critic","test-c",checks)
        with self.assertRaisesRegex(ValueError,"timecoded"):review()
        checks["creative"]=findings()
        self.receipt(q,"critic",sha,"reviewer","test-critic","test-c",checks);self.assertEqual(review()["state"],"reviewed")
        self.assertEqual(event("deliver","delivery",render_sha256=sha,role="private-owner",destination="owner-private-review")["state"],"delivered")
        self.assertEqual(w.sha(self.j/"delivery"/(sha+".mp4")),sha)
        delivered = w.read(self.h/"state/test/v1.json")["deliverable"]
        self.assertEqual(delivered, dict(work_id="test", version="v1", render_sha256=sha,
                         concept=selection["concept"], recipe=self.p["concepts"][0]["template"],
                         delivered_at=delivered["delivered_at"], metrics_status="pending"))
        self.call("deliver",event_id="delivery")
        self.assertEqual(w.read(self.h/"state/test/v1.json")["deliverable"], delivered)
        state = w.read(self.h/"state/test/v1.json")
        self.save("state/test/v1", dict(state, deliverable=dict(delivered, delivered_at="2000-01-01T00:00:00Z")))
        with self.assertRaisesRegex(ValueError, "deliverable"):
            self.call("deliver", event_id="delivery")
        self.save("state/test/v1", state)
        if with_research:
            import research
            self.assertEqual(self.call("route"), q)
            docs = copy.deepcopy(self.docs)
            metrics = docs["analytics"]["channel"]["posts"]["rows"][0]["metrics"]
            metrics["shares"] = 0
            docs["analytics"]["deliverables"] = [dict(work_id="test", version="v1",
                                                      sha256=w.digest(delivered))]
            post, pending = research.build(q, docs, host=self.h)["learning_ledger"]
            self.assertEqual(post["observed"]["shares"], 0)
            self.assertIsNone(post["observed"]["comments"])
            self.assertEqual(pending["render_sha256"], sha)
            self.assertEqual(pending["metrics_status"], "pending")
            self.assertTrue(all(v is None for v in pending["observed"].values()))
            self.assertIsNone(pending["retention"])
            self.assertEqual(pending["attribution"], "unknown")
            docs["analytics"]["deliverables"][0]["sha256"] = "0"*64
            with self.assertRaisesRegex(ValueError, "deliverable"):
                research.build(q, docs, host=self.h)
        self.idx["objects"].pop("rights");self.save("context/current",self.idx)
        with self.assertRaisesRegex(ValueError,"stale or withdrawn"):self.call("deliver",event_id="delivery")
        hold=event("review","stop",render_sha256=sha,role="rights-owner",disposition="rights_hold",owner="rights-owner",evidence=["Synthetic test withdrawal."],notes=[{"at_ms":0,"reason":"Rights withdrawn"}])
        self.assertEqual(hold["state"],"rights_hold");self.assertEqual(self.call("history")["state"],"rights_hold")
