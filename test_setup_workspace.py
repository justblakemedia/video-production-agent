import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent


class Setup(unittest.TestCase):
    def run_setup(self, home, tenant="studio", *, mode=None, **env):
        return subprocess.run(
            [sys.executable, HERE/"setup_workspace.py", "--tenant", tenant,
             "--project", "studio-review", "--operator", "operator", *(["--mode", mode] if mode else [])],
            env=dict(os.environ, CUTDESK_HOME=str(home), **env),
            capture_output=True, text=True, timeout=20)

    def test_private_bootstrap_and_no_reassignment(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)/"private"
            result = self.run_setup(home)
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertFalse(report["publication_authorized"])
            self.assertIn("faster-whisper", report["optional"])
            profile = home/"profile.json"
            self.assertEqual(json.loads(profile.read_text())["mode"], "solo-operator")
            for p in [home, *home.rglob("*")]:
                self.assertEqual(p.stat().st_mode & 0o777, 0o700 if p.is_dir() else 0o600)
            self.assertEqual(self.run_setup(home).returncode, 0)
            self.assertNotEqual(self.run_setup(home, "other").returncode, 0)
            self.assertNotEqual(self.run_setup(home, mode="strict-host").returncode, 0)
            strict = Path(tmp)/"strict"
            self.assertEqual(self.run_setup(strict, mode="strict-host").returncode, 0)
            self.assertEqual(json.loads((strict/"profile.json").read_text())["mode"], "strict-host")
            self.assertEqual(json.loads(profile.read_text())["tenant"], "studio")
            self.assertFalse(any((home/"trusted-events").iterdir()))
            self.assertTrue((home/"context/assets").is_dir())
            self.assertTrue((home/"context/imports").is_dir())
            link = Path(tmp)/"alias"
            link.symlink_to(home)
            self.assertNotEqual(self.run_setup(link).returncode, 0)
            self.assertNotEqual(self.run_setup(HERE).returncode, 0)

    def test_missing_tools_are_named(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self.run_setup(Path(tmp)/"private", PATH="")
            self.assertNotEqual(result.returncode, 0)
            report = json.loads(result.stdout)
            self.assertTrue({"ffmpeg", "ffprobe", "fc-match"} <= set(report["missing"]))
            self.assertFalse(report["publication_authorized"])
