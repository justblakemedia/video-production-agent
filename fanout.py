#!/usr/bin/env python3
"""Fan one approved private delivery out to handle/platform post packs. Never publishes."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile

sys.dont_write_bytecode = True
import workspace
from common import need, file_digest, json_digest

SCHEMA_HANDLE = 1
SCHEMA_PACK = "fanout-post-pack/1"
SCHEMA_BUNDLE = "fanout-manifest/1"
HANDLE_ID = r"[A-Za-z0-9_-]{1,64}"
JOB_ID = r"[a-z0-9][a-z0-9_-]{0,63}"
SHA = r"[a-f0-9]{64}"
MAX_HANDLES = 12
MAX_JSON = 64 * 1024
MAX_MP4 = 2 * 1024 * 1024 * 1024

# Planning limits for vertical short-form posts. Safe zones describe the 1080x1920 frame.
PLATFORMS = {
    "instagram": dict(max_caption_chars=2200, aspect="9:16",
                      safe_zone="keep text and faces clear of the top 250px, bottom 420px and right 120px"),
    "tiktok": dict(max_caption_chars=2200, aspect="9:16",
                   safe_zone="keep text and faces clear of the top 150px, bottom 440px and right 140px"),
    "shorts": dict(max_caption_chars=5000, aspect="9:16",
                   safe_zone="keep text and faces clear of the top 200px, bottom 400px and right 150px"),
    "facebook": dict(max_caption_chars=2200, aspect="9:16",
                     safe_zone="keep text and faces clear of the top 250px, bottom 420px and right 120px"),
    "linkedin": dict(max_caption_chars=3000, aspect="9:16",
                     safe_zone="keep text and faces clear of the top 200px, bottom 350px and right 100px"),
    "x": dict(max_caption_chars=280, aspect="9:16",
              safe_zone="keep text and faces clear of the top 150px, bottom 300px and right 100px"),
    "threads": dict(max_caption_chars=500, aspect="9:16",
                    safe_zone="keep text and faces clear of the top 200px, bottom 350px and right 100px"),
    "snapchat": dict(max_caption_chars=160, aspect="9:16",
                     safe_zone="keep text and faces clear of the top 250px, bottom 450px and right 120px"),
}
HANDLE_FIELDS = {"schema", "id", "handle", "role", "platforms", "voice_angle", "cta_template",
                 "tenant", "project"}
SECRET_KEY = re.compile(r"token|secret|passw|passwd|credential|api[-_]?key|cookie|auth|private[-_]?key|session",
                        re.I)
CREDENTIAL_URL = re.compile(r"[a-z][a-z0-9+.-]*://[^/\s]*@", re.I)
SECRET_VALUE = re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9_-]{20,}|xox[abprs]-|AKIA[0-9A-Z]{16}|"
                          r"-----BEGIN [A-Z ]*PRIVATE KEY)")


def owned(path, *, directory=False, limit=None, label="file"):
    """Require an owner-only, link-free path inside the trusted workspace."""
    path = Path(path)
    need(path.is_absolute() and path.is_relative_to(workspace.HOME), label + " outside workspace")
    probe = path
    while True:
        need(not probe.is_symlink(), "unsafe link at " + label)
        if probe == workspace.HOME:
            break
        probe = probe.parent
    need(path.exists(), label + " unavailable")
    stat = path.stat()
    need(stat.st_uid == os.getuid() and not stat.st_mode & 0o077, label + " must be owner only")
    if directory:
        need(path.is_dir(), label + " must be a directory")
    else:
        need(path.is_file() and stat.st_nlink == 1, label + " must be a single-link regular file")
        need(limit is None or stat.st_size <= limit, label + " too large")
    return path


def read_json(path, label):
    try:
        return json.loads(owned(path, limit=MAX_JSON, label=label).read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ValueError(label + " is not valid JSON") from None


def text(value, limit):
    return (isinstance(value, str) and 0 < len(value.strip()) and len(value) <= limit
            and value.isprintable())


def no_secrets(value):
    if isinstance(value, dict):
        for key, item in value.items():
            need(isinstance(key, str) and not SECRET_KEY.search(key), "credential-like field in handle config")
            no_secrets(item)
    elif isinstance(value, list):
        for item in value:
            no_secrets(item)
    elif isinstance(value, str):
        need(not CREDENTIAL_URL.search(value) and not SECRET_VALUE.search(value),
             "credential-like value in handle config")


def handle_id(value):
    need(isinstance(value, str) and re.fullmatch(HANDLE_ID, value), "invalid handle id")
    return value


def load_handle(name):
    name = handle_id(name)
    folder = owned(workspace.HOME / "context" / "handles", directory=True, label="handles folder")
    doc = read_json(folder / (name + ".json"), "handle profile")
    need(isinstance(doc, dict), "invalid handle profile")
    no_secrets(doc)
    need(set(doc) - {"hashtag_limit"} == HANDLE_FIELDS and doc["schema"] == SCHEMA_HANDLE,
         "invalid handle profile fields")
    need(doc["id"] == name, "handle id does not match its file")
    need(doc["tenant"] == workspace.CLIENT and doc["project"] == workspace.PROJECT,
         "handle profile belongs to another tenant or project")
    need(isinstance(doc["handle"], str) and re.fullmatch(r"@[A-Za-z0-9._]{1,30}", doc["handle"]),
         "invalid handle name")
    need(isinstance(doc["role"], str) and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,31}", doc["role"]),
         "invalid handle role")
    platforms = doc["platforms"]
    need(isinstance(platforms, list) and platforms and len(platforms) <= len(PLATFORMS)
         and all(isinstance(p, str) and p in PLATFORMS for p in platforms)
         and len(set(platforms)) == len(platforms), "unsupported or empty handle platforms")
    need(text(doc["voice_angle"], 300) and text(doc["cta_template"], 200), "invalid handle voice or CTA")
    if "hashtag_limit" in doc:
        need(type(doc["hashtag_limit"]) is int and 0 <= doc["hashtag_limit"] <= 30, "invalid hashtag limit")
    return doc


def inside(value):
    """Resolve a CLI path (absolute or relative to the workspace) without following links."""
    need(isinstance(value, str) and value and "\x00" not in value, "invalid delivery path")
    raw = Path(value)
    need(".." not in raw.parts, "delivery path traversal refused")
    path = raw if raw.is_absolute() else workspace.HOME / raw
    need(path.is_relative_to(workspace.HOME), "delivery outside workspace")
    return path


def approved_delivery(job, delivery):
    need(isinstance(job, str) and re.fullmatch(JOB_ID, job), "invalid job id")
    workspace.bind(workspace.HOME)
    jobdir = owned(workspace.HOME / "jobs" / job, directory=True, label="job folder")
    folder = owned(jobdir / "delivery", directory=True, label="delivery folder")
    path = inside(delivery)
    expected = None
    if path.suffix == ".json":
        manifest = read_json(path, "delivery manifest")
        need(isinstance(manifest, dict) and {"file", "sha256"} <= set(manifest)
             and set(manifest) <= {"file", "sha256", "job_id", "version", "publication_authorized"}
             and manifest.get("job_id", job) == job
             and manifest.get("publication_authorized", False) is False
             and isinstance(manifest["file"], str)
             and re.fullmatch(SHA + r"\.mp4", manifest["file"])
             and isinstance(manifest["sha256"], str) and re.fullmatch(SHA, manifest["sha256"]),
             "invalid delivery manifest")
        expected = manifest["sha256"]
        need(manifest["file"] == expected + ".mp4", "delivery manifest name and digest differ")
        target = path.parent / manifest["file"]
    elif path.is_dir() and not path.is_symlink():
        owned(path, directory=True, label="delivery folder")
        need(path == folder, "use the job's private delivery folder")
        files = sorted(p.name for p in path.iterdir() if re.fullmatch(SHA + r"\.mp4", p.name))
        need(len(files) == 1, "delivery folder must hold exactly one delivered MP4; name the file instead")
        target = path / files[0]
    else:
        target = path
    need(target.parent == folder and re.fullmatch(SHA + r"\.mp4", target.name),
         "source must be the job's private delivery MP4")
    owned(target, limit=MAX_MP4, label="delivery MP4")
    sha = file_digest(target)
    need(target.name == sha + ".mp4" and (expected is None or expected == sha), "delivery MP4 digest mismatch")

    catalog = read_json(workspace.HOME / "catalog" / (job + ".json"), "catalog record")
    need(isinstance(catalog, dict) and catalog.get("client_id") == workspace.CLIENT
         and catalog.get("mode") == "private-owner", "job is not a private owner job")
    statedir = owned(workspace.HOME / "state" / job, directory=True, label="job state")
    need(not (statedir / ".review-write").exists(), "pending review transaction")
    matches = []
    for row_path in sorted(statedir.glob("*.json")):
        if row_path.name == "current.json":
            continue
        row = read_json(row_path, "version record")
        if isinstance(row, dict) and row.get("render_sha256") == sha:
            matches.append((row_path, row))
    need(matches, "no version record for this delivery")
    for row_path, row in matches:
        version = row.get("version")
        need(row.get("state") == "delivered" and row.get("disposition") == "pass"
             and row.get("mode") == "private-owner" and row.get("work_id") == job
             and isinstance(version, str) and row_path.name == version + ".json"
             and row.get("critic_reference") and catalog.get("versions", {}).get(version) == row.get("plan_sha256"),
             "delivery is not an approved private delivery")
        item = row.get("deliverable")
        need(isinstance(item, dict) and item.get("render_sha256") == sha and item.get("work_id") == job
             and item.get("version") == version and row.get("deliverable_sha256") == json_digest(item),
             "delivery record missing or changed")
    versions = sorted(row["version"] for _, row in matches)
    record = dict(job_id=job, versions=versions, render_sha256=sha,
                  file=str(target.relative_to(workspace.HOME)))
    return record, target


def caption(hook, handle, limit):
    parts = [p.strip() for p in (hook, handle["voice_angle"], handle["cta_template"]) if p and p.strip()]
    draft = " ".join(" ".join(parts).split())
    if len(draft) > limit:
        cut = draft[:limit]
        if " " in cut and not draft[limit].isspace():
            cut = cut[:cut.rfind(" ")]
        draft = cut.rstrip()
    need(len(draft) <= limit, "caption exceeds platform limit")
    return draft


def plan_slots(handles, platforms, hook):
    need(isinstance(handles, list) and 0 < len(handles) <= MAX_HANDLES, "provide 1 to 12 handles")
    ids = [handle_id(h) for h in handles]
    need(len(set(ids)) == len(ids), "duplicate handle id")
    if platforms:
        need(all(isinstance(p, str) and p in PLATFORMS for p in platforms)
             and len(set(platforms)) == len(platforms), "unsupported or duplicate platform")
    need(hook is None or hook == "" or text(hook, 500), "invalid caption hook")
    slots = []
    for name in sorted(ids):
        doc = load_handle(name)
        chosen = [p for p in doc["platforms"] if not platforms or p in platforms]
        need(chosen, "handle has none of the requested platforms")
        for platform in sorted(chosen):
            slots.append((doc, platform))
    return slots


def documents(job, record, slots, hook):
    packs = {}
    for doc, platform in slots:
        spec = PLATFORMS[platform]
        pack = dict(schema=SCHEMA_PACK, tenant=workspace.CLIENT, project=workspace.PROJECT, job_id=job,
                    handle_id=doc["id"], handle=doc["handle"], role=doc["role"], platform=platform,
                    voice_angle=doc["voice_angle"],
                    caption_draft=caption(hook, doc, spec["max_caption_chars"]),
                    cta=doc["cta_template"], source_mp4_sha256=record["render_sha256"],
                    source_mp4_file=record["file"],
                    platform_spec=dict(spec, **({"hashtag_limit": doc["hashtag_limit"]}
                                                if "hashtag_limit" in doc else {})),
                    publication_authorized=False, requires_operator_approval=True)
        packs[f"{doc['id']}/{platform}/post-pack.json"] = pack
    bundle = json_digest(dict(source=record, packs=packs, hook=hook or ""))
    manifest = dict(schema=SCHEMA_BUNDLE, tenant=workspace.CLIENT, project=workspace.PROJECT, job_id=job,
                    source_delivery=record, source_delivery_sha256=json_digest(record),
                    source_mp4_sha256=record["render_sha256"],
                    handles=sorted({doc["id"] for doc, _ in slots}),
                    platforms=sorted({p for _, p in slots}),
                    handle_count=len({doc["id"] for doc, _ in slots}),
                    platform_count=len({p for _, p in slots}), slot_count=len(packs),
                    slots=[dict(handle_id=p["handle_id"], platform=p["platform"], file=name,
                                post_pack_sha256=json_digest(p)) for name, p in sorted(packs.items())],
                    bundle_sha256=bundle, publication_authorized=False, requires_operator_approval=True)
    return bundle, dict(packs, **{"fanout-manifest.json": manifest}), manifest


def encoded(doc):
    return (json.dumps(doc, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()


def check_bundle(folder, docs):
    owned(folder, directory=True, label="fan-out bundle")
    found = set()
    for base, dirs, files in os.walk(folder):
        for name in dirs:
            owned(Path(base) / name, directory=True, label="fan-out bundle")
        for name in files:
            found.add(str((Path(base) / name).relative_to(folder)))
    need(found == set(docs), "fan-out bundle changed")
    for name, doc in docs.items():
        path = owned(folder / name, limit=MAX_JSON, label="fan-out file")
        need(path.read_bytes() == encoded(doc), "fan-out bundle changed")


def build(job, delivery, handles, platforms=None, hook=None):
    os.umask(0o077)
    record, _ = approved_delivery(job, delivery)
    slots = plan_slots(handles, platforms, hook)
    bundle, docs, manifest = documents(job, record, slots, hook)
    root = workspace.HOME / "delivery"
    for part in (root, root / job, root / job / "fanout"):
        need(not part.is_symlink(), "unsafe fan-out folder link")
        part.mkdir(mode=0o700, exist_ok=True)
        owned(part, directory=True, label="fan-out folder")
    target = root / job / "fanout" / bundle
    if target.exists() or target.is_symlink():
        check_bundle(target, docs)
    else:
        tmp = Path(tempfile.mkdtemp(dir=target.parent, prefix=".building-"))
        try:
            for name, doc in docs.items():
                path = tmp / name
                path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "wb") as f:
                    f.write(encoded(doc))
            check_bundle(tmp, docs)
            # Re-verify the source right before committing the bundle.
            need(approved_delivery(job, delivery)[0] == record, "delivery changed during fan-out")
            os.rename(tmp, target)
        finally:
            if tmp.exists():
                shutil.rmtree(tmp)
    return dict(manifest, bundle_dir=str(target.relative_to(workspace.HOME)))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build", help="build a fan-out bundle from an approved private delivery")
    b.add_argument("--job", required=True)
    b.add_argument("--delivery", required=True, help="delivery folder, delivered MP4, or delivery manifest JSON")
    b.add_argument("--handles", nargs="+", required=True)
    b.add_argument("--platforms", nargs="+")
    b.add_argument("--caption-hook")
    v = sub.add_parser("validate-handle", help="validate one handle profile")
    v.add_argument("handle_id")
    args = parser.parse_args(argv)
    try:
        if args.command == "validate-handle":
            workspace.bind(workspace.HOME)
            doc = load_handle(args.handle_id)
            out = dict(handle_id=doc["id"], handle=doc["handle"], role=doc["role"],
                       platforms=sorted(doc["platforms"]), valid=True, publication_authorized=False)
        else:
            out = build(args.job, args.delivery, args.handles, args.platforms, args.caption_hook)
        print(json.dumps(out, sort_keys=True))
        return 0
    except (ValueError, OSError, KeyError, TypeError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) else "check the assigned workspace files"
        print(json.dumps(dict(state="held", reason=reason, publication_authorized=False), sort_keys=True))
        return 1


if __name__ == "__main__":
    sys.exit(main())
