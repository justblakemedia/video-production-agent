"""Dispatch logging seam (M3): the wrapper logs exactly one line per op.

Failing-test first: these tests were written before the logging assertions
existed. With the wrapper's log_event calls removed they fail with zero
captured records; with the wrapper present they pass. The inner _dispatch
emits no log lines: the wrapper is the only logger, so one op is one line.
"""

import logging
import tempfile
import unittest
from pathlib import Path

import dispatch
import joblog


class _Capture(logging.Handler):
    def __init__(self):
        super().__init__()
        self.records = []

    def emit(self, record):
        self.records.append(record)


class TestDispatchLogging(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.host = Path(self.tmp.name)
        (self.host / "catalog").mkdir()
        self.logger = joblog.get_logger("desk.dispatch")
        self.capture = _Capture()
        self.logger.addHandler(self.capture)
        self.logger.setLevel(logging.INFO)

    def tearDown(self):
        self.logger.removeHandler(self.capture)
        self.tmp.cleanup()

    def test_status_success_logs_one_info_line(self):
        result = dispatch.dispatch(self.host, {"op": "status"})
        self.assertEqual(result["schema"], 3)
        self.assertEqual(len(self.capture.records), 1)
        record = self.capture.records[0]
        self.assertEqual(record.levelno, logging.INFO)
        self.assertEqual(record.getMessage(), "job_id=status decision=status outcome=ok")

    def test_unknown_op_logs_one_error_line(self):
        with self.assertRaises(ValueError):
            dispatch.dispatch(self.host, {"op": "nope"})
        self.assertEqual(len(self.capture.records), 1)
        record = self.capture.records[0]
        self.assertEqual(record.levelno, logging.ERROR)
        self.assertEqual(record.getMessage(), "job_id=invalid decision=nope outcome=error")

    def test_failed_prepare_logs_job_id_and_error(self):
        with self.assertRaises(ValueError):
            dispatch.dispatch(self.host, {"op": "prepare", "work_id": "sample-a", "version": "a"})
        self.assertEqual(len(self.capture.records), 1)
        record = self.capture.records[0]
        self.assertEqual(record.levelno, logging.ERROR)
        self.assertEqual(record.getMessage(), "job_id=sample-a decision=prepare outcome=error")

    def test_inner_dispatch_emits_no_log_lines(self):
        dispatch._dispatch(self.host, {"op": "status"})
        self.assertEqual(self.capture.records, [])


if __name__ == "__main__":
    unittest.main()
