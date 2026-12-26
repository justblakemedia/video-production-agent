"""Authored hypothetical evidence for recipe gates. Not validation of the owner's taste or usage grants."""
import copy, json, subprocess, sys, tempfile, unittest
import fixture
from pathlib import Path
from unittest.mock import patch
import editorial as e
import cut_engine as w
import dispatch as d

FACTS = {k:(None,{"duration":12,"audio":True,"sha256":"sha-"+k}) for k in ["visit","demo","detail"]}
def example():
    p={"client":"north","platform":"instagram","usage":"review","intent":"organic","editorial_version":2,
       "sources":[{"id":k,"allowed_uses":["review"]} for k in FACTS],"concepts":[],"observations":[]}
    # A hypothetical printmaker: physical evidence is authored, not inferred from asset names.
    items=[
        ("local-discovery","visit","Where is the studio?",["Street name on door","Knob of the hand press","Visitor hours printed on the door"]),
        ("process-explainer","demo","How does a print appear?",["Uninked relief block","Roller applies ink to relief","Finished ink print lifted"]),
        ("detail-reveal","detail","What makes that shape?",["Notches in a curved line","Smooth curve beside notches","Studio stamp on finished print"])]
    for recipe,asset,question,details in items:
        c={"id":recipe,"template":recipe,"viewer_question":question,"story":details[-1],"rationale":question,"platform_treatment":"Let the landmark or result hold long enough to recognize","channel_strategy":"save-for-later","evidence_status":"hypothesis","pacing_decision":"Hold the reveal one beat","ending":"Resolve on the last source detail","limitation":"No recorded interview or price evidence","review_question":"At the cut to the result, does the shape stay recognizable?","cuts":[]}
        for i,(beat,label) in enumerate(zip(e.RECIPES[recipe],details)):
            aid=asset+str(i);start=i*3;end=start+2
            p["observations"].append({"id":aid,"asset":asset,"in":start,"out":end,"visible_or_heard":label,"subject":asset,"roles":[beat],"review_reference":"mock reviewer sheet "+aid,"continuity_reference":"mock continuous demonstration"})
            c["cuts"].append({"asset":asset,"in":start,"out":end,"observation":aid,"beat":beat,"overlay":"","sound":"silent","evidence":label})
        p["concepts"].append(c)
    return p

class RecipeChecks(unittest.TestCase):
    def setUp(self):self.p=example()
    def valid(self): e.validate(self.p,FACTS)
    def reject(self,text):
        with self.assertRaisesRegex(ValueError,text): self.valid()
    def test_generic_pitch_fails(self):
        self.p["concepts"][0]["story"]="You won’t believe this!"
        self.reject("generic")
    def test_three_grounded_structures(self):
        self.valid()
        result=e.screen(self.p,FACTS)
        self.assertIn("candidate",result["process-explainer"])
        self.assertIn("missing",result["matched-change"])
        self.assertIn("not a paid brief",result["offer-demonstration"])
    def test_only_plated_food_does_not_prove_cooking(self):
        self.p["observations"]=[dict(self.p["observations"][-1],roles=["detail","context-reveal"],visible_or_heard="Finished dish on table")]
        result=e.screen(self.p,FACTS)
        self.assertIn("demonstrated-step",result["process-explainer"])
        self.assertIn("before",result["matched-change"])
        self.assertIn("speaker-premise",result["recorded-insight"])
        self.p["concepts"]=self.p["concepts"][:1];self.reject("insufficient")
    def test_alias_or_recaption_is_not_new_hook(self):
        b=self.p["concepts"][1]["cuts"][0];r=self.p["observations"][3];r.update(asset="visit",roles=["starting-state"]);b.update(asset="visit",overlay="Alternate intro")
        self.reject("same opening footage")
    def test_wrong_span_and_unseen_beat(self):
        self.p["concepts"][2]["cuts"][0]["out"]=2.5;self.reject("outside cited")
        self.p=example();self.p["concepts"][1]["cuts"][1]["beat"]="result";self.reject("does not demonstrate")
    def test_same_viewer_question_rejected(self):
        self.p["concepts"][1]["viewer_question"]=self.p["concepts"][0]["viewer_question"]
        self.reject("different viewer question")
    def test_process_continuity(self):
        self.p["observations"][4]["continuity_reference"]="different demonstration"
        self.reject("continuity")
    def test_before_after_needs_matched_evidence(self):
        for i,role in enumerate(e.RECIPES["matched-change"]):
            self.p["observations"][3+i]["roles"]=[role]
            self.p["concepts"][1]["cuts"][i]["beat"]=role
        self.p["concepts"][1]["template"]="matched-change";self.reject("continuity")
        self.p["observations"][3]["comparison_basis"]="same block, same camera angle"
        self.p["observations"][5]["comparison_basis"]="same relief imperfection and wide mark"
        self.valid()
    def test_event_requires_same_event(self):
        for i,role in enumerate(e.RECIPES["event-moment"]):
            self.p["observations"][3+i]["roles"]=[role]
            self.p["concepts"][1]["cuts"][i]["beat"]=role
        self.p["concepts"][1]["template"]="event-moment"
        self.valid();self.p["observations"][5]["continuity_reference"]="different event";self.reject("continuity")
    def test_matching_transcript_still_requires_readable_captions(self):
        self.multi("recorded-insight")
        cue=self.p["concepts"][1]["cuts"][0]["captions"][0]
        with patch.object(w,"media",return_value=FACTS):
            w.validate(self.p, "unused", require_editorial=True)
            for duration in (.001,.03,.6):
                with self.subTest(duration=duration), self.assertRaisesRegex(ValueError,"caption exposure"):
                    cue["out"]=duration
                    w.validate(self.p,"unused",require_editorial=True)
            cue["out"]=1
            w.validate(self.p,"unused",require_editorial=True)
            self.p["caption_max_cps"]=12
            with self.assertRaisesRegex(ValueError,"caption exposure"):
                w.validate(self.p,"unused",require_editorial=True)
            self.p["caption_max_cps"]=200
            with self.assertRaisesRegex(ValueError,"caption limit"):
                w.validate(self.p,"unused",require_editorial=True)

    def test_speech_actual_words_source_audio_and_order(self):
        c=self.p["concepts"][1];c["template"]="recorded-insight"
        for i,role in enumerate(e.RECIPES[c["template"]]):
            r=self.p["observations"][3+i];r["roles"]=[role];c["cuts"][i]["beat"]=role
            if i != 1:
                line=("I cut this block." if i==0 else "The cut stays white.")
                r["verbatim"]=line;c["cuts"][i].update(sound="original",speech=True,captions=[{"in":0,"out":2,"text":line}])
        self.valid();c["cuts"][2]["sound"]="silent";self.reject("speech must be original")
        c["cuts"][2]["sound"]="original";c["cuts"][2]["captions"][0]["text"]="A different claim";self.reject("captions differ")
    def test_verified_reference_does_not_make_unposted_cut_measured(self):
        c=self.p["concepts"][0];c["benchmark"]={"reference":"mock post record","metric":"shares","value":23,"window":"first seven days","platform":"instagram","comparison_limit":"one post; no causal claim"}
        self.valid();c["benchmark"].pop("window");self.reject("benchmark")
        c.pop("benchmark");c["evidence_status"]="measured";self.reject("hypothesis")
    def test_paid_needs_rights_offer_copy_and_destination(self):
        self.p["intent"]="paid";self.reject("paid-use")
        for s in self.p["sources"]:s["allowed_uses"].append("paid")
        self.reject("verify offer")
        self.p["paid_brief"]={"offer_text":"Print lab tour","cta_text":"Book the tour","evidence_reference":"mock signed offer","destination_reference":"mock approved tour page","rights_scope":"mock paid release"}
        for c in self.p["concepts"]:c["cuts"][1]["overlay"]="Print lab tour";c["cuts"][-1]["overlay"]="Book the tour"
        c=self.p["concepts"][2];c["template"]="offer-demonstration"
        for i,role in enumerate(e.RECIPES[c["template"]]):self.p["observations"][6+i]["roles"]=[role];c["cuts"][i]["beat"]=role
        self.valid();self.p["concepts"][0]["cuts"][-1]["overlay"]="Buy now";self.reject("unreviewed paid overlay")
    def test_original_audio_needs_an_inspected_span(self):
        self.p["concepts"][0]["cuts"][0]["sound"]="original";self.reject("ambient-only")
        self.p["observations"][0]["audio_observation"]="reviewed-ambient-only";self.valid()
        self.p["observations"][0]["verbatim"]="An uncaptioned line";self.reject("ambient-only")
    def multi(self,recipe,index=1):
        self.p=example();c=self.p["concepts"][1];c["template"]=recipe
        for i,role in enumerate(e.RECIPES[recipe]):
            r=self.p["observations"][3+i];r["roles"]=[role];c["cuts"][i]["beat"]=role
            if recipe=="matched-change" and role in {"before","after"}:
                r["comparison_basis"]="matching relief on the same print block"
            if recipe=="recorded-insight" and role.startswith("speaker-"):
                r["verbatim"]="I cut the block.";c["cuts"][i].update(sound="original",speech=True,captions=[{"in":0,"out":2,"text":r["verbatim"]}])
        r=dict(self.p["observations"][3+index],id="secondary",asset="detail",**{"in":9,"out":11})
        self.p["observations"].append(r);b=dict(c["cuts"][index],observation=r["id"],asset=r["asset"],**{"in":9,"out":11})
        c["cuts"].insert(index+1,b);return r,b
    def test_all_alternate_angles_same_chain_and_subject(self):
        for recipe in ("process-explainer","matched-change","recorded-insight","event-moment"):
            with self.subTest(recipe=recipe):
                r,b=self.multi(recipe);self.valid()  # another source angle of the same documented subject
                r["continuity_reference"]="different demonstration";self.reject("continuity")
                r["continuity_reference"]="mock continuous demonstration";r["subject"]="other subject";self.reject("continuity")
    def test_documented_context_only_broll(self):
        for recipe in ("recorded-insight","event-moment"):
            with self.subTest(recipe=recipe):
                r,b=self.multi(recipe);r.update(subject="another participant",context_only=True)
                self.reject("continuity");r["relationship_reference"]="reviewed same event or direct illustration of the speaker's point";self.valid()
                r["continuity_reference"]="other event";self.reject("continuity")
        for recipe,index in (("process-explainer",1),("matched-change",2),("recorded-insight",2)):
            with self.subTest(recipe=recipe):
                r,b=self.multi(recipe,index);r.update(subject="other subject",context_only=True,relationship_reference="similar-looking")
                self.reject("continuity")
    def test_each_comparison_and_spoken_endpoint(self):
        r,b=self.multi("matched-change",2);r.pop("comparison_basis");self.reject("continuity")
        r,b=self.multi("recorded-insight",2);r["verbatim"]="A different line.";self.reject("captions differ")
    def test_repeated_footage_is_not_new_evidence(self):
        r,b=self.multi("process-explainer");r.update(asset="demo",**{"in":3,"out":5});b.update(asset="demo",**{"in":3,"out":5});self.reject("overlapping")
    def test_private_paid_review_is_not_an_organic_length_escape(self):
        p=self.p;p["intent"]="paid"
        for s in p["sources"]:s["allowed_uses"].append("paid")
        p["paid_brief"]={"offer_text":"Print lab tour","cta_text":"Book the tour","evidence_reference":"mock approved offer","destination_reference":"mock destination","rights_scope":"mock scope"}
        for c in p["concepts"]:
            c["cuts"][1]["overlay"]="Print lab tour";c["cuts"][-1]["overlay"]="Book the tour"
        facts=copy.deepcopy(FACTS)
        for _,f in facts.values():f["duration"]=33
        for r in p["observations"]: r["in"]*=4;r["out"]=r["in"]+9
        for c in p["concepts"]:
            for b in c["cuts"]:b["in"]*=4;b["out"]=b["in"]+9;b["hold_last"]=2
        with patch.object(w,"media",return_value=facts):
            with self.assertRaisesRegex(ValueError,"duration exceeded"):w.validate(p,"unused",require_editorial=True)
            for c in p["concepts"]:
                for b in c["cuts"]: b["hold_last"]=1
            w.validate(p,"unused",require_editorial=True)
    def test_platform_intent(self):
        for name,strategies in e.PLATFORM.items():
            self.p["platform"]=name
            for c in self.p["concepts"]:c["channel_strategy"]=sorted(strategies)[0]
            self.valid()
        self.p["platform"]="tiktok";self.reject("native treatment")
    def test_dispatch_and_render_require_preflight_for_private_lane(self):
        # Private authed catalog only. No the owner impersonation, real assets or render side effects.
        p=self.p;p.pop("editorial_version")
        with tempfile.TemporaryDirectory() as t,patch.object(w,"media",return_value=FACTS):
            host=Path(t);job=host/"jobs"/"test";job.mkdir(mode=0o700,parents=True);(job/"plans").mkdir();(host/"catalog").mkdir()
            w.save(job/"plans"/"v1.json",p)
            w.save(host/"catalog"/"test.json",dict(client_id=p["client"],mode="private-owner",versions={"v1":w.digest(p)}))
            with self.assertRaisesRegex(ValueError,"v2"):d.dispatch(host,dict(op="prepare",work_id="test",version="v1"))
            with self.assertRaisesRegex(ValueError,"v2"):w.render(p,{},host,host/"out")
            self.assertFalse((host/"out").exists())
            p["editorial_version"]=2;w.save(job/"plans"/"v2.json",p)
            w.save(host/"catalog"/"test.json",dict(client_id=p["client"],mode="private-owner",versions={"v2":w.digest(p)}))
            with self.assertRaisesRegex(ValueError,"routing"):
                d.dispatch(host,dict(op="prepare",work_id="test",version="v2"))
            # Valid editorial data alone is insufficient: see test_host_route for the routed success case.

    def test_older_queue_row_stops_before_media_or_render(self):
        p=self.p
        with tempfile.TemporaryDirectory() as td:
            host=Path(td);job=host/"jobs"/"one";job.mkdir(mode=0o700,parents=True);(job/"plans").mkdir();(host/"catalog").mkdir()
            k=w.digest(p);w.save(job/"plans"/"v1.json",p);w.save(host/"catalog"/"one.json",dict(client_id=p["client"],mode="private-owner",versions={"v1":k}))
            output=host/"state"/"one";output.mkdir(parents=True)
            row=dict(state="reviewed",work_id="one",version="v1",mode="private-owner",plan_sha256=k,events={})
            target=output/"v1.json";w.save(target,row);before=target.read_bytes()
            with patch.object(w,"validate",side_effect=AssertionError("should not re-enter new validator")):
                with self.assertRaisesRegex(ValueError,"historical engine"):d.dispatch(host,dict(op="prepare",work_id="one",version="v1"))
            self.assertEqual(before,target.read_bytes());self.assertFalse((job/"renders").exists())

class RealRender(unittest.TestCase):
    def test_observed_geometry_to_private_mp4(self):
        # Real pixels are generated locally by the existing fixture. Decisions are labeled test-only.
        here=Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory() as td:
            tmp=Path(td);src=tmp/"sources";p=fixture.make(src)
            p.pop("fixture");p.update(intent="organic",usage="review",editorial_version=2,observations=[])
            for source in p["sources"]:source["allowed_uses"]=["review"]
            names=["four-sided study","six-spoked study","paper star"]
            for idx, c in enumerate(p["concepts"]):
                c.update(template="detail-reveal",viewer_question=["How does the square differ?","Where do six spokes meet?","Which shape has pointed tips?"][idx],limitation="Synthetic image motion; no real place or person",pacing_decision="Hold the edge until the colored pieces are legible",channel_strategy="save-for-later",ending="Show the contrasting silhouette",review_question="Does the final silhouette answer the opening shape question?")
                for j,b in enumerate(c["cuts"]):
                    n=int(b["asset"][-1]);rid="study-"+str(idx)+"-"+str(j);role=e.RECIPES["detail-reveal"][j]
                    b.update(observation=rid,beat=role,sound="silent",overlay=names[n],evidence=names[n])
                    p["observations"].append({"id":rid,"asset":b["asset"],"in":b["in"],"out":b["out"],"subject":"geometric study","visible_or_heard":names[n],"review_reference":"original generator designs in fixture.py","roles":[role]})
            path=tmp/"plan.json";sel=tmp/"selection.json";w.save(path,p)
            def cli(*args):return subprocess.check_output([sys.executable,str(here/"cut_engine.py"),*map(str,args)],text=True)
            screen=json.loads(cli("screen",path,src))
            self.assertIn("candidate",screen["recipes"]["detail-reveal"])
            self.assertIn("missing",screen["recipes"]["process-explainer"])
            preview=json.loads(cli("concepts",path,src));self.assertEqual(len(preview["choices"]),3)
            w.save(sel,{"actor":"internal-reviewer","decision":"internal-technical-proof","concept":p["concepts"][2]["id"],"plan_sha256":preview["plan_sha256"],"source_reference":"generated geometry engineering test only"})
            dest=Path(cli("internal-proof",path,src,sel,tmp/"out").strip())
            receipt=w.read(dest/"receipt.json")
            self.assertFalse(receipt["publication_authorized"]);self.assertEqual(receipt["artifacts"]["draft.mp4"],w.sha(dest/"draft.mp4"))
            self.assertEqual(dest,Path(cli("internal-proof",path,src,sel,tmp/"out").strip()))
            self.assertEqual(w.read(dest/"edit-list.json")["template"],"detail-reveal")
            # Preserve an old-style receipt and its pinned bytes. Simulate original legacy ID layout.
            selection=w.read(sel);state=receipt["state"];known=w.digest({"plan":p,"selection":selection,"engine":w.LEGACY_WORKER,"mode":state})
            historical=dest.rename(dest.parent/known);receipt.pop("engine");receipt["id"]=known;w.save(historical/"receipt.json",receipt)
            expected=w.sha(historical/"draft.mp4");snap={q.name:w.sha(q) for q in historical.iterdir()}
            checked=json.loads(cli("verify-history",historical,expected))
            self.assertEqual(checked["known_pre_editorial_commit"],w.LEGACY_COMMIT);self.assertFalse(checked["publication_authorized"])
            with self.assertRaisesRegex(ValueError,"already rendered"):w.render(p,selection,src,tmp/"out",proof=True)
            self.assertEqual([historical],list((tmp/"out").glob("[0-9a-f]"*64)))
            self.assertEqual(snap,{q.name:w.sha(q) for q in historical.iterdir()})
            with self.assertRaisesRegex(ValueError,"trusted SHA"):w.historical_export(historical,"0"*64)
            p["revision"]="v2:new engine, new plan";selection["plan_sha256"]=w.digest(p)
            fresh=w.render(p,selection,src,tmp/"out",proof=True);self.assertNotEqual(fresh,historical)
            self.assertEqual(w.historical_export(fresh,w.sha(fresh/"draft.mp4"))["engine"],w.engine_stamp())
            self.assertEqual(snap,{q.name:w.sha(q) for q in historical.iterdir()})

if __name__=="__main__":unittest.main()
