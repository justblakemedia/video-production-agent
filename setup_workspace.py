"""Check the Linux worker and create an empty, owner-only private workspace."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

sys.dont_write_bytecode = True


def output(*cmd):
    try:
        return subprocess.check_output(cmd, stderr=subprocess.DEVNULL, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return ""


def prerequisites():
    missing = []
    if sys.version_info < (3, 11):
        missing.append("python3 >= 3.11")
    if not sys.platform.startswith("linux"):
        missing.append("Linux")
    try:
        from PIL import Image, ImageDraw, ImageFont
        ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 19)
    except ImportError:
        missing.append("Pillow")
    except OSError:
        missing.append("DejaVuSans.ttf in /usr/share/fonts/truetype/dejavu")
    try:
        from zoneinfo import ZoneInfo
        ZoneInfo("America/New_York")
    except (ImportError, KeyError):
        missing.append("tzdata (America/New_York)")
    font = output("fc-match", "-f", "%{family}", "DejaVu Sans")
    if not font:
        missing.append("fc-match")
    elif "DejaVu Sans" not in font.split(","):
        missing.append("DejaVu Sans")
    for tool in ("ffmpeg", "ffprobe"):
        if not output(tool, "-version"):
            missing.append(tool)
    if "ffmpeg" not in missing:
        for flag, required in (("-encoders", ("libx264", "aac", "libwebp")),
                               ("-filters", ("ass", "drawtext", "bbox", "alphaextract", "movie", "overlay"))):
            rows = output("ffmpeg", "-hide_banner", flag).splitlines()
            names = {line.split()[1] for line in rows if len(line.split()) > 1}
            missing.extend("ffmpeg "+name for name in required if name not in names)
    try:
        from faster_whisper import WhisperModel
        optional = "installed"
    except (ImportError, OSError, RuntimeError):
        optional = "unavailable, use manual transcription"
    return dict(missing=missing, optional={"faster-whisper": optional}, publication_authorized=False)


def matches_profile(existing, requested):
    if requested["mode"] == "strict-host" and isinstance(existing, dict) and existing.get("mode") == "private":
        return dict(existing, mode="strict-host") == requested
    return existing == requested


def bootstrap(profile):
    from common import need
    home = Path(os.environ.get("CUTDESK_HOME", ""))
    code = Path(__file__).resolve().parent
    need(home.is_absolute() and home == home.resolve() and not home.is_relative_to(code)
         and not code.is_relative_to(home), "choose an absolute, link-free CUTDESK_HOME outside the checkout")
    need(all(re.fullmatch("[a-z0-9][a-z0-9_-]{0,62}", x) for x in profile.values()),
         "use 1 to 63 lowercase letters, digits, underscores or dashes, starting with a letter or digit")
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    need(home.stat().st_uid == os.getuid() and home.stat().st_mode & 0o777 == 0o700,
         "CUTDESK_HOME must belong to you with mode 0700")
    path = home/"profile.json"
    if not any(home.iterdir()):
        with path.open("x") as f:
            json.dump(profile, f)
    need(path.is_file() and not path.is_symlink() and path.stat().st_nlink == 1
         and path.stat().st_uid == os.getuid() and path.stat().st_mode & 0o777 == 0o600
         and path.stat().st_size < 4096 and matches_profile(json.loads(path.read_text()), profile),
         "use a fresh directory or the existing private profile with mode 0600")
    import workspace
    workspace.bind(home)
    for name in (*workspace.TREES, "context/objects", "context/assets", "context/imports", "context/music", "context/handles"):
        (home/name).mkdir(mode=0o700, exist_ok=True)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="check prerequisites only")
    for key in ("tenant", "project", "operator"):
        parser.add_argument("--"+key)
    parser.add_argument("--mode", choices=("solo-operator", "strict-host"), default="solo-operator")
    args = parser.parse_args()
    report = prerequisites()
    if not report["missing"] and not args.check:
        try:
            if not all((args.tenant, args.project, args.operator)):
                raise ValueError("provide --tenant, --project and --operator or use --check")
            bootstrap(dict(tenant=args.tenant, project=args.project, operator=args.operator, mode=args.mode))
            report["mode"] = args.mode
            report["workspace"] = "ready"
        except (OSError, ValueError, SystemExit) as exc:
            report["hold"] = str(exc)
    print(json.dumps(report))
    return int(bool(report["missing"] or "hold" in report))


if __name__ == "__main__":
    sys.exit(main())
