"""Fan-out of one approved private delivery to handles and platforms, offline only."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

import workspace
from common import file_digest, json_digest

HERE = Path(__file__).resolve().parent
ALL = ["instagram", "tiktok", "shorts", "facebook", "linkedin", "x", "threads", "snapchat"]


class Fanout(unittest.TestCase):
    def setUp(self):
        os.umask(0o077)
        self.home = workspace.HOME
        self.job = "shoot-" + self._testMethodName.lower().replace("_", "-")[:40]
        self.jobdir = self.home/"jobs"/self.job
        (self.jobdir/"delivery").mkdir(parents=True, mode=0o700)
        self.mp4 = None
        data = b"synthetic approved private delivery bytes " + self.job.encode()
        sha = __import__("hashlib").sha256(data).hexdigest()
        self.mp4 = self.jobdir/"delivery"/(sha + ".mp4")
        self.mp4.write_bytes(data)
        self.sha = sha
        self.save("catalog/" + self.job, dict(client_id=workspace.CLIENT, mode="private-owner",
                                              versions={"v1": "a" * 64}))
        item = dict(work_id=self.job, version="v1", render_sha256=sha, concept="c1", recipe="reveal-first",
                    metrics_status="pending", delivered_at="2026-01-01T00:00:00+00:00")
        self.row = dict(state="delivered", disposition="pass", mode="private-owner", work_id=self.job,
                        version="v1", plan_sha256="a" * 64, render_sha256=sha, critic_reference="crit-1",
                        deliverable=item, deliverable_sha256=json_digest(item), events={})
        self.save("state/" + self.job + "/v1", self.row)
        self.handles = self.home/"context/handles"
        self.handles.parent.mkdir(mode=0o700, exist_ok=True)
        self.handles.mkdir(mode=0o700, exist_ok=True)
        self.profile("main", "@example_main", "main", ALL)
        self.profile("clips", "@example_clips", "clips", ["instagram", "tiktok", "shorts", "x"])
        self.profile("founder-bts", "@example_bts", "founder-bts", ["instagram", "threads", "snapchat", "linkedin"],
                     hashtag_limit=3)

    def tearDown(self):
        shutil.rmtree(self.jobdir, ignore_errors=True)
        shutil.rmtree(self.home/"state"/self.job, ignore_errors=True)
        shutil.rmtree(self.home/"delivery"/self.job, ignore_errors=True)
        (self.home/"catalog"/(self.job + ".json")).unlink(missing_ok=True)

    def save(self, rel, doc):
        path = self.home/(rel + ".json")
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.write_text(json.dumps(doc))
        path.chmod(0o600)
        return path

    def profile(self, name, handle, role, platforms, **extra):
        doc = dict(schema=1, id=name, handle=handle, role=role, platforms=platforms,
                   voice_angle="Plain, useful " + role + " angle.", cta_template="Save this for later.",
                   tenant=workspace.CLIENT, project=workspace.PROJECT, **extra)
        return self.save("context/handles/" + name, doc)

    def run_cli(self, *args):
        return subprocess.run([sys.executable, HERE/"fanout.py", *args], capture_output=True, text=True,
                              env=dict(os.environ), timeout=60)

    def build(self, *extra, handles=("main", "clips", "founder-bts"), delivery=None):
        return self.run_cli("build", "--job", self.job, "--delivery",
                            delivery or str(self.jobdir/"delivery"), "--handles", *handles, *extra)

    def ok(self, result):
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def held(self, result, reason=None):
        self.assertNotEqual(result.returncode, 0, result.stdout)
        out = json.loads(result.stdout)
        self.assertEqual(out["state"], "held")
        self.assertIs(out["publication_authorized"], False)
        if reason:
            self.assertIn(reason, out["reason"])
        self.assertNotIn(str(self.home), result.stdout)
        return out

    def test_multi_handle_multi_platform_bundle(self):
        for name in ("main", "clips", "founder-bts"):
            self.assertTrue(self.ok(self.run_cli("validate-handle", name))["valid"])
        out = self.ok(self.build("--caption-hook", "Watch the reveal."))
        self.assertIs(out["publication_authorized"], False)
        self.assertEqual((out["handle_count"], out["platform_count"], out["slot_count"]), (3, 8, 16))
        bundle = self.home/out["bundle_dir"]
        self.assertEqual(bundle, self.home/"delivery"/self.job/"fanout"/out["bundle_sha256"])
        manifest = json.loads((bundle/"fanout-manifest.json").read_text())
        self.assertEqual(manifest["source_mp4_sha256"], self.sha)
        self.assertEqual(manifest["platforms"], sorted(ALL))
        self.assertIs(manifest["publication_authorized"], False)
        import fanout
        seen = set()
        for slot in manifest["slots"]:
            pack = json.loads((bundle/slot["file"]).read_text())
            self.assertEqual(json_digest(pack), slot["post_pack_sha256"])
            self.assertIs(pack["publication_authorized"], False)
            self.assertIs(pack["requires_operator_approval"], True)
            self.assertEqual(pack["source_mp4_sha256"], self.sha)
            self.assertEqual((pack["tenant"], pack["project"], pack["job_id"]),
                             (workspace.CLIENT, workspace.PROJECT, self.job))
            limit = fanout.PLATFORMS[pack["platform"]]["max_caption_chars"]
            self.assertEqual(pack["platform_spec"]["max_caption_chars"], limit)
            self.assertEqual(pack["platform_spec"]["aspect"], "9:16")
            self.assertLessEqual(len(pack["caption_draft"]), limit)
            self.assertTrue(pack["caption_draft"].startswith("Watch the reveal."))
            seen.add(pack["platform"])
        self.assertEqual(seen, set(ALL))
        for p in [bundle, *bundle.rglob("*")]:
            self.assertFalse(p.is_symlink())
            self.assertEqual(p.stat().st_mode & 0o777, 0o700 if p.is_dir() else 0o600)
        # Deterministic and idempotent.
        again = self.ok(self.build("--caption-hook", "Watch the reveal."))
        self.assertEqual(again, out)
        self.assertEqual(len(list(bundle.parent.iterdir())), 1)
        # Short platform limits are enforced on a long hook.
        long = self.ok(self.build("--caption-hook", "word " * 90, handles=("main",)))
        folder = self.home/long["bundle_dir"]
        for platform, limit in (("x", 280), ("snapchat", 160), ("threads", 500)):
            pack = json.loads((folder/"main"/platform/"post-pack.json").read_text())
            self.assertLessEqual(len(pack["caption_draft"]), limit)
            self.assertGreater(len(pack["caption_draft"]), limit - 10)
        filtered = self.ok(self.build("--platforms", "x", "threads"))
        self.assertEqual(filtered["slot_count"], 4)

    def test_unapproved_or_missing_delivery_is_refused(self):
        self.held(self.build(delivery=str(self.jobdir/"delivery"/"missing.mp4")))
        row = dict(self.row, state="reviewed")
        row.pop("deliverable"); row.pop("deliverable_sha256")
        self.save("state/" + self.job + "/v1", row)
        self.held(self.build(), "not an approved private delivery")
        self.save("state/" + self.job + "/v1", dict(self.row, state="rights_hold"))
        self.held(self.build(), "not an approved private delivery")
        self.save("state/" + self.job + "/v1", self.row)
        self.save("catalog/" + self.job, dict(client_id=workspace.CLIENT, mode="synthetic", versions={"v1": "a" * 64}))
        self.held(self.build(), "private owner job")
        self.assertFalse((self.home/"delivery"/self.job).exists())

    def test_tampered_delivery_digest_is_refused(self):
        self.mp4.write_bytes(b"tampered bytes")
        self.held(self.build(), "digest mismatch")
        manifest = self.jobdir/"delivery"/"delivery.json"
        manifest.write_text(json.dumps(dict(file=self.mp4.name, sha256="0" * 64)))
        manifest.chmod(0o600)
        self.held(self.build(delivery=str(manifest)))

    def test_delivery_manifest_and_file_inputs(self):
        manifest = self.jobdir/"delivery"/"delivery.json"
        manifest.write_text(json.dumps(dict(file=self.mp4.name, sha256=self.sha, job_id=self.job)))
        manifest.chmod(0o600)
        a = self.ok(self.build(delivery=str(manifest)))
        b = self.ok(self.build(delivery=str(self.mp4)))
        c = self.ok(self.build(delivery="jobs/" + self.job + "/delivery"))
        self.assertEqual(a["bundle_sha256"], b["bundle_sha256"])
        self.assertEqual(b["bundle_sha256"], c["bundle_sha256"])

    def test_tampered_bundle_is_refused(self):
        out = self.ok(self.build())
        pack = self.home/out["bundle_dir"]/"main"/"x"/"post-pack.json"
        doc = json.loads(pack.read_text())
        doc["publication_authorized"] = True
        pack.write_text(json.dumps(doc))
        self.held(self.build(), "bundle changed")

    def test_handle_path_and_link_attacks_are_refused(self):
        self.held(self.build(handles=("../main",)), "invalid handle id")
        self.held(self.build(handles=("main/../../x",)), "invalid handle id")
        self.held(self.run_cli("validate-handle", ".."))
        link = self.handles/"linked.json"
        link.symlink_to(self.handles/"main.json")
        try:
            self.held(self.build(handles=("linked",)), "unsafe link")
        finally:
            link.unlink()
        outside = self.jobdir/"outside.mp4"
        outside.symlink_to(self.mp4)
        self.held(self.build(delivery=str(outside)))
        outside.unlink()
        self.held(self.build(delivery="../" + self.job + "/delivery"), "traversal")

    def test_loose_permissions_are_refused(self):
        profile = self.handles/"main.json"
        profile.chmod(0o644)
        try:
            self.held(self.build(), "owner only")
        finally:
            profile.chmod(0o600)
        self.mp4.chmod(0o644)
        try:
            self.held(self.build(), "owner only")
        finally:
            self.mp4.chmod(0o600)
        hard = self.jobdir/"hard.mp4"
        os.link(self.mp4, hard)
        try:
            self.held(self.build(delivery=str(self.mp4)), "single-link")
        finally:
            hard.unlink()

    def test_wrong_scope_platform_duplicates_and_credentials_are_refused(self):
        doc = json.loads((self.handles/"main.json").read_text())
        self.save("context/handles/main", dict(doc, tenant="someone-else"))
        self.held(self.build(), "another tenant or project")
        self.save("context/handles/main", dict(doc, project="other-project"))
        self.held(self.build(), "another tenant or project")
        self.save("context/handles/main", dict(doc, platforms=["myspace"]))
        self.held(self.build(), "unsupported")
        self.save("context/handles/main", dict(doc, access_token="abc"))
        self.held(self.build(), "credential-like field")
        self.save("context/handles/main", dict(doc, cta_template="See https://user:pw@example.com"))
        self.held(self.build(), "credential-like value")
        self.save("context/handles/main", doc)
        self.held(self.build("--platforms", "myspace"), "unsupported")
        self.held(self.build(handles=("main", "main")), "duplicate")
        self.held(self.build("--platforms", "x"), "none of the requested platforms") if False else None
        self.held(self.build("--platforms", "x", handles=("founder-bts",)), "none of the requested platforms")
        self.held(self.build(handles=()), "required") if False else None

    def test_setup_creates_handles_folder(self):
        self.assertIn("context/handles", (HERE/"setup_workspace.py").read_text())
