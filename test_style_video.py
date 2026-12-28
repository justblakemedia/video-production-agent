"""Offline reference-video style drafts from synthetic local clips."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import cut_engine as w
import test_portable

HERE = Path(__file__).resolve().parent


def clip(path, colors, seconds=2):
    args = ["ffmpeg", "-nostdin", "-v", "error", "-y"]
    for color in colors:
        args += ["-f", "lavfi", "-i", f"color={color}:s=180x320:d={seconds}:r=30"]
    if len(colors) > 1:
        joined = "".join(f"[{i}]" for i in range(len(colors)))
        args += ["-filter_complex", f"{joined}concat=n={len(colors)}:v=1:a=0"]
    args += ["-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)]
    subprocess.run(args, check=True, capture_output=True, timeout=60)
    path.chmod(0o600)


class StyleVideos(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = test_portable.profile(Path(tmp.name), "north")
        profile = w.read(self.home/"profile.json")
        w.save(self.home/"profile.json", dict(profile, mode="solo-operator"))
        for folder in ("context/imports", "context/brand", "trusted-events"):
            (self.home/folder).mkdir(parents=True, exist_ok=True)
        self.imports = self.home/"context/imports"
        clip(self.imports/"ref1.mp4", ["red", "blue", "white"])
        clip(self.imports/"ref2.mp4", ["green", "yellow"])
        clip(self.imports/"ref3.mov", ["black"])

    def cli(self, *args, ok=True):
        result = subprocess.run([sys.executable, HERE/"brand_bootstrap.py", *args],
                                env=dict(os.environ, CUTDESK_HOME=str(self.home)),
                                text=True, capture_output=True, timeout=180)
        self.assertEqual(result.returncode == 0, ok, result.stderr + result.stdout)
        answer = json.loads(result.stdout)
        self.assertFalse(answer["publication_authorized"])
        return answer

    def approve(self, pin, confirmed=True, ok=True):
        cmd = [sys.executable, HERE/"owner_approve.py"]
        if confirmed:
            cmd.append("--confirm-owner-decision")
        result = subprocess.run([*cmd, "approve-brand-kit", "brand", pin],
                                env=dict(os.environ, CUTDESK_HOME=str(self.home)),
                                text=True, capture_output=True)
        self.assertEqual(result.returncode == 0, ok, result.stderr + result.stdout)

    def test_reference_videos_preview_approve_and_activate(self):
        self.cli("draft", "--style-videos", "ref1.mp4", "ref2.mp4", "ref3.mov")
        preview = self.cli("preview")
        refs = preview["references"]
        self.assertEqual([row["post_id"] for row in refs], ["ref1", "ref2", "ref3"])
        self.assertEqual([row["shot_count"] for row in refs], [3, 2, 1])
        for row in refs:
            self.assertEqual(row["source"], "reference-video")
            self.assertIsNone(row["views"])
            self.assertIsNone(row["caption_words"])
            self.assertIsNone(row["format"])
            self.assertIsNone(row["hook"])
            self.assertRegex(row["sha256"], "^[0-9a-f]{64}$")
            self.assertEqual((row["width"], row["height"]), (180, 320))
            self.assertFalse(row["audio"])
        summary = preview["projection"]["style_profile"]
        self.assertIsNone(summary["account_baseline"])
        self.assertIsNone(summary["caption_words_per_second"])
        self.assertEqual(summary["views_by_post"], {"ref1": None, "ref2": None, "ref3": None})
        self.assertNotIn("references", summary)
        pin = preview["brand_kit_sha256"]
        self.approve(pin, confirmed=False, ok=False)
        self.assertFalse(any((self.home/"trusted-events").iterdir()))
        self.approve(pin)
        activated = self.cli("activate", "brand")
        self.assertEqual(activated["brand_kit_sha256"], pin)
        self.assertEqual(activated["state"], "approved_for_private_assignment")
        draft = w.read(self.home/"context/brand_kit.json")
        draft["style_profile"]["references"][0]["shot_count"] = 9
        w.save(self.home/"context/brand_kit.json", draft)
        self.cli("preview", ok=False)

    def test_repeatable_flag_sidecar_views_and_export_still_works(self):
        w.save(self.imports/"notes.json", [{"post_id": "ref2", "views": 40, "hook": "question"}])
        self.cli("draft", "--style-video", "ref1.mp4", "--style-video", "ref2.mp4",
                 "--style-video", "ref3.mov", "--style-sidecar", "notes.json")
        refs = {row["post_id"]: row for row in self.cli("preview")["references"]}
        self.assertIsNone(refs["ref1"]["views"])
        self.assertEqual(refs["ref2"]["views"], 40)
        self.assertEqual(refs["ref2"]["hook"], "question")
        self.assertIsNone(refs["ref3"]["views"])
        (self.home/"context/brand_kit.json").unlink()
        rows = [dict(post_id=f"post{i}", duration_seconds=12, shot_count=4, caption_words=16,
                     format="a-roll-spine-plus-broll", hook="question", caption_placement="lower",
                     audio_mix="native-ig-audio", views=None) for i in range(3)]
        w.save(self.imports/"style.json", rows)
        self.cli("draft", "--style-export", "style.json")
        preview = self.cli("preview")
        self.assertEqual(preview["references"], rows)
        self.assertEqual(preview["projection"]["style_profile"]["caption_words_per_second"], [1.333, 1.333])

    def test_reference_video_rejections(self):
        clip(self.imports/"ref4.mp4", ["red"])
        clip(self.imports/"ref5.mp4", ["blue"])
        clip(self.imports/"ref6.mp4", ["white"])
        self.cli("draft", "--style-videos", "ref1.mp4", "ref2.mp4", ok=False)
        self.cli("draft", "--style-videos", "ref1.mp4", "ref2.mp4", "ref3.mov",
                 "ref4.mp4", "ref5.mp4", "ref6.mp4", ok=False)
        self.cli("draft", "--style-videos", "ref1.mp4", "ref2.mp4", "../ref3.mov", ok=False)
        self.cli("draft", "--style-videos", "ref1.mp4", "ref2.mp4", "notes.txt", ok=False)
        link = self.imports/"linked.mp4"
        link.symlink_to(self.imports/"ref1.mp4")
        self.cli("draft", "--style-videos", "ref1.mp4", "ref2.mp4", "linked.mp4", ok=False)
        link.unlink()
        loose = self.imports/"loose.mp4"
        loose.write_bytes((self.imports/"ref1.mp4").read_bytes())
        loose.chmod(0o644)
        held = self.cli("draft", "--style-videos", "ref1.mp4", "ref2.mp4", "loose.mp4", ok=False)
        self.assertEqual(held["state"], "held")
        self.assertFalse((self.home/"context/brand_kit.json").exists())
