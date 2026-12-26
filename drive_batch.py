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
    need(isinstance(seal,dict) and set(seal)=={"trusted_host_event","actor","assignment_id","shoot_completed","manifest_digest","at"} and seal["trusted_host_event"] is True and b["audience"].get(seal["actor"]) in ("owner","writer") and seal["assignment_id"]==b["assignment_id"] and seal["shoot_completed"] is True and instant(observation["event"]["end"])<=instant(seal["at"])<=now and seal["manifest_digest"]==sha,"missing or stale authenticated footage-ready event")
    need(route.get("work_id")==job,"sealed batch must reuse its derived private work ID")
    return {"job_id":job,"manifest_sha256":sha,"verified_sources":len(manifest["sources"]),"provider_called":False,"model_invoked":False,"publication_authorized":False}


def read_current(host, route, docs, *, required=False):
    """Observe owner-staged metadata outside immutable editorial context; does not call Drive."""
    if docs["shoot"].get("drive_batch") is None:
        return verify(route,docs,required=required)
    import host_route
    observed=host_route.load_record(host/"drive-batches",route["work_id"])
    return verify(route,docs,observed,required=required)
