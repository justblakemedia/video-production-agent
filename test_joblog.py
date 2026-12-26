"""Structured-logging seam: one line per event, job id only, never a path.

Failing-test first for the backend cleanup: joblog.py does not exist yet.
"""

import logging
import unittest

import joblog


class _Capture(logging.Handler):
    def __init__(self):
        super().__init__()
        self.records = []

    def emit(self, record):
        self.records.append(record)


class TestJobLog(unittest.TestCase):
    def setUp(self):
        self.logger = joblog.get_logger("desk.test")
        self.capture = _Capture()
        self.logger.addHandler(self.capture)
        self.logger.setLevel(logging.INFO)

    def tearDown(self):
        self.logger.removeHandler(self.capture)

    def test_info_line_has_job_decision_outcome(self):
        joblog.log_event(self.logger, job_id="job-1", decision="render", outcome="rendered")
        self.assertEqual(len(self.capture.records), 1)
        record = self.capture.records[0]
        self.assertEqual(record.levelno, logging.INFO)
        self.assertEqual(
            record.getMessage(),
            "job_id=job-1 decision=render outcome=rendered",
        )

    def test_error_level(self):
        joblog.log_event(
            self.logger,
            job_id="job-1",
            decision="review",
            outcome="error",
            level="error",
        )
        self.assertEqual(self.capture.records[0].levelno, logging.ERROR)

    def test_path_like_job_id_rejected(self):
        for bad in ("../etc/passwd", "/tmp/job", "job/1", "job 1", ""):
            with self.assertRaises(ValueError, msg=bad):
                joblog.log_event(self.logger, job_id=bad, decision="render", outcome="ok")

    def test_slash_or_newline_in_decision_or_outcome_rejected(self):
        with self.assertRaises(ValueError):
            joblog.log_event(self.logger, job_id="job-1", decision="ren/der", outcome="ok")
        with self.assertRaises(ValueError):
            joblog.log_event(
                self.logger,
                job_id="job-1",
                decision="render",
                outcome="ok\n/tmp/secret",
            )

    def test_safe_job_id_falls_back(self):
        self.assertEqual(joblog.safe_job_id("job-1"), "job-1")
        self.assertEqual(joblog.safe_job_id("../x"), "invalid")
        self.assertEqual(joblog.safe_job_id(None), "invalid")
        self.assertEqual(joblog.safe_job_id("../x", "status"), "status")

    def test_safe_token_falls_back(self):
        self.assertEqual(joblog.safe_token("review"), "review")
        self.assertEqual(joblog.safe_token("a/b"), "unknown")
        self.assertEqual(joblog.safe_token(""), "unknown")
        self.assertEqual(joblog.safe_token("a b"), "unknown")
        self.assertEqual(joblog.safe_token("?"), "unknown")

    def test_decision_or_outcome_with_space_rejected(self):
        with self.assertRaises(ValueError):
            joblog.log_event(self.logger, job_id="job-1", decision="ren der", outcome="ok")
        with self.assertRaises(ValueError):
            joblog.log_event(self.logger, job_id="job-1", decision="render", outcome="o k")

    def test_bare_extensionless_token_accepted_as_job_id_by_design(self):
        # Narrowed claim (see joblog module docstring): a bare token with no
        # separator, dot, or whitespace is a job id by shape; the catalog/key
        # check at the call site is what binds it to a real job.
        joblog.log_event(self.logger, job_id="job", decision="render", outcome="ok")
        self.assertEqual(len(self.capture.records), 1)

    def test_dotted_filename_rejected_as_job_id(self):
        with self.assertRaises(ValueError):
            joblog.log_event(self.logger, job_id="job.json", decision="render", outcome="ok")

    def test_get_logger_configures_one_stderr_handler(self):
        first = joblog.get_logger("desk.test.once")
        second = joblog.get_logger("desk.test.once")
        self.assertIs(first, second)
        stderr_handlers = [h for h in first.handlers if isinstance(h, logging.StreamHandler)]
        self.assertEqual(len(stderr_handlers), 1)

    def test_64_hex_job_id_accepted(self):
        joblog.log_event(self.logger, job_id="a" * 64, decision="render", outcome="cached")
        self.assertEqual(len(self.capture.records), 1)


if __name__ == "__main__":
    unittest.main()
