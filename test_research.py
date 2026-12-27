"""End-to-end private contract with generated media and simulated host traces only."""
import json
import subprocess
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from unittest.mock import patch

import dispatch
import cut_engine as w
import test_host_route as cases
from test_editorial import FACTS


def stage(c):
    now = datetime.now(timezone.utc)
    stamp = now.isoformat()
    today = now.astimezone(ZoneInfo("America/New_York")).date()
    c.docs["brief"]["strategy"] = dict(
        schema=1, author="producer", business="Local discovery for local residents",
        goal="saves", audience="Neighbors planning a weekend",
        hypothesis="Test whether a visible landmark helps viewers save the location.",
        check="Compare saves at seven days for matched unpaid reels.",
    )
    c.docs["brand"]["voice"] = dict(
        source_ref="fixture:voice", revision="1", direction="Name one observed local detail.",
        avoid="No invented personal endorsements.",
    )
    c.docs["analytics"] = dict(
        c.docs["brand"], kind="analytics", id="analytics", source_ref="analytics/clients",
        revision="12", feed="clients", owner="north", checked=stamp,
        version=1, timezone="America/New_York", asOf=stamp,
        priorPeriod=dict(start=str(today-timedelta(days=60)),end=str(today-timedelta(days=31))),
        period=dict(start=(today-timedelta(days=30)).isoformat(),
                    end=(today-timedelta(days=1)).isoformat()),
        channel=dict(platform="instagram", checked=stamp,
                     engagement=dict(source="zernio-account-post-rollup", checked=stamp,
                                     coverage="partial", periodTotals=dict(views=200, saves=12, shares=0),
                                     priorTotals=dict(saves=20)),
                     posts=dict(rows=[dict(key="post-"+"1"*16, source="zernio-post-snapshot",
                                           checked=stamp, publishedAt=(now-timedelta(days=9)).isoformat(),
                                           metrics=dict(views=50,saves=3))])),
        tags={"post-"+"1"*16: ["landmark","silent-open"]},
    )
    import research
    a = c.docs["analytics"]
    growth = {k:a[k] for k in ("version","asOf","timezone","period","priorPeriod")}
    source = dict(id=research.workspace.CLIENT,organic=dict(growth=dict(growth,channels=[a["channel"]])))
    c.docs["analytics"] = dict(id="analytics",kind="analytics",client=c.docs["brand"]["client"],
                               owner_project=c.docs["brand"]["owner_project"],
                               **research.project(source, 12, stamp, a["tags"]))
    for kind in ("brief","brand","analytics"):
        c.update_doc(kind)
    c.pin()


def checked(c, who="fact-checker", ref="qc", decision="pass", resolves=None, prior=()):
    packet = c.call("route")
    c.receipt(packet, "research", packet["research_sha256"], ref, who, "run-"+ref)
    trace = w.read(c.h/("runner-traces/tr-"+ref+".json"))
    trace["research_checks"] = dict(
        work_id="test", version="v1", decision=decision, resolves=resolves,
        dimensions=dict.fromkeys(("source","goal","scope","voice","limitations"),"PASS"),
        correction="Review the visible landmark and the chosen outcome." if decision=="revise" else None)
    if decision=="revise":
        import research
        trace["route_snapshot"]=packet
        trace["brief_snapshot"]=research.build(packet,c.docs)
    c.save("runner-traces/tr-"+ref,trace)
    run = w.read(c.h/("trusted-runs/"+ref+".json"))
    run["trace_sha256"] = w.digest(trace)
    c.save("trusted-runs/"+ref,run)
    c.cat["research_runs"] = {"v1":[*prior,ref]}
    c.save("catalog/test",c.cat)
    return packet,w.digest(run)

class Research(unittest.TestCase):
    def setUp(self):
        self.c = cases.Routes("test_plan_alone_does_not_offer_choices")
        self.c.setUp()
        self.addCleanup(self.c.doCleanups)
        stage(self.c)

    def test_unsupported_research_held_before_media(self):
        c = self.c
        c.docs["analytics"]["channel"]["engagement"]["periodTotals"]["saves"] = None
        c.update_doc("analytics")
        c.pin()
        with patch.object(w, "media", side_effect=AssertionError("no inspection")), self.assertRaisesRegex(ValueError, "goal metric"):
            c.call("route")

    def test_no_self_asserted_pass_before_generation(self):
        c = self.c
        c.docs["brief"]["research_passed"] = True
        c.update_doc("brief")
        c.pin()
        packet = c.call("route")
        c.receipt(packet,"editor",w.digest(c.p),"author","test-editor","test-e")
        with patch.object(w, "media", side_effect=AssertionError("no probe before QC")), self.assertRaisesRegex(ValueError, "independent research"):
            c.call("prepare")

    def test_prepare_requires_bound_brief_even_for_signed_plan(self):
        c = self.c
        packet,_ = checked(c)
        c.receipt(packet,"editor",w.digest(c.p),"author","test-editor","test-e")
        with patch.object(w,"media",return_value=FACTS),self.assertRaisesRegex(ValueError,"reviewed brief"):
            c.call("prepare")

    def test_stale_conflicting_and_cross_lane_data(self):
        c = self.c
        import copy
        prior = c.docs["analytics"]
        for problem in ("stale","paid","duplicate","foreign","wrong-owner","missing"):
            a = c.docs["analytics"] = copy.deepcopy(prior)
            if problem == "stale":
                a["channel"]["engagement"]["checked"] = "2020-01-01T12:00:00Z"
            if problem == "paid":
                a["feed"] = "media"
            if problem == "duplicate":
                a["channel"]["posts"]["rows"] *= 2
            if problem == "foreign":
                a["tags"]["post-"+"a"*16] = ["unknown"]
            if problem == "wrong-owner":
                a["owner"] = "another"
            if problem == "missing":
                a["channel"].pop("engagement")
            c.update_doc("analytics")
            c.pin()
            with self.subTest(problem=problem), self.assertRaises(ValueError):
                c.call("route")

    def test_unrelated_research_predecessor_cannot_seed_a_pass(self):
        c=self.c
        checked(c,ref="returned",decision="revise")
        trace=w.read(c.h/"runner-traces/tr-returned.json")
        run=w.read(c.h/"trusted-runs/returned.json")
        trace.update(route_sha256="f"*64,skill_reads={},context_reads={})
        run.update(route_sha256=trace["route_sha256"],trace_sha256=w.digest(trace),
                   observed_skill_reads={},observed_context_reads={})
        c.save("runner-traces/tr-returned",trace)
        c.save("trusted-runs/returned",run)
        c.docs["brief"]["strategy"]["hypothesis"]="Check the doorway as the opener."
        c.update_doc("brief")
        c.pin()
        packet,_=checked(c,prior=["returned"],resolves=w.digest(run))
        c.p["research_sha256"]=packet["research_sha256"]
        for concept in c.p["concepts"]:concept["creative_tags"]=["landmark"]
        c.save("jobs/test/plans/v1",c.p)
        c.cat["versions"]["v1"]=w.digest(c.p)
        c.save("catalog/test",c.cat)
        c.receipt(packet,"editor",w.digest(c.p),"author","test-editor","test-e")
        with patch.object(w,"media",return_value=FACTS), self.assertRaisesRegex(ValueError,"binding mismatch"):
            c.call("prepare")

    def test_research_correction_and_separation(self):
        c = self.c
        _, rejected = checked(c, ref="returned",decision="revise")
        with self.assertRaisesRegex(ValueError,"needs correction"):
            c.call("prepare")
        c.docs["brief"]["strategy"]["hypothesis"] = "Test a door sign as the opener."
        c.update_doc("brief")
        c.pin()
        packet,_ = checked(c, prior=["returned"], resolves=rejected)
        c.p["research_sha256"] = packet["research_sha256"]
        for concept in c.p["concepts"]:
            concept["creative_tags"] = ["landmark"]
        c.save("jobs/test/plans/v1",c.p)
        c.cat["versions"]["v1"] = w.digest(c.p)
        c.save("catalog/test",c.cat)
        for principal in ("fact-checker","test-editor"):
            c.receipt(packet,"editor",w.digest(c.p),"author",principal,"test-e")
            if principal == "fact-checker":
                with self.assertRaisesRegex(ValueError,"independent research"):
                    c.call("prepare")
            else:
                with patch.object(w,"media",return_value=FACTS):
                    self.assertEqual(c.call("prepare")["state"],"awaiting_selection")
        c.cat["research_runs"]["v1"] *= 2
        c.save("catalog/test",c.cat)
        with self.assertRaisesRegex(ValueError,"two retries"):
            c.call("prepare")

    def test_packet_stdin_from_fixture_without_identity_claims(self):
        import fixture
        c = self.c
        made = fixture.make(c.j/"sources")
        assets = made["sources"]
        c.docs["shoot"].update(assets={x["id"]:x["sha256"] for x in assets},
                               files={x["id"]:x["file"] for x in assets})
        c.docs["rights"]["assets"] = {x["id"]:dict(sha256=x["sha256"],private_edit=True,uses=["review"]) for x in assets}
        for kind in ("shoot","rights"):
            c.update_doc(kind)
        c.pin()
        packet,_ = checked(c)
        def run():
            return json.loads(subprocess.run([sys.executable,str(Path(dispatch.__file__)),str(c.h)],
                input=json.dumps(dict(work_id="test",version="v1",op="inspect-sources")),
                text=True,capture_output=True,check=True).stdout)
        result = run()
        self.assertEqual(result,run())
        doc = w.read(c.j/"producer-packets"/result["packet_sha256"]/"packet.json")
        self.assertEqual(w.digest(doc),result["packet_sha256"])
        brief = doc["creative_brief"]
        self.assertEqual(packet["research_sha256"],w.digest(brief))
        self.assertEqual(brief["evidence"]["current"]["shares"],0)
        self.assertIsNone(brief["learning_ledger"][0]["observed"]["shares"])
        self.assertEqual(result["stills"],9)
        self.assertFalse(result["publication_authorized"] or result["model_invoked"])
        print("Synthetic inspect-sources", result["packet_sha256"], result["state"], flush=True)
        (c.h/"runner-traces/tr-qc.json").unlink()
        with self.assertRaises(ValueError):
            c.call("inspect-sources")

    def test_paid_activity_is_separate_and_never_organic_evidence(self):
        c = self.c
        a = c.docs["analytics"]
        a["paid_context"] = dict(source_ref="analytics/media", revision="4",
            checked=a["checked"], period="Dec 1-23", active_configured=4,
            active_with_impressions=1, active_impressions_unknown=3)
        c.update_doc("analytics")
        c.pin()
        packet = c.call("route")
        from research import build
        output = build(packet, c.docs)
        self.assertEqual(output["paid_context"]["active_configured"], 4)
        self.assertEqual(output["evidence"]["current"]["saves"], 12)
        a["paid_context"]["active_with_impressions"] = 5
        c.update_doc("analytics")
        c.pin()
        with self.assertRaisesRegex(ValueError,"paid"):
            c.call("route")

    def test_review_cap_and_rights_gate(self):
        import review_state
        old = dict(state="needs_changes",creative_retries=2,critic_reference="review")
        event = dict(resolution=dict(review_event="review",owner="editor",summary="Shorten second beat."))
        with self.assertRaisesRegex(ValueError,"retry"):
            review_state.resolution(event,old)
        old.update(state="rights_hold")
        with self.assertRaisesRegex(ValueError,"rights hold"):
            review_state.resolution(event,old)

    def test_historical_metrics_cannot_be_freshened_by_feed_timestamp(self):
        c = self.c
        data = c.docs["analytics"]
        data["asOf"] = "2020-01-01T00:00:00Z"
        c.update_doc("analytics")
        c.pin()
        with self.assertRaisesRegex(ValueError, "stale"):
            c.call("route")

    def test_mismatched_prior_window_cannot_drive_a_comparison(self):
        c = self.c
        data = c.docs["analytics"]
        data["priorPeriod"] = data["period"]
        c.update_doc("analytics")
        c.pin()
        with self.assertRaisesRegex(ValueError, "prior window"):
            c.call("route")

    def test_projection_from_existing_writer_strips_unrelated_fields(self):
        import research
        a = self.c.docs["analytics"]
        ch = a["channel"]
        ch["posts"]["rows"][0]["caption"] = "DO NOT COPY"
        growth = {k:a[k] for k in ("version","asOf","timezone","period","priorPeriod")}
        growth["channels"] = [ch,dict(platform="facebook",topic="DO NOT COPY")]
        source = dict(id="north", organic=dict(growth=growth), inbox="DO NOT COPY")
        view = research.project(source,12,a["checked"],a["tags"])
        self.assertNotIn("DO NOT COPY", json.dumps(view))
        self.assertEqual(view["channel"]["engagement"]["periodTotals"]["saves"],12)
        self.assertEqual(view["revision"],"12")
        with self.assertRaises(ValueError):
            research.project(dict(source,id="other"),12,a["checked"],{})
        growth["channels"].append(ch)
        with self.assertRaises(ValueError):
            research.project(source,12,a["checked"],{})
