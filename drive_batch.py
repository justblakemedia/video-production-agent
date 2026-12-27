"""Private calendar/Drive upload preflight; never claims a provider read or specialist run.

The trusted owner host must stage observed connector records and byte custody after authenticating
the footage-ready event. This deterministic module is not a Google OAuth client or a webhook.
No network, public URLs, queue allocation, model, or publication action occurs here.
"""
import workspace

import hashlib
import json
import re
from datetime import datetime, timezone

def need(ok, why):
    if not ok:
        raise ValueError(why)

def digest(value):
    # Same encoding as cut_engine.digest (also used by context/route records).
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()

def instant(value):
    need(type(value) is str, "timestamp required")
    result=datetime.fromisoformat(value.replace("Z","+00:00"))
    need(result.tzinfo is not None,"timezone required")
    return result

def asset_id(file_id):
    need(type(file_id) is str and bool(re.fullmatch(r"[A-Za-z0-9_-]{8,256}",file_id)),"invalid Drive source ID")
    return "d"+hashlib.sha256(file_id.encode()).hexdigest()[:32]

def named_access(item, audience):
    need(item.get("source_visibility_status") == "permission_metadata_available", "unknown audience")
    perms = item.get("permissions")
    need(isinstance(perms, list) and len(perms) == len(audience)
         and all(isinstance(p, dict) and p.get("type") == "user"
                 and p.get("emailAddress") in audience for p in perms), "broader or unknown access")
    need({p["emailAddress"]:p.get("role") for p in perms} == audience, "named roles changed")


def file_inventory(folder_id, listing, verified, audience):
    need(isinstance(listing,dict) and listing.get("complete") is True and not listing.get("next_page_token"),"incomplete folder listing")
    rows=listing.get("files")
    need(isinstance(rows,list) and 1<=len(rows)<=12,"sealed batch must have 1-12 direct clips")
    need(isinstance(verified,dict),"byte custody not supplied")
    found={}; total=0
    for row in rows:
        need(isinstance(row,dict),"malformed file listing")
        ident=row.get("id");key=asset_id(ident)
        need(key not in found and row.get("file_or_folder")=="file" and row.get("mime_type") in {"video/mp4","video/quicktime","video/x-m4v"} and row.get("parent_ids")==[folder_id],"duplicate or not a direct supported video")
        need(row.get("can_download") is True, "source download not authorized")
        need(row.get("source_visibility_status")=="permission_metadata_available","source audience not verified")
        perms=row.get("permissions")
        need(isinstance(perms,list) and len(perms)==len(audience) and all(isinstance(p,dict) and p.get("type")=="user" and p.get("emailAddress") in audience and p.get("role") in ("owner","writer","reader") for p in perms),"source has broader or unknown access")
        need({p["emailAddress"] for p in perms}==set(audience) and sum(p["role"]=="owner" for p in perms)==1,"source audience changed")
        named_access(row,audience)
        instant(row.get("modified_time"))
        src=verified.get(ident)
        need(isinstance(src,dict) and type(src.get("size")) is int and type(src.get("sha256")) is str,"observed bytes unavailable")
        size=row.get("size")
        need(type(size) in (str,int) and re.fullmatch(r"[0-9]+",str(size)) is not None,"invalid source size")
        size=int(size);total+=size
        sha=src["sha256"]
        need(0<size<=512*1024*1024 and total<=1024*1024*1024 and src["size"]==size and src.get("modified_time")==row["modified_time"] and re.fullmatch(r"[0-9a-f]{64}",sha),"byte custody mismatch")
        need(not row.get("sha256_checksum") or row["sha256_checksum"]==sha,"provider checksum mismatch")
        found[key]={"file_id":ident,"asset_id":key,"sha256":sha,"size":size,"modified_time":row["modified_time"],"mime_type":row["mime_type"]}
    need(set(verified)=={x["file_id"] for x in found.values()},"unexpected materialized bytes")
    return [found[k] for k in sorted(found)]

def filenames(files):
    need(isinstance(files, dict) and 1 <= len(files) <= 12
         and all(type(f) is str and re.fullmatch(r"[A-Za-z0-9_-]{1,100}\.(mp4|mov|m4v)", f, re.I | re.ASCII)
                 for f in files.values())
         and len({name.casefold() for name in files.values()}) == len(files),
         "unsafe or duplicate source filename")


def snapshot(binding, event, folder, before, after, verified, docs, *, now=None):
    """Build a canonical source manifest from actual host-observed inputs.

    For an explicit one-shoot pilot without calendar mapping, do not use this path.
    A calendar booking is only a candidate; the separate owner seal proves the drop is ready.
    """
    now=now or datetime.now(timezone.utc)
    expected={"schema","assignment_id","client","owner_project","calendar_id","event_uid","occurrence_start","raw_folder_id","audience","brief_revision","brand_revision","rights_revision"}
    need(isinstance(binding,dict) and set(binding)==expected and binding["schema"]==1 and binding["client"]==workspace.CLIENT and binding["owner_project"]==workspace.PROJECT,"bad private shoot binding")
    need(type(binding["assignment_id"]) is str and bool(binding["assignment_id"].strip()),"missing assignment")
    need(event.get("calendar_id")==binding["calendar_id"] and event.get("i_cal_uid")==binding["event_uid"] and instant(event.get("original_start_time") or event.get("start"))==instant(binding["occurrence_start"]),"calendar occurrence differs")
    need(event.get("status")=="confirmed" and event.get("my_response_status")!="declined" and instant(event.get("end"))<=now,"calendar incomplete or cancelled")
    need(folder.get("id")==binding["raw_folder_id"] and folder.get("mime_type")=="application/vnd.google-apps.folder" and folder.get("source_visibility_status")=="permission_metadata_available","folder audience not verified")
    audience=binding["audience"]
    need(isinstance(audience,dict) and bool(audience) and list(audience.values()).count("owner")==1 and all(type(k) is str and "@" in k and v in ("owner","writer","reader") for k,v in audience.items()),"invalid scoped audience")
    named_access(folder,audience)
    for name,listing in (("first",before),("second",after)):
        t=instant(listing.get("observed_at"))
        need(0<=(now-t).total_seconds()<=1800,"stale connector "+name+" snapshot")
    need(instant(before["observed_at"])<=instant(after["observed_at"]),"unordered inventory observations")
    for name,evidence in (("folder",folder),("calendar",event)):
        observed_at=instant(evidence.get("observed_at"))
        need(instant(after["observed_at"])<=observed_at<=now and (now-observed_at).total_seconds()<=1800,"stale or out-of-order "+name+" observation")
    first=file_inventory(binding["raw_folder_id"],before,verified,audience);last=file_inventory(binding["raw_folder_id"],after,verified,audience)
    need(first==last,"batch changed during materialization")
    for kind in ("brief","brand","rights"):
        need(binding[kind+"_revision"]==docs[kind].get("revision"),"changed scoped "+kind)
    need(len({x["sha256"] for x in first}) == len(first), "duplicate source bytes in shoot")
    expected_assets={x["asset_id"]:x["sha256"] for x in first}
    need(docs["shoot"].get("assets")==expected_assets and set(docs["shoot"].get("files") or {})==set(expected_assets),"Drive batch not assigned to the current shoot")
    filenames(docs["shoot"]["files"])
    grants=docs["rights"].get("assets")
    need(isinstance(grants,dict) and set(grants)==set(expected_assets),"rights record does not cover exact batch")
    for ident,sha in expected_assets.items():
        g=grants[ident]
        # This initial pilot is review-only, not an organic or paid release grant.
        need(isinstance(g,dict) and g.get("sha256")==sha and g.get("private_edit") is True and g.get("uses")==["review"],"missing exact review-only rights")
    # Pin actual current context content, not only nominal revision names. work_id is derived
    # from this manifest, and the nested seal is itself an attestation of it: omit only those
    # self-references to keep the canonical manifest stable before/after assigning the work ID.
    context_sha256={}
    for kind,record in docs.items():
        need(isinstance(record,dict),"invalid scoped context")
        clean={k:v for k,v in record.items() if k!="work_id" and not(kind=="shoot" and k=="drive_batch")}
        context_sha256[kind]=digest(clean)
    return {"binding":binding,"sources":first,"context_sha256":context_sha256,"rights_sha256":digest(grants),"publication_authorized":False}

def verify(route, docs, observation=None, *, required=False, now=None):
    """Confirm existing owner route is the sealed batch. Returns None for other legacy private work."""
    batch=docs["shoot"].get("drive_batch")
    if batch is None:
        need(not required and not re.fullmatch(r"desk-[0-9a-f]{28}",str(route.get("work_id",""))),"calendar/Drive batch and ready seal required")
        return None
    need(isinstance(batch,dict) and set(batch)=={"binding","seal"},"unsupported stable Drive seal shape")
    need(isinstance(observation,dict) and set(observation)=={"event","folder","before","after","verified_bytes"},"fresh owner connector observation required")
    now=now or datetime.now(timezone.utc)
    b=batch["binding"]
    need(route.get("client")==b.get("client") and route.get("owner_project")==b.get("owner_project") and route.get("intent")=="organic","wrong review-only route")
    manifest=snapshot(b,observation["event"],observation["folder"],observation["before"],observation["after"],observation["verified_bytes"],docs,now=now)
    sha=digest(manifest);job="desk-"+sha[:28]
    seal=batch["seal"]
    need(isinstance(seal, dict), "invalid footage-ready seal")
    if seal.get("origin") == workspace.SOLO_ORIGIN:
        from host_route import load_record
        need(set(seal) == {"origin", "event_id", "event_sha256"} and workspace.CONFIG["mode"] == "solo-operator",
             "solo intake seal requires solo-operator mode")
        event_pin = seal["event_sha256"]
        seal = load_record(workspace.HOME/"trusted-events", seal["event_id"])
        need(digest(seal) == event_pin, "solo intake approval changed")
        need(seal.get("origin") == workspace.SOLO_ORIGIN and seal.get("op") == "approve-intake"
             and seal.get("work_id") == job and seal.get("tenant") == workspace.CLIENT
             and seal.get("project") == workspace.PROJECT, "solo intake approval scope mismatch")
    else:
        need(set(seal) == {"trusted_host_event","actor","assignment_id","shoot_completed","manifest_digest","at"}
             and seal["trusted_host_event"] is True, "authenticated host intake seal required")
    need(b["audience"].get(seal["actor"]) in ("owner","writer")
         and seal["assignment_id"] == b["assignment_id"] and seal["shoot_completed"] is True
         and instant(observation["event"]["end"]) <= instant(seal["at"]) <= now
         and seal["manifest_digest"] == sha, "missing or stale footage-ready decision")
    need(route.get("work_id")==job,"sealed batch must reuse its derived private work ID")
    return {"job_id":job,"manifest_sha256":sha,"verified_sources":len(manifest["sources"]),"provider_called":False,"model_invoked":False,"publication_authorized":False}


def read_current(host, route, docs, *, required=False):
    """Observe owner-staged metadata outside immutable editorial context; does not call Drive."""
    if docs["shoot"].get("drive_batch") is None:
        return verify(route,docs,required=required)
    import host_route
    observed=host_route.load_record(host/"drive-batches",route["work_id"])
    pin = verify(route,docs,observed,required=required)
    if not workspace.LAB:
        require_provider_pins(observed,docs)
    return pin


def _observed(driver, binding, ids, prior=None):
    """Require provider hashes before asking for bytes. Only the trusted driver sees IDs."""
    event, folder, listing = driver.observe(dict(binding), tuple(ids))
    need(folder.get("trashed") is False and not folder.get("drive_id"), "folder unavailable")
    need(isinstance(listing.get("files"), list) and 1 <= len(listing["files"]) <= 12,
         "sealed batch must have 1-12 direct clips")
    claimed = {}
    for row in listing["files"]:
        need(row.get("trashed") is False and not row.get("drive_id") and row.get("sha256_checksum"),
             "source unavailable or provider digest missing")
        claimed[row["id"]] = dict(size=int(row["size"]), sha256=row["sha256_checksum"],
                                  modified_time=row["modified_time"])
    need(set(claimed)==set(ids), "wrong source set")
    return dict(event=event, folder=folder, before=prior or listing, after=listing, verified_bytes=claimed)


def candidate(binding, docs, driver):
    """Compute a proposal only. The authenticated host must seal this digest separately."""
    import time
    ids = docs["shoot"]["drive_ids"]
    need(not workspace.LAB and type(docs["rights"].get("expires")) is int
         and docs["rights"]["expires"] > time.time(), "unexpired private assignment required")
    need(isinstance(ids, dict) and 1 <= len(ids) <= 12 and set(ids) == set(docs["shoot"]["files"])
         and all(asset_id(fid) == key for key, fid in ids.items()), "unassigned Drive ID")
    need(binding["client"] == workspace.CLIENT and binding["owner_project"] == workspace.PROJECT,
         "wrong connector scope")
    filenames(docs["shoot"]["files"])
    observed = _observed(driver, binding, ids.values())
    manifest = snapshot(binding, observed["event"], observed["folder"], observed["before"],
                        observed["after"], observed["verified_bytes"], docs)
    sha = digest(manifest)
    return dict(job_id="desk-"+sha[:28], manifest_sha256=sha, state="awaiting_authenticated_seal",
                publication_authorized=False)


def stage(host, job, version, driver):
    """Private host interface. Never accept a driver or source path from a web request."""
    import fcntl
    import os
    import tempfile
    import dispatch as d
    import host_route
    import cut_engine as w
    from pathlib import Path

    need(not workspace.LAB, "private profile required")
    host = d.root_ok(workspace.bind(host))
    private = d.root_ok(host/"jobs"/w.key(job))
    version = w.key(version)
    target = private/"sources"
    with (private/".intake-lock").open("a") as lock, tempfile.TemporaryDirectory(dir=private) as name:
        fcntl.flock(lock, fcntl.LOCK_EX)
        records = host/"drive-batches"
        records.mkdir(mode=0o700,exist_ok=True)
        # An unsuccessful refresh cannot leave an earlier success usable.
        (records/(job+".json")).unlink(missing_ok=True)
        catalog = d.record(host/"catalog",job)
        need(catalog["mode"]=="private-owner" and catalog["client_id"]==workspace.CLIENT, "wrong catalog")
        route, docs = host_route.route(host,job,version,catalog)
        shoot = docs["shoot"]
        files = shoot["files"]
        ids = shoot["drive_ids"]
        binding = shoot["drive_batch"]["binding"]
        need(isinstance(ids,dict) and 1<=len(ids)<=12 and set(ids)==set(files)
             and all(asset_id(v)==k for k,v in ids.items()), "unassigned Drive ID")
        filenames(files)
        need(binding["client"]==workspace.CLIENT and binding["owner_project"]==workspace.PROJECT,
             "wrong connector scope")
        def still_authorized():
            workspace.bind(host)
            need(d.record(host/"catalog",job)==catalog and
                 host_route.route(host,job,version,catalog)==(route,docs),"authority changed")

        grants = docs["rights"]["assets"]
        need(set(ids)==set(shoot["assets"])==set(grants)
             and all(g.get("private_edit") is True and g.get("uses")==["review"]
                     and g["sha256"]==shoot["assets"][k] for k,g in grants.items()),
             "private review only")
        first = _observed(driver,binding,ids.values())
        pin = verify(route,docs,first,required=True)
        reuse = target.exists()
        incoming = target if reuse else Path(name)
        need(not reuse or (target.is_dir() and {p.name for p in target.iterdir()}==set(files.values())),
             "existing source inventory drift")
        measured = {}
        for key,fid in ids.items():
            still_authorized()
            path = incoming/files[key]
            expected = first["verified_bytes"][fid]
            if not reuse:
                with path.open("xb") as out:
                    os.fchmod(out.fileno(),0o600)
                    for chunk in driver.chunks(fid):
                        still_authorized()
                        need(isinstance(chunk,bytes) and 0<len(chunk)<=4*1024*1024
                             and out.tell()+len(chunk)<=expected["size"],"oversized transfer")
                        out.write(chunk)
                    out.flush()
                    os.fsync(out.fileno())
            need(path.is_file() and not path.is_symlink() and path.stat().st_nlink==1, "unsafe source")
            measured[fid] = dict(size=path.stat().st_size,sha256=w.sha(path),modified_time=expected["modified_time"])
            need(measured[fid]==expected, "source bytes differ")
        final = _observed(driver,binding,ids.values(),first["before"])
        need(final["verified_bytes"]==measured, "provider digest changed")
        final["verified_bytes"] = measured
        still_authorized()
        require_provider_pins(final,docs)
        need(verify(route,docs,final,required=True)==pin,"source authority changed")
        need(set(p.name for p in incoming.iterdir())==set(files.values())
             and all(w.sha(incoming/files[k])==measured[fid]["sha256"] for k,fid in ids.items()),
             "staged bytes changed")
        still_authorized()
        if not reuse:
            incoming.rename(target)
        d.atomic(records/(job+".json"),final)
        return pin


def require_provider_pins(obs, docs):
    """Enforce the one-shoot provider evidence contract for playback as well as staging."""
    ids = docs["shoot"]["drive_ids"]
    need(obs["folder"].get("trashed") is False and not obs["folder"].get("drive_id")
         and set(ids.values())==set(obs["verified_bytes"])
         and all(asset_id(fid)==k for k,fid in ids.items()), "invalid Drive assignment")
    for listing in (obs["before"],obs["after"]):
        for row in listing["files"]:
            need(row.get("trashed") is False and not row.get("drive_id")
                 and row.get("sha256_checksum")==obs["verified_bytes"][row["id"]]["sha256"],
                 "missing current provider digest")
