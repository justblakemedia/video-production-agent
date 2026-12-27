"""Real stdin acceptance. Only generated charts and explicit fixture decisions."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import fixture
import cut_engine as w


class Revision(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.host = Path(tmp.name)
        self.job = self.host / "jobs/paper"
        self.job.mkdir(mode=0o700, parents=True)
        for folder in ("catalog", "trusted-events", "jobs/paper/plans"):
            (self.host / folder).mkdir()
        self.plan = fixture.make(self.job / "sources")
        self.catalog = dict(mode="synthetic", versions={}, client_id=self.plan["client"])

    def stage(self, v, plan):
        w.save(self.job / f"plans/{v}.json", plan)
        self.catalog["versions"][v] = w.digest(plan)
        w.save(self.host / "catalog/paper.json", self.catalog)
        return self.call("prepare", v)

    def call(self, op, v, event=None, error=None):
        request = dict(op=op, work_id="paper", version=v)
        if event:
            request["event_id"] = op + "-" + v
            w.save(self.host / "trusted-events" / (request["event_id"] + ".json"),
                   dict(request, plan_sha256=self.catalog["versions"][v], **event))
        p = subprocess.run([sys.executable, str(Path(__file__).with_name("dispatch.py")), self.host],
                           input=json.dumps(request), text=True, capture_output=True)
        if error:
            self.assertNotEqual(p.returncode, 0)
            self.assertIn(error, p.stderr)
            return
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def choose(self, v, prior=None, error=None, **extra):
        sel = dict(actor="fixture-reviewer", concept="place-first", decision="select-for-private-draft",
                   source_reference="Simulated owner, generated geometry only",
                   plan_sha256=self.catalog["versions"][v], **extra)
        event = dict(selection=sel)
        if prior:
            event.update(prior_version=prior, prior_render_sha256=self.row(prior)["render_sha256"])
        return self.call("revise" if prior else "select", v, event, error)

    def row(self, v):
        return w.read(self.host / f"state/paper/{v}.json")

    def render(self, v):
        return self.job / "renders" / self.row(v)["render_id"]

    def receipt(self, v):
        return w.read(self.render(v) / "receipt.json")

    def test_changed_middle_reuses_exact_neighbors_and_rejects_corruption(self):
        self.stage("a", self.plan)
        self.choose("a")
        first = self.receipt("a")["scenes"]
        self.assertEqual([s["reused"] for s in first], [False]*3)
        changed = copy.deepcopy(self.plan)
        changed["concepts"][0]["cuts"][1]["out"] = 2.2
        self.stage("b", changed)
        result = self.choose("b", "a")
        second = self.receipt("b")["scenes"]
        self.assertEqual([s["reused"] for s in second], [True, False, True])
        for i in (0, 2):
            self.assertEqual(dict(first[i], reused=True), second[i])
        self.assertNotEqual(first[1]["key"], second[1]["key"])
        self.assertEqual(result, self.choose("b", "a"))
        self.assertEqual(self.receipt("b")["scenes"], second)
        changed["revision"] = "c"
        self.stage("c", changed)
        scene = self.job / "renders/.scenes" / first[0]["key"]
        (scene / "audio.raw").write_bytes(b"bad")
        self.choose("c", "b", error="scene cache drift")
        self.assertEqual(self.row("c")["state"], "awaiting_selection")

    def test_finish_requires_exact_rough_storyboard_and_own_review(self):
        self.stage("a", self.plan)
        self.choose("a")
        board = self.call("storyboard", "a")
        self.assertEqual(board["rough_sha256"], self.row("a")["render_sha256"])
        self.assertEqual([c["start_sample"] for c in board["beats"]], [0, 144000, 288000])
        self.assertEqual([c["frames"] for c in board["beats"]], [90]*3)
        self.assertEqual(self.receipt("a")["media"]["width"], 720)
        lock = board["storyboard_sha256"]
        final = dict(self.plan, export_profile="finish-1080", revision="hd")
        self.stage("hd", final)
        self.choose("hd", "a", error="storyboard lock")
        self.choose("hd", "a", storyboard_sha256="0"*64, error="storyboard lock")
        other = copy.deepcopy(final)
        other["concepts"][0]["cuts"][1]["overlay"] = "Changed"
        self.stage("drift", other)
        self.choose("drift", "a", storyboard_sha256=lock, error="rough cut changed")
        result = self.choose("hd", "a", storyboard_sha256=lock)
        self.assertEqual(result["state"], "awaiting_critic")
        self.assertFalse(result["publication_authorized"])
        self.assertEqual(result, self.choose("hd", "a", storyboard_sha256=lock))
        r = self.receipt("hd")
        self.assertFalse(any(s["reused"] for s in r["scenes"]))
        self.assertEqual((r["media"]["width"], r["media"]["height"]), (1080, 1920))
        self.assertEqual(r["audio_timeline"], self.receipt("a")["audio_timeline"])
        self.assertEqual(r["audio_timeline"]["presentation_samples"], 432000)
        self.assertEqual(r["audio_timeline"]["internal_encoded_seams"], 0)
        for v in ("a", "hd"):
            mp4 = self.render(v) / "draft.mp4"
            w.run("ffmpeg", "-v", "error", "-xerror", "-i", str(mp4), "-map", "0", "-f", "null", "-")
            self.assertEqual(w.sha(mp4), self.row(v)["render_sha256"])
        def audio(v):
            return w.run("ffmpeg", "-v", "error", "-i", str(self.render(v)/"draft.mp4"),
                         "-map", "0:a", "-f", "s16le", "-")
        self.assertEqual(audio("a"), audio("hd"))
        self.call("storyboard", "a", error="current rough")

    def test_undo_trim_is_a_new_version_and_never_a_selection(self):
        self.stage("a", self.plan)
        old = self.choose("a")["render_sha256"]

        def edit(name, op, start, target, error=None, **fields):
            r = self.row(start)
            event = dict(op=op, work_id="paper", prior_version=start, target_version=target,
                         prior_plan_sha256=r["plan_sha256"], prior_render_sha256=r["render_sha256"],
                         concept="place-first", role="private-editor",
                         source_reference="Synthetic test note at 4s", **fields)
            w.save(self.host / f"trusted-events/{name}.json", event)
            p = subprocess.run([sys.executable, str(Path(__file__).with_name("trim_candidate.py")),
                                self.host], input=json.dumps(dict(work_id="paper", event_id=name)),
                               capture_output=True, text=True)
            if error:
                self.assertNotEqual(p.returncode, 0)
                self.assertIn(error, p.stderr)
                return
            self.assertEqual(p.returncode, 0, p.stderr)
            self.catalog = w.read(self.host/"catalog/paper.json")
            return json.loads(p.stdout)

        edit("shorten", "stage-tail-trim", "a", "b", cut_index=1, asset="s1", source_in_ms=200,
             source_out_ms=3200, trim_tail_ms=1000, retained_observation=None)
        self.call("prepare", "b")
        self.choose("b", "a")
        edit("undo", "stage-restore-trim", "b", "c", trim_event_id="shorten")
        self.assertTrue(self.call("history", "b")["current"])
        self.assertEqual(self.call("prepare", "c")["state"], "awaiting_selection")
        self.assertEqual(self.choose("c", "b")["render_sha256"], old)
        self.assertTrue(all(s["reused"] for s in self.receipt("c")["scenes"]))
        self.assertEqual(self.row("c")["state"], "awaiting_critic")
        self.assertEqual(w.sha(self.render("a") / "draft.mp4"), old)
        edit("late", "stage-restore-trim", "b", "d", error="stale", trim_event_id="shorten")

    def test_cache_never_grants_source_access(self):
        self.stage("a", self.plan)
        self.choose("a")
        path = self.job / "sources/s0.mp4"
        original = path.read_bytes()
        path.write_bytes((self.job / "sources/s1.mp4").read_bytes())
        self.choose("a", error="source changed")
        path.write_bytes(original)
        for use in ("not-organic", ["organic", "organic"], ["organic", "not-cleared"]):
            bad = copy.deepcopy(self.plan)
            bad["sources"][0]["allowed_uses"] = use
            w.save(self.job / "plans/b.json", bad)
            self.catalog["versions"]["b"] = w.digest(bad)
            w.save(self.host / "catalog/paper.json", self.catalog)
            self.call("prepare", "b", error="usage not cleared")
        path.rename(path.with_suffix(".mov"))
        path.symlink_to(path.with_suffix(".mov"))
        self.choose("a", error="symlink")

    def test_changed_receipt_cannot_become_storyboard_or_replay(self):
        self.stage("a", self.plan)
        self.choose("a")
        receipt = self.receipt("a")
        receipt["scenes"][0]["reused"] = True
        w.save(self.render("a") / "receipt.json", receipt)
        self.call("storyboard", "a", error="render receipt drift")
        self.choose("a", error="render receipt drift")

    def test_rewritten_cache_manifest_cannot_substitute_different_pixels(self):
        self.stage("a", self.plan)
        self.choose("a")
        first = self.receipt("a")["scenes"]
        cache = self.job / "renders/.scenes"
        entry = cache / first[0]["key"]
        picture = entry / "picture.mp4"
        picture.write_bytes((cache / first[1]["key"] / "picture.mp4").read_bytes())
        meta = w.read(entry / "manifest.json")
        meta["video_sha256"] = w.sha(picture)
        w.save(entry / "manifest.json", meta)
        self.stage("b", dict(self.plan, revision="b"))
        self.choose("b", "a", error="scene cache drift")

    def test_fractional_boundary_and_reissued_grant_are_separate_keys(self):
        self.stage("a", self.plan)
        self.choose("a")
        shifted = copy.deepcopy(self.plan)
        shifted["concepts"][0]["cuts"][0]["out"] -= .01
        self.stage("b", shifted)
        self.choose("b", "a")
        scenes = self.receipt("b")["scenes"]
        self.assertEqual([s["phase"] for s in scenes], [0, -480, -480])
        self.assertFalse(any(s["reused"] for s in scenes))
        self.assertEqual(self.receipt("b")["audio_timeline"]["presentation_samples"], 432000)
        shifted["sources"][0]["rights_reference"] = "Second generated-only grant"
        self.stage("c", shifted)
        self.choose("c", "b")
        self.assertFalse(any(s["reused"] for s in self.receipt("c")["scenes"]))

    def test_export_proof_uses_actual_frames_and_cannot_approve(self):
        # A silent black source despite an original-audio edit. The final held shot is intentional.
        src = self.job/"sources"
        w.ff("-f","lavfi","-i","color=black:s=180x320:r=30:d=4",
             "-f","lavfi","-i","anullsrc=r=48000:cl=stereo:d=4","-c:v","libx264",
             "-c:a","aac",src/"black.mp4")
        self.plan["sources"][0].update(file="black.mp4",sha256=w.sha(src/"black.mp4"))
        first,middle,last=self.plan["concepts"][0]["cuts"]
        first.update(out=1.7,overlay="",speech=True,captions=[{"in":.2,"out":1.2,"text":"Synthetic cue"}])
        middle.update(out=1.2)
        last.update(out=1.2,hold_last=.8,sound="silent")
        self.stage("a", self.plan)
        self.choose("a")
        original=self.row("a")
        proof=self.call("inspect-export","a")
        self.assertFalse(proof["publication_authorized"])
        self.assertEqual(proof["state"],"needs_human_review")
        self.assertEqual(proof["render_sha256"],original["render_sha256"])
        folder=self.job/"review-evidence"/proof["evidence_id"]
        self.assertEqual(w.sha(folder/"proof.jpg"),proof["sheet_sha256"])
        self.assertEqual(w.read(folder/"report.json"),proof)
        self.assertEqual(proof["frames"],[0,5,6,35,36,44,45,74,75,104,105,128])
        self.assertEqual([(c["start_frame"],c["end_frame_exclusive"]) for c in proof["captions"]],[(6,36)])
        self.assertEqual(proof["graphics"]["safe_rect"], [44,190,604,832])
        self.assertEqual(proof["graphics"], self.receipt("a")["graphics"])
        # Independent pixel readback. Text is the only bright object on this black shot.
        pixels=w.run("ffmpeg","-v","error","-i",str(self.render("a")/"draft.mp4"),
                     "-vf","crop=560:200:44:632,scale=160:50","-frames:v","45",
                     "-pix_fmt","gray","-f","rawvideo","-")
        self.assertEqual([n for n in range(45) if max(pixels[n*8000:(n+1)*8000])>100],list(range(6,36)))
        forbidden=w.run("ffmpeg","-v","error","-i",str(self.render("a")/"draft.mp4"),
                        "-vf","drawbox=x=44:y=190:w=560:h=642:color=black:t=fill,scale=360:640",
                        "-frames:v","45","-pix_fmt","gray","-f","rawvideo","-")
        self.assertLess(max(forbidden),60)
        flags={(e["kind"],e["planned"]) for e in proof["intervals"]}
        self.assertTrue({("black",False),("silence",False),("freeze",False),
                         ("silence",True),("freeze",True)} <= flags,proof["intervals"])
        self.assertTrue(-70<proof["integrated_lufs"]<0)
        self.assertTrue(-70<proof["true_peak_dbtp"]<0)
        self.assertEqual(self.row("a"),original)
        self.assertEqual(self.call("inspect-export","a"),proof)
        (folder/"proof.jpg").write_bytes(b"changed")
        self.call("inspect-export","a",error="evidence drift")
        (src/"black.mp4").write_bytes(b"withdrawn")
        self.call("inspect-export","a",error="source changed")
