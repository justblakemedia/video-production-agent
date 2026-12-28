"""CLI --help works before a workspace exists; real commands still hold."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
HELP_CLIS = ("brand_bootstrap.py", "fanout.py", "transcribe.py", "owner_approve.py",
             "cut_engine.py", "private_desk.py", "drive_intake.py")
HELD = "HELD: trusted workspace profile required"


class CliHelpWithoutWorkspace(unittest.TestCase):
    def run_cli(self, home, *args):
        env = dict(PATH=os.environ["PATH"], PYTHONDONTWRITEBYTECODE="1", LANG="C.UTF-8")
        if home is not None:
            env["CUTDESK_HOME"] = str(home)
        return subprocess.run([sys.executable, HERE/args[0], *args[1:]], cwd=HERE,
                              env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                              timeout=30)

    def test_help_prints_usage_without_initialized_workspace(self):
        with tempfile.TemporaryDirectory() as empty:
            os.chmod(empty, 0o700)
            for home in (None, empty):
                for script in HELP_CLIS:
                    for flag in ("--help", "-h"):
                        with self.subTest(home=home, script=script, flag=flag):
                            result = self.run_cli(home, script, flag)
                            self.assertEqual(result.returncode, 0, result.stderr)
                            self.assertTrue(result.stdout.startswith("usage:"), result.stdout)
                            self.assertNotIn(HELD, result.stderr)

    def test_subcommand_help_prints_usage_without_initialized_workspace(self):
        with tempfile.TemporaryDirectory() as empty:
            os.chmod(empty, 0o700)
            for args in (("brand_bootstrap.py", "preview", "--help"),
                         ("fanout.py", "build", "--help"),
                         ("fanout.py", "validate-handle", "--help"),
                         ("drive_intake.py", "stage", "--help")):
                with self.subTest(args=args):
                    result = self.run_cli(empty, *args)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertTrue(result.stdout.startswith("usage:"), result.stdout)

    def test_real_commands_still_hold_without_initialized_workspace(self):
        with tempfile.TemporaryDirectory() as empty:
            os.chmod(empty, 0o700)
            for home in (None, empty):
                for args in (("brand_bootstrap.py", "preview"),
                             ("brand_bootstrap.py", "draft"),
                             ("fanout.py", "validate-handle", "smoke-ig"),
                             ("fanout.py", "build", "--job", "j", "--delivery", "d", "--handles", "h"),
                             ("transcribe.py", "job", "v1", "asset"),
                             ("owner_approve.py", "approve-brand-kit"),
                             ("cut_engine.py", "dashboard-status"),
                             ("drive_intake.py", "manifest", "drop"),
                             ("private_desk.py", empty),
                             ("dispatch.py", "--help"),
                             ("fanout.py", "validate-handle", "--", "--help")):
                    with self.subTest(home=home, args=args):
                        result = self.run_cli(home, *args)
                        self.assertNotEqual(result.returncode, 0)
                        self.assertIn(HELD, result.stderr + result.stdout)


if __name__ == "__main__":
    unittest.main()
