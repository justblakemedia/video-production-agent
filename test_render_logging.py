"""Render logging seam (M3): render logs started, then cached or rendered.

Failing-test first: these tests were written before the logging assertions
existed. With the three log_event calls in cut_engine.render removed they
fail with zero captured records; with the calls present they pass. A fresh
render logs started then rendered; a repeat of the same render logs started
then cached, with the same job id on both lines.

The expected job id is the render's own return value: render returns the
destination directory, whose name is the render ref. It is never read out
of the log line under test.

The fixture plan is frame-aligned for the render: the last cut is lengthened
by exactly two 30-fps frames (3200 samples) so the render total is 272
frames / 435200 samples, which is 425 whole AAC frames. ffmpeg 9.1 pads a
partial final AAC frame to a full 1024 samples, so a non-aligned total fails
packet_integrity ("sound/picture sample lengths differ") even though the
presentation duration is exact. The logging seam under test does not depend
on cut lengths, so the alignment lives in the test setup, not in the render.
"""

import copy
import logging
import tempfile
import unittest
from pathlib import Path

import fixture
import joblog
import cut_engine as w


class _Capture(logging.Handler):
    def __init__(self):
        super().__init__()
        self.records = []

    def emit(self, record):
        self.records.append(record)


class TestRenderLogging(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name) / "sources"
        cls.plan = fixture.make(cls.root)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.logger = joblog.get_logger("desk.render")
        self.capture = _Capture()
        self.logger.addHandler(self.capture)
        self.logger.setLevel(logging.INFO)
        self.outdir = tempfile.TemporaryDirectory()
        self.out = Path(self.outdir.name) / "out"

    def tearDown(self):
        self.logger.removeHandler(self.capture)
        self.outdir.cleanup()

    def _selection(self):
        p = copy.deepcopy(self.plan)
        # See the module docstring: align the total to whole AAC frames.
        p["concepts"][0]["cuts"][2]["out"] = 3.2666667
        return p, dict(
            actor="fixture-reviewer",
            concept=p["concepts"][0]["id"],
            decision="select-for-private-draft",
            source_reference="test",
            plan_sha256=w.digest(p),
        )

    def test_first_render_logs_started_then_rendered(self):
        plan, selection = self._selection()
        dest = w.render(plan, selection, self.root, self.out, fixture_mode=True)
        self.assertEqual(len(self.capture.records), 2)
        started, rendered = self.capture.records
        self.assertEqual(started.levelno, logging.INFO)
        self.assertEqual(rendered.levelno, logging.INFO)
        self.assertEqual(
            started.getMessage(),
            f"job_id={dest.name} decision=render outcome=started",
        )
        self.assertEqual(
            rendered.getMessage(),
            f"job_id={dest.name} decision=render outcome=rendered",
        )

    def test_repeat_render_logs_started_then_cached(self):
        plan, selection = self._selection()
        first = w.render(plan, selection, self.root, self.out, fixture_mode=True)
        self.capture.records.clear()
        second = w.render(plan, selection, self.root, self.out, fixture_mode=True)
        self.assertEqual(second, first)
        self.assertEqual(len(self.capture.records), 2)
        started, cached = self.capture.records
        self.assertEqual(
            started.getMessage(),
            f"job_id={second.name} decision=render outcome=started",
        )
        self.assertEqual(
            cached.getMessage(),
            f"job_id={second.name} decision=render outcome=cached",
        )


if __name__ == "__main__":
    unittest.main()
