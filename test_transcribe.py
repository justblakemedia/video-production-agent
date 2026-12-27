"""No speech model or network. Use a generated tone and deterministic word observations."""
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import cut_engine as w
import fixture
import host_route
import test_editorial
import workspace


class Transcript(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.home = Path(tmp.name)
        cls.job = cls.home/"jobs"/"sample"
        media = cls.job/"sources"
        source = fixture.make(media)["sources"][0]
        cls.path = media/source["file"]
        cls.asset = "visit"
        cls.pin = source["sha256"]
        cls.packet = dict(work_id="sample", version="v1", intent="organic", platform="instagram")
        cls.docs = dict(shoot=dict(assets={cls.asset:cls.pin}), rights=dict(assets={
            cls.asset:dict(sha256=cls.pin, private_edit=True, uses=["review"])}))

    def setUp(self):
        self.doc = dict(schema=1, work_id="sample", version="v1", asset=self.asset,
                        source_sha256=self.pin, reviewed=True, review_reference="operator-listen-1",
                        spans=[{"in":0,"out":2,"text":"Four sides","confidence":0.84}],
                        publication_authorized=False)

    def test_audio_to_draft_never_approves(self):
        import transcribe
        class Model:
            def transcribe(inner, audio, *, word_timestamps, task):
                self.assertTrue(word_timestamps)
                self.assertEqual(task, "transcribe")
                self.assertEqual(audio.read(4), b"RIFF")
                words = [SimpleNamespace(probability=p) for p in (0.84, 0.93)]
                return iter([SimpleNamespace(start=0, end=2, text=" Four sides", words=words)]), None
        draft = transcribe.draft(Model(), self.path, self.packet, self.asset, self.pin, 4)
        self.assertEqual(draft, dict(self.doc, reviewed=False, review_reference=None))
        with self.assertRaisesRegex(ValueError, "review"):
            transcribe.cue(draft, 0)

    def test_missing_model_does_not_install_or_invoke_provider(self):
        import transcribe
        with patch.dict(sys.modules, {"faster_whisper": None}), self.assertRaisesRegex(
                ValueError, "manual transcription"):
            transcribe.local_model()

    def test_schema_and_probability(self):
        import transcribe
        transcribe.validate(self.doc)
        for key, value in (("schema",True), ("publication_authorized",True), ("source_sha256","bad"),
                           ("review_reference"," "), ("spans",[]), ("spans", self.doc["spans"]*2)):
            with self.subTest(field=key), self.assertRaises(ValueError):
                transcribe.validate(dict(self.doc, **{key:value}))
        for key, value in (("confidence", True), ("confidence", -0.1), ("confidence", 1.1),
                           ("confidence", float("nan")), ("in", -1), ("out", float("inf")),
                           ("text",""), ("text","{override}")):
            with self.subTest(field=key, value=value), self.assertRaises(ValueError):
                transcribe.validate(dict(self.doc, spans=[dict(self.doc["spans"][0], **{key:value})]))
        self.doc["spans"][0].pop("confidence")
        with self.assertRaises(ValueError):
            transcribe.validate(self.doc)

    def test_unchanged_transcript_can_follow_a_locked_finish(self):
        import transcribe
        self.assertEqual(transcribe.content_pin(self.doc),
                         transcribe.content_pin(dict(self.doc, version="v2")))
        self.assertNotEqual(transcribe.content_pin(self.doc),
                            transcribe.content_pin(dict(self.doc, review_reference="other")))

    def test_readability_and_ass(self):
        import transcribe
        cut = transcribe.cue(self.doc, 0)
        cue = cut["captions"][0]
        self.assertEqual(cue, {"in":0,"out":2,"text":"Four sides"})
        path = self.job/"test.ass"
        w.captions(path, [cue])
        self.assertIn("0:00:02.00", path.read_text())
        self.assertIn("Four sides", path.read_text())
        cue["out"] = .50
        self.assertEqual(w.caption_windows([cut], 20)[0]["end_frame_exclusive"], 15)
        for start, end, text in [(0,.49,"Hi"), (0,.50,"Eleven here"), (.01,.51,"Hi")]:
            cue.update({"in":start,"out":end,"text":text})
            with self.subTest(start=start, end=end), self.assertRaisesRegex(ValueError, "caption exposure"):
                w.caption_windows([dict(cut,out=.50)], 20)

    def test_private_speech_requires_pinned_review_even_if_editor_agrees_with_itself(self):
        import transcribe
        plan = test_editorial.example()
        plan["sources"] = [dict(plan["sources"][0], sha256=self.pin)]
        cut = plan["concepts"][0]["cuts"][0]
        obs = plan["observations"][0]
        cut.update(transcribe.cue(self.doc, 0))
        obs.update(verbatim="Four sides", review_reference="operator-listen-1")
        folder = self.job/"transcripts"/"v1"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder/"visit.json"
        def check():
            host_route.match_plan(plan, self.packet, self.docs)
            w.editorial.validate(plan, test_editorial.FACTS)
        with patch.object(workspace, "HOME", self.home), patch.object(workspace, "LAB", False):
            with self.assertRaisesRegex(ValueError, "transcript"):
                check()
            plan["transcript_sha256"] = {"visit":transcribe.content_pin(self.doc)}
            w.save(path, self.doc)
            check()
            for change in (dict(reviewed=False, review_reference=None), dict(asset="other"),
                           dict(source_sha256="a"*64), dict(version="v2")):
                altered = dict(self.doc, **change)
                w.save(path, altered)
                plan["transcript_sha256"]["visit"] = transcribe.content_pin(altered)
                with self.assertRaises(ValueError):
                    check()
            w.save(path, self.doc)
            plan["transcript_sha256"]["visit"] = "0"*64
            with self.assertRaisesRegex(ValueError, "transcript"):
                check()
            plan["transcript_sha256"]["visit"] = transcribe.content_pin(self.doc)
            obs["out"] = cut["out"] = 1.9
            with self.assertRaisesRegex(ValueError, "span"):
                check()
            obs["out"] = cut["out"] = 2
            cut["captions"][0]["text"] = "Six spokes"
            with self.assertRaisesRegex(ValueError, "captions differ"):
                check()
            obs["verbatim"] = "Six spokes"
            with self.assertRaisesRegex(ValueError, "span"):
                check()
            cut.update(speech=False, sound="silent")
            plan.pop("transcript_sha256")
            with self.assertRaisesRegex(ValueError, "subtitle"):
                check()
