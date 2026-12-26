"""Structured, privacy-safe logging for render, dispatch, and review.

One line per event: job_id, decision, outcome. Only a job id may identify
a job in a log line. Paths, filenames with extensions, separators, and
whitespace are rejected by the plain-token rule below, so a path or file ID
can never leak into a log. A bare extensionless token is accepted as a job
id by design: job ids here are catalog keys (see cut_engine.key) and 64-hex
render refs, so shape alone cannot tell a bare filename from a bare id.
What binds a token to a real job is the catalog/key check at the call site,
not this rule; this rule's job is to keep paths, extensions, separators,
and whitespace out of logs. Logs go to stderr at INFO (errors at ERROR)
so stdout stays machine-readable JSON.
"""

import logging
import re

# A plain token: starts alphanumeric, then up to 63 alphanumerics, _ or -.
# At most 64 chars, so a 64-hex render ref fits and a path never does.
_PLAIN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
_FORMAT = "%(levelname)s %(name)s %(message)s"


def _is_plain(value):
    return isinstance(value, str) and _PLAIN.fullmatch(value) is not None


def get_logger(name="desk"):
    """Return the named logger, with one stderr handler, configured once."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter(_FORMAT))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger


def safe_job_id(value, fallback="invalid"):
    """Return ``value`` when it is a plain job id, else ``fallback``."""
    return value if _is_plain(value) else fallback


def safe_token(value, fallback="unknown"):
    """Return ``value`` when it is a plain token, else ``fallback``."""
    return value if _is_plain(value) else fallback


def log_event(logger, *, job_id, decision, outcome, level="info"):
    """Log one ``job_id=... decision=... outcome=...`` line.

    Every field must be a plain token; anything path-like raises ValueError
    instead of being logged. ``level`` is "info" or "error".
    """
    if not _is_plain(job_id):
        raise ValueError("job_id must be a plain identifier, never a path or filename")
    if not _is_plain(decision):
        raise ValueError("decision must be a short token, never a path or filename")
    if not _is_plain(outcome):
        raise ValueError("outcome must be a short token, never a path or filename")
    message = f"job_id={job_id} decision={decision} outcome={outcome}"
    if level == "info":
        logger.info(message)
    elif level == "error":
        logger.error(message)
    else:
        raise ValueError("unknown log level")
