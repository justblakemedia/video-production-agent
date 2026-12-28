"""One trusted host directory per process. Never accept identity from a request."""
import json
import os
from pathlib import Path
import re
import sys
from common import need


TREES = ("catalog", "trusted-runs", "trusted-events", "runner-traces", "context",
         "drive-batches", "jobs", "state", "intake")


def _profile():
    path = os.environ.get("CUTDESK_HOME")
    need(path and Path(path).is_absolute(), "set an absolute CUTDESK_HOME")
    home = Path(path)
    code = Path(__file__).resolve().parent
    need(not home.is_relative_to(code) and not code.is_relative_to(home), "workspace overlaps code")
    cfg = home/"profile.json"
    need(home == home.resolve() and home.is_dir() and cfg.is_file() and not cfg.is_symlink()
         and cfg.stat().st_nlink == 1 and cfg.stat().st_size < 4096
         and all(p.stat().st_uid == os.getuid() and not p.stat().st_mode & 0o077
                 for p in (home, cfg)), "owner-only workspace and profile required")
    doc = json.loads(cfg.read_text())
    need(set(doc)=={"tenant","project","operator","mode"} and doc["mode"] in ("lab","private","strict-host","solo-operator")
         and all(isinstance(x,str) and re.fullmatch("[a-z0-9][a-z0-9_-]{0,62}",x)
                 for x in doc.values()), "invalid workspace profile")
    return home, doc


HELP_ONLY_CLIS = {"brand_bootstrap.py", "cut_engine.py", "drive_intake.py", "fanout.py",
                  "owner_approve.py", "private_desk.py", "transcribe.py"}


class _Held:
    """Stands in for the profile only while an argparse CLI prints --help; any use holds."""
    def _hold(self, *args, **kwargs):
        raise SystemExit("HELD: trusted workspace profile required")
    def __getattr__(self, name):
        self._hold()
    __call__ = __eq__ = __ne__ = __lt__ = __bool__ = __getitem__ = __iter__ = __contains__ = _hold
    __truediv__ = __rtruediv__ = __fspath__ = __str__ = __repr__ = __hash__ = __len__ = _hold


def _help_only():
    # Only when one of those CLIs is itself the entry script and asks for help.
    # Imports from -c, -m, stdin, tests, or other scripts keep the import-time hold.
    entry = sys.argv[0] if sys.argv else ""
    return (bool(entry) and not entry.startswith("-") and Path(entry).name in HELP_ONLY_CLIS
            and any(arg in ("-h", "--help") for arg in sys.argv[1:sys.argv.index("--") if "--" in sys.argv else None]))


try:
    HOME, CONFIG = _profile()
    CLIENT, PROJECT, OPERATOR = (CONFIG[k] for k in ("tenant","project","operator"))
    LAB = CONFIG["mode"] == "lab"
except (ValueError, OSError, TypeError) as exc:
    if not _help_only():
        raise SystemExit("HELD: trusted workspace profile required") from exc
    HOME = CONFIG = CLIENT = PROJECT = OPERATOR = LAB = _Held()
SOLO_ORIGIN = "solo-owner-chat"
SOLO_OPS = {"approve-brand-kit", "approve-intake", "select", "revise", "deliver",
            "stage-tail-trim", "stage-restore-trim", "stage-revision-proposal"}


def trusted_event(data):
    need(isinstance(data, dict), "invalid trusted event")
    if data.get("origin") == SOLO_ORIGIN:
        need(CONFIG["mode"] == "solo-operator" and data.get("op") in SOLO_OPS
             and data.get("operator") == OPERATOR, "solo owner decision outside its mode or scope")
    return data


def bind(host, *, lab_only=False):
    if isinstance(HOME, _Held):
        raise SystemExit("HELD: trusted workspace profile required")
    path = Path(host)
    need(_profile() == (HOME, CONFIG) and path.is_absolute() and path.resolve()==path
         and (path == HOME or LAB and path.is_relative_to(HOME))
         and (LAB or not lab_only), "outside trusted workspace or profile changed")
    if not LAB:
        # The operator is trusted. Never follow host links to another state tree.
        for folder in TREES:
            p = path/folder
            need(not p.is_symlink(), "unsafe workspace link")
            if p.exists():
                need(p.is_dir() and p.stat().st_uid == os.getuid() and not p.stat().st_mode & 0o077,
                     "workspace directories must be owner only")
                for base, directories, files in os.walk(p, onerror=_raise):
                    for name in directories + files:
                        item = Path(base)/name
                        need(not item.is_symlink() and item.stat().st_uid == os.getuid()
                             and not item.stat().st_mode & 0o077
                             and (item.is_dir() or item.is_file() and item.stat().st_nlink == 1),
                             "unsafe workspace link or owner")
    return path


def _raise(error):
    raise error
