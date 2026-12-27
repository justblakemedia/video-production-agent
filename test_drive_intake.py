"""Synthetic, offline connector through both CLIs and the private research gate."""
import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import cut_engine as w
import drive_batch as batch
import test_owner
import test_portable
import workspace

HERE = Path(__file__).resolve().parent


class Intake(unittest.TestCase):
    def test_local_drop_to_inspected_packet(self):
        self.exercise_intake(solo=False)

    def test_solo_drop_to_private_delivery(self):
        self.exercise_intake(solo=True)

    def approve(self, home, *args, confirmed=True, ok=True):
        cmd = [sys.executable, HERE/"owner_approve.py"]
        if confirmed:
            cmd += ["--confirm-owner-decision"]
        result = subprocess.run([*cmd, *args], env=dict(os.environ,CUTDESK_HOME=str(home)),
                                text=True, capture_output=True)
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        if ok:
            receipt = json.loads(result.stdout)
            self.assertEqual(receipt["origin"], "solo-owner-chat")
            self.assertFalse(receipt["publication_authorized"])
            return w.read(home/"trusted-events"/(receipt["event_id"]+".json"))

    def exercise_intake(self, solo):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            src = base/"generated"
            test_owner.study(src)
            home = test_portable.profile(base, "north")
            profile = w.read(home/"profile.json")
            w.save(home/"profile.json", dict(profile, mode="solo-operator" if solo else "strict-host"))
            (home/"context/imports").mkdir(parents=True)
            (home/"trusted-events").mkdir()
            (home/"context/imports/captions.txt").write_text("Paper studies. Paper shapes.")
            def brand(*args):
                return json.loads(subprocess.check_output(
                    [sys.executable,HERE/"brand_bootstrap.py",*args],
                    env=dict(os.environ,CUTDESK_HOME=str(home)),text=True))
            refs = [dict(post_id=f"ref{i}",duration_seconds=12,shot_count=4+i,caption_words=16,
                         format="a-roll-spine-plus-broll",hook="question",caption_placement="lower",
                         audio_mix="native-ig-audio",views=None if i==1 else 500+i) for i in range(3)]
            w.save(home/"context/imports/style.json",refs)
            brand("draft","--posts","captions.txt","--style-export","style.json")
            draft = w.read(home/"context/brand_kit.json")
            draft["visual"]["preset"] = "center"
            draft["voice"]["tone"] = "Direct"
            w.save(home/"context/brand_kit.json",draft)
            kit = brand("preview")["brand_kit_sha256"]
            if solo:
                self.approve(home, "approve-brand-kit", "brand", kit, confirmed=False, ok=False)
                self.assertFalse(any((home/"trusted-events").iterdir()))
                event = self.approve(home, "approve-brand-kit", "brand", kit)
                self.approve(home, "approve-brand-kit", "brand", "0"*64, ok=False)
                self.assertEqual(event, w.read(home/"trusted-events/brand.json"))
            else:
                self.approve(home, "approve-brand-kit", "brand", kit, ok=False)
                host_event = dict(op="approve-brand-kit",operator="operator-north",
                    tenant="north",project="studio-north",brand_kit_sha256=kit,decision="approve-private-review")
                w.save(home/"trusted-events/brand.json", dict(host_event, origin="solo-owner-chat"))
                with self.assertRaises(subprocess.CalledProcessError):
                    brand("activate", "brand")
                w.save(home/"trusted-events/brand.json", host_event)
            brand("activate","brand")
            with patch.object(workspace, "HOME", home):
                c, driver = test_owner.setup_shoot(src, w.read(src/"study.json"),kit)
            # setup_shoot leaves an uncatalogued template. Start with no operator plan.
            self.assertFalse(c.cat["versions"])
            (c.j/"plans/v1.json").unlink()
            drop = home/"intake"/"shoot"
            files = drop/"files"
            drop.mkdir(parents=True)
            binding = c.docs["shoot"]["drive_batch"]["binding"]
            w.save(drop/"assignment.json", dict(binding=binding, docs=c.docs))
            for phase in ("before", "after"):
                event, folder, listing = driver.observe(binding, driver.files)
                w.save(drop/(phase+".json"), dict(event=event, folder=folder, listing=listing))

            def cli(*args, ok=True):
                result = subprocess.run([sys.executable, HERE/"drive_intake.py", *args],
                        env=dict(os.environ, CUTDESK_HOME=str(home)), text=True, capture_output=True)
                self.assertEqual(result.returncode == 0, ok, result.stderr)
                answer = json.loads(result.stdout)
                self.assertFalse(answer["publication_authorized"])
                return answer

            candidate = cli("manifest", "shoot")
            self.assertRegex(candidate["job_id"], "^desk-[a-f0-9]{28}$")
            self.assertEqual(candidate["job_id"], c.job)
            if solo:
                ready = self.approve(home, "approve-intake", "ready", candidate["manifest_sha256"],
                             binding["assignment_id"], "owner@example.test")
                c.docs["shoot"]["drive_batch"]["seal"] = dict(
                    origin="solo-owner-chat", event_id="ready", event_sha256=w.digest(ready))
                shoot_pin = w.digest(c.docs["shoot"])
                c.idx["objects"]["shoot"] = shoot_pin
                c.sc["inputs"]["shoot"]["sha256"] = shoot_pin
                c.cat["routing"]["v1"] = w.digest(c.sc)
                c.save("context/objects/shoot", c.docs["shoot"])
                c.save("context/current", c.idx)
                c.save("jobs/"+c.job+"/route/v1", c.sc)
                c.save("catalog/"+c.job, c.cat)
                w.save(drop/"assignment.json", dict(binding=binding, docs=c.docs))
            self.assertFalse((c.j/"sources").exists())
            files.mkdir()
            for fid, asset in driver.files.items():
                path = files/fid
                shutil.copyfile(src/asset["file"], path)
                stamp = batch.instant("2026-01-01T11:00:00Z").timestamp()
                os.utime(path, (stamp, stamp))
            stage = ("stage", "shoot", c.job, "v1")
            first = drop/"before.json"
            original = w.read(first)
            for updates in (dict(size=2), dict(can_download=False), dict(sha256_checksum=None),
                            dict(modified_time="2026-01-01T11:00:01Z")):
                changed = copy.deepcopy(original)
                changed["listing"]["files"][0].update(updates)
                w.save(first, changed)
                cli(*stage, ok=False)
                self.assertFalse((c.j/"sources").exists())
            w.save(first, original)
            after = w.read(drop/"after.json")
            w.save(drop/"after.json", original)
            cli(*stage, ok=False)
            self.assertFalse((c.j/"sources").exists())
            w.save(drop/"after.json", after)
            result = cli(*stage)
            self.assertEqual(result["manifest_sha256"], candidate["manifest_sha256"])
            self.assertEqual(result, cli(*stage))
            self.assertEqual(result["verified_sources"], 3)
            self.assertEqual({p.stem for p in (home/"trusted-events").iterdir()},
                             {"brand", "ready"} if solo else {"brand"})

            def dispatch(op, ok=True, **fields):
                r = test_portable.invoke(home, home, op, work_id=c.job, version="v1", **fields)
                self.assertEqual(r.returncode == 0, ok, r.stderr)
                answer = json.loads(r.stdout)
                self.assertFalse(answer["publication_authorized"])
                if not ok:
                    self.assertEqual(answer["state"], "held")
                return answer

            dispatch("inspect-drive-sources", False)
            packet = dispatch("route")
            self.assertEqual(packet["visual_style"],"approved-kit-pending-export-check")
            self.record_run(c,packet,"research",packet["research_sha256"],
                            dict(work_id=c.job,version="v1",decision="pass",dimensions=dict.fromkeys(
                                ("source","goal","scope","voice","limitations"),"PASS")))
            inspected = dispatch("inspect-drive-sources")
            self.assertEqual(inspected["stills"], 9)
            brief = w.read(c.j/"producer-packets"/inspected["packet_sha256"]/"packet.json")["creative_brief"]
            self.assertEqual(brief["style_profile"]["shot_seconds_range"],[2,3])
            self.assertIsNone(brief["style_profile"]["views_by_post"]["ref1"])
            self.assertEqual(brief["brand_kit"]["voice"]["tone"],"Direct")
            self.assertNotIn("Paper studies.",json.dumps(brief))
            self.assertEqual(inspected, dispatch("inspect-drive-sources"))
            self.exercise_delivery(home, c, packet, dispatch, solo)
            for entry in home.rglob("*"):
                self.assertEqual(entry.stat().st_mode & 0o777, 0o700 if entry.is_dir() else 0o600)
            after = w.read(drop/"after.json")
            after["listing"]["files"][0]["can_download"] = False
            w.save(drop/"after.json", after)
            cli(*stage, ok=False)
            self.assertFalse((home/"drive-batches"/(c.job+".json")).exists())
            dispatch("inspect-drive-sources", False)

    def record_run(self, c, packet, role, artifact, output, playback=None):
        """Synthetic host only. The CLI may never manufacture these observations."""
        folder = c.j/"runner-outputs"
        folder.mkdir(exist_ok=True)
        path = folder/(role+".json")
        w.save(path, output)
        event = dict(op="attest-run", operator="operator-north", work_id=c.job, version="v1",
                     role=role, principal="synthetic-"+role, run_id=role, trace_id="trace-"+role,
                     isolated_context=True, route_sha256=w.digest(packet), artifact_sha256=artifact,
                     output_sha256=w.digest(output),
                     skill_reads={k:v["blob"] for k,v in packet["role_packets"][role].items()},
                     context_reads={k:v["sha256"] for k,v in packet["inputs"].items()})
        if playback is not None:
            event["playback"] = playback
        auth = c.h/"trusted-events"/("attest-"+role+".json")
        def run(ok=False):
            before = {p.name:w.sha(p) for p in auth.parent.iterdir()}
            r = subprocess.run([sys.executable,HERE/"host_receipt.py","attest-"+role],
                    env=dict(os.environ,CUTDESK_HOME=str(c.h)),text=True,capture_output=True)
            self.assertEqual(r.returncode==0,ok,r.stdout+r.stderr)
            self.assertEqual(before,{p.name:w.sha(p) for p in auth.parent.iterdir()})
            result = json.loads(r.stdout)
            self.assertFalse(result["publication_authorized"])
            return result
        run()
        for bad in [dict(origin="solo-owner-chat"), dict(skill_reads={}),dict(isolated_context=False),dict(output_sha256="f"*64),
                    *([dict(principal="synthetic-editor"), dict(run_id="editor"), dict(playback={})] if role=="critic" else [])]:
            w.save(auth,dict(event,**bad))
            run()
            self.assertFalse((c.h/f"trusted-runs/{role}.json").exists())
            self.assertFalse((c.h/f"runner-traces/trace-{role}.json").exists())
        w.save(auth,event)
        result = run(True)
        self.assertEqual(result["state"],"host-attested-not-identity-certified")
        self.assertEqual(result,run(True))
        original = (c.h/f"trusted-runs/{role}.json").read_bytes()
        w.save(auth,dict(event, principal="substitution"))
        run()
        self.assertEqual(original,(c.h/f"trusted-runs/{role}.json").read_bytes())
        w.save(auth,event)
        c.cat = w.read(c.h/"catalog"/(c.job+".json"))

    def exercise_delivery(self, home, c, packet, dispatch, solo):
        """Only the synthetic host in this test can issue these simulated decisions."""
        from test_benchmark import findings
        plan = c.p
        cut = plan["concepts"][0]["cuts"][0]
        asset = cut["asset"]
        transcript = dict(schema=1, work_id=c.job, version="v1", asset=asset,
                          source_sha256=c.docs["shoot"]["assets"][asset], reviewed=True,
                          review_reference="synthetic-tone-test", publication_authorized=False,
                          spans=[{"in":cut["in"], "out":cut["out"], "confidence":None,
                                  "text":"Test tone"}])
        folder = c.j/"transcripts/v1"
        folder.mkdir(parents=True)
        path = folder/(asset+".json")
        w.save(path, transcript)
        cue = json.loads(subprocess.check_output(
            [sys.executable, HERE/"transcribe.py", c.job, "v1", asset, "--cue", "0"],
            env=dict(os.environ, CUTDESK_HOME=str(home)), text=True))
        self.assertFalse(cue["publication_authorized"])
        cut.update(cue["cut"])
        plan["observations"][0].update(verbatim=cue["verbatim"], review_reference=cue["review_reference"])
        plan["observations"][0].pop("audio_observation")
        plan.update(research_sha256=packet["research_sha256"], transcript_sha256=cue["transcript_sha256"])
        pin = w.digest(plan)
        self.record_run(c,packet,"editor",pin,plan)
        w.save(path, dict(transcript, reviewed=False, review_reference=None))
        dispatch("prepare", False)
        w.save(path, transcript)
        self.assertEqual(len(dispatch("prepare")["choices"]), 3)
        self.assertEqual({p.stem for p in (home/"trusted-events").iterdir()},
                         {"brand","attest-editor","attest-research"} | ({"ready"} if solo else set()))

        def event(op, **fields):
            c.save("trusted-events/"+op, dict(work_id=c.job, version="v1", op=op, plan_sha256=pin, **fields))
            return dispatch(op, event_id=op)

        selection = dict(actor="operator-north", plan_sha256=pin, concept="place-first",
                         decision="select-for-private-draft", source_reference="synthetic selection only")
        if solo:
            self.approve(home, "select-concept", "select", "0"*64, c.job, "v1", "place-first", ok=False)
            self.approve(home, "select-concept", "select", pin, c.job, "v1", "place-first")
            result = dispatch("select", event_id="select")
        else:
            c.save("trusted-events/select", dict(op="select", work_id=c.job, version="v1",
                   plan_sha256=pin, operator="operator-north", origin="solo-owner-chat", selection=selection))
            dispatch("select", False, event_id="select")
            result = event("select", selection=selection)
        sha = result["render_sha256"]
        if solo:
            self.approve(home, "approve-deliver", "deliver", sha, c.job, "v1")
            dispatch("deliver", False, event_id="deliver")
            self.assertFalse((c.j/"delivery").exists())
        layers = dispatch("inspect-export")["graphics"]["layers"]
        self.assertLess(next(layer["box"][3] for layer in layers if layer["kind"]=="caption"),740)
        checks = dict(render_sha256=sha, continuous_sound_on=True, muted_opening=True, phone_size=True,
                      decoded_full_export=True, verdict="READY FOR OWNER REVIEW", creative=findings(),
                      dimensions=dict.fromkeys(("story","visuals","pacing","audio","text-accessibility",
                                                "factual-alignment","technical-integrity"), "PASS"))
        playback = {k:checks.pop(k) for k in
                    ("continuous_sound_on","muted_opening","phone_size","decoded_full_export")}
        self.record_run(c,packet,"critic",sha,checks,playback)
        self.assertEqual(dispatch("history")["state"],"awaiting_critic")
        original = w.read(home/"catalog"/(c.job+".json"))
        c.save("catalog/"+c.job,dict(original,critic_runs={"v1":"other"}))
        c.save("trusted-events/review",dict(work_id=c.job,op="review",version="v1",plan_sha256=pin,
               render_sha256=sha,role="independent-critic",disposition="pass",
               run_ref="critic",evidence=["Simulated test only"]))
        dispatch("review",False,event_id="review")
        c.save("catalog/"+c.job,original)
        event("review", render_sha256=sha, role="independent-critic", disposition="pass",
              run_ref="critic", evidence=["Simulated test only"])
        c.save("catalog/"+c.job,dict(original,critic_runs={}))
        if not solo:
            c.save("trusted-events/deliver",dict(work_id=c.job,op="deliver",version="v1",plan_sha256=pin,
                   render_sha256=sha,role="private-owner",destination="owner-private-review"))
        dispatch("deliver",False,event_id="deliver")
        self.assertFalse((c.j/"delivery").exists())
        c.save("catalog/"+c.job,original)
        done = dispatch("deliver", event_id="deliver")
        self.assertEqual(done, dispatch("deliver", event_id="deliver"))
        self.assertEqual(w.sha(c.j/"delivery"/(sha+".mp4")), sha)
        item = w.read(home/"state"/c.job/"v1.json")["deliverable"]
        self.assertEqual(done["deliverable_ref"]["sha256"], w.digest(item))
        self.assertEqual(item["concept"], "place-first")
        self.assertEqual(item["recipe"], "detail-reveal")
        self.assertEqual(dispatch("route"), packet)
