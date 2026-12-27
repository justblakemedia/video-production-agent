"""One trusted host directory per process. Never accept identity from a request."""
import json
import os
from pathlib import Path
import re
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


try:
    HOME, CONFIG = _profile()
except (ValueError, OSError, TypeError) as exc:
    raise SystemExit("HELD: trusted workspace profile required") from exc
CLIENT, PROJECT, OPERATOR = (CONFIG[k] for k in ("tenant","project","operator"))
LAB = CONFIG["mode"] == "lab"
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
