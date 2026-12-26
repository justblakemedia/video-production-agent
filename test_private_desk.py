"""Local security and durable acceptance controls. No browser, credentials or client data."""
import http.client
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path

import private_desk as desk
import cut_engine as w


class PrivateDesk(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.host = Path(tmp.name)
        (self.host / "sources").mkdir()
        src = self.host / "sources" / "a.mp4"
        src.write_bytes(b"unrenderable test input")
        plan = dict(usage="review", client="north", intent="organic",
                    editorial_version=2, concepts=[dict(id="one", story="One", viewer_question="First?")],
                    sources=[dict(file="a.mp4", sha256=w.sha(src), private_edit=True,
                                  allowed_uses=["review"], rights_reference="test")])
        self.root = self.host / "owner"
        old = os.umask(0o022)
        try:
            desk.initialize(self.root, "local", "Private", plan, self.host/"sources")
        finally:
            os.umask(old)
        for path in self.root.rglob("*"):
            self.assertEqual(path.stat().st_mode & 0o077, 0, path)
        self.app = desk.Desk(self.root)
        self.addCleanup(self.app.close)
        self.server = desk.server(self.app, {}, 0)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.origin = self.server.origin
        self.code = (self.root/"unlock").read_text().strip()
        self.cookie = ""

    def req(self, path, expected, body=None, origin=None):
        c = http.client.HTTPConnection(*self.server.server_address, timeout=3)
        headers = {"Cookie": self.cookie, "Origin": origin or self.origin,
                   "Content-Type": "application/json", "X-Desk": "1"}
        if isinstance(body, str):
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        elif body is not None:
            body = json.dumps(body)
        c.request("GET" if body is None else "POST", "/cut-desk/"+path, body, headers)
        r = c.getresponse()
        data = r.read()
        self.assertEqual(r.status, expected, data[:110])
        self.assertIn("no-store", r.getheader("Cache-Control"))
        if r.getheader("Set-Cookie"):
            self.assertIn("HttpOnly", r.getheader("Set-Cookie"))
            self.cookie = r.getheader("Set-Cookie").split(";")[0]
        c.close()
        return json.loads(data) if r.getheader("Content-Type") == "application/json" else data

    def test_admission_and_withdrawal(self):
        for path in ("state", "reference/other.mp4", "desk.css", "../unlock"):
            self.req(path, 403)
        self.req("login", 403, "code="+self.code, "https://other.invalid")
        self.req("login", 303, "code="+self.code)
        self.req("login", 403, "code="+self.code)
        self.req("state", 200)
        self.req("reference/other.mp4", 404)
        self.req("submit", 403, {}, "https://other.invalid")
        self.req("submit", 400, dict(action="render", path="/tmp"))
        self.req("submit", 400, dict(action="open:one", parent=None, work_id="foreign"))
        self.req("submit", 409, dict(action="open:one", parent="wrong"))
        q = dict(action="open:one", parent=None)
        first = self.req("submit", 202, q)
        self.assertEqual(first, self.req("submit", 202, q))
        self.assertEqual(len(self.req("state", 200)["jobs"]), 1)
        (self.root / "grant.json").unlink()
        self.req("state", 403)
        self.req("submit", 403, q)

    def test_source_and_exclusive_writer(self):
        self.req("login", 303, "code="+self.code)
        with self.assertRaises(BlockingIOError):
            desk.Desk(self.root)
        (self.root/"jobs/local/sources/a.mp4").write_bytes(b"replaced")
        self.req("state", 403)
        self.req("submit", 403, dict(action="open:one", parent=None))

    def test_credentials_are_bound_to_one_host_and_expire(self):
        self.req("login", 303, "code="+self.code)
        token = self.cookie.split("=", 1)[1]
        other = self.host/"different"
        desk.initialize(other, "alternate", "Private", self.app.plan, self.host/"sources")
        second = desk.Desk(other)
        self.addCleanup(second.close)
        with self.assertRaises(ValueError):
            second.authorize(token)
        self.app.sessions[token] = 0
        self.req("state", 403)
        self.req("submit", 403, dict(action="open:one", parent=None))

    def test_changed_scope_on_restart_does_not_adopt_old_queue(self):
        self.req("login", 303, "code="+self.code)
        self.req("submit", 202, dict(action="open:one", parent=None))
        self.app.close()
        path = self.root/"grant.json"
        w.save(path, dict(w.read(path), scope="reassigned"))
        with self.assertRaisesRegex(ValueError, "queue scope"):
            desk.Desk(self.root)
