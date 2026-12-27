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
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            src = base/"generated"
            test_owner.study(src)
            home = test_portable.profile(base, "north")
            with patch.object(workspace, "HOME", home):
                c, driver = test_owner.setup_shoot(src, w.read(src/"study.json"))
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
            self.assertFalse(any((home/"trusted-events").iterdir()))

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
            c.receipt(packet, "research", packet["research_sha256"], "qc", "researcher", "run-qc")
            trace = w.read(home/"runner-traces/tr-qc.json")
            trace["research_checks"] = dict(work_id=c.job, version="v1", decision="pass",
                dimensions=dict.fromkeys(("source","goal","scope","voice","limitations"),"PASS"))
            c.save("runner-traces/tr-qc", trace)
            run = w.read(home/"trusted-runs/qc.json")
            c.save("trusted-runs/qc", dict(run, trace_sha256=w.digest(trace)))
            c.cat["research_runs"]["v1"] = ["qc"]
            c.save("catalog/"+c.job, c.cat)
            inspected = dispatch("inspect-drive-sources")
            self.assertEqual(inspected["stills"], 9)
            self.assertEqual(inspected, dispatch("inspect-drive-sources"))
            self.exercise_delivery(home, c, packet, dispatch)
            for entry in home.rglob("*"):
                self.assertEqual(entry.stat().st_mode & 0o777, 0o700 if entry.is_dir() else 0o600)
            after = w.read(drop/"after.json")
            after["listing"]["files"][0]["can_download"] = False
            w.save(drop/"after.json", after)
            cli(*stage, ok=False)
            self.assertFalse((home/"drive-batches"/(c.job+".json")).exists())
            dispatch("inspect-drive-sources", False)

    def exercise_delivery(self, home, c, packet, dispatch):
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
        w.save(c.j/"plans/v1.json", plan)
        c.cat["versions"]["v1"] = pin
        c.cat["editor_runs"]["v1"] = "editor"
        c.receipt(packet, "editor", pin, "editor", "synthetic-editor", "edit-run")
        c.save("catalog/"+c.job, c.cat)
        w.save(path, dict(transcript, reviewed=False, review_reference=None))
        dispatch("prepare", False)
        w.save(path, transcript)
        self.assertEqual(len(dispatch("prepare")["choices"]), 3)
        self.assertFalse(any((home/"trusted-events").iterdir()))

        def event(op, **fields):
            c.save("trusted-events/"+op, dict(work_id=c.job, version="v1", op=op, plan_sha256=pin, **fields))
            return dispatch(op, event_id=op)

        result = event("select", selection=dict(actor="operator-north", plan_sha256=pin,
                       concept="place-first", decision="select-for-private-draft",
                       source_reference="synthetic selection only"))
        sha = result["render_sha256"]
        checks = dict(render_sha256=sha, continuous_sound_on=True, muted_opening=True, phone_size=True,
                      decoded_full_export=True, verdict="READY FOR OWNER REVIEW", creative=findings(),
                      dimensions=dict.fromkeys(("story","visuals","pacing","audio","text-accessibility",
                                                "factual-alignment","technical-integrity"), "PASS"))
        c.receipt(packet, "critic", sha, "critic", "synthetic-critic", "critic-run", checks)
        event("review", render_sha256=sha, role="independent-critic", disposition="pass",
              run_ref="critic", evidence=["Simulated test only"])
        done = event("deliver", render_sha256=sha, role="private-owner", destination="owner-private-review")
        self.assertEqual(done, dispatch("deliver", event_id="deliver"))
        self.assertEqual(w.sha(c.j/"delivery"/(sha+".mp4")), sha)
        item = w.read(home/"state"/c.job/"v1.json")["deliverable"]
        self.assertEqual(done["deliverable_ref"]["sha256"], w.digest(item))
        self.assertEqual(item["concept"], "place-first")
        self.assertEqual(item["recipe"], "detail-reveal")
        self.assertEqual(dispatch("route"), packet)
