"""Private editor brief from assigned, versioned aggregate projections. No provider calls."""
import workspace

import re
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import cut_engine as w
from drive_batch import instant
from review_state import text

ET = ZoneInfo("America/New_York")
METRICS = ("views", "saves", "shares", "comments")
MAX_AGE = timedelta(hours=72)


def counts(raw):
    w.need(isinstance(raw, dict), "missing metric observation")
    out = {k: raw.get(k) for k in METRICS}
    w.need(all(v is None or type(v) is int and v >= 0 for v in out.values()), "invalid metric")
    return out


def fresh(stamp, now):
    observed = instant(stamp)
    w.need(timedelta() <= now - observed <= MAX_AGE, "refresh stale or future aggregate data")
    return observed


def paid_context(summary, now):
    """Optional separate media projection. Configuration and delivery are different observations."""
    if summary is None:
        return None
    fields = ("active_configured", "active_with_impressions", "active_impressions_unknown")
    w.need(isinstance(summary, dict) and summary.get("source_ref") == "analytics/media"
           and text(summary.get("period"), 80) and text(summary.get("revision"), 48)
           and all(type(summary.get(k)) is int and summary[k] >= 0 for k in fields)
           and summary[fields[1]] + summary[fields[2]] <= summary[fields[0]], "invalid paid context")
    fresh(summary.get("checked"), now)
    return {k: summary[k] for k in (*fields, "source_ref", "period", "revision", "checked")}


def delivery_ref(record):
    return dict(work_id=record["work_id"], version=record["version"], sha256=w.digest(record))


def record_delivery(row, plan, folder):
    """Commit with the existing per-version transaction, never through a second writer."""
    selection = w.read(folder/"selection.json")
    chosen = w.accept(plan, selection)
    prior = row.get("deliverable")
    w.need((prior is not None) == (row["state"] == "delivered"),
           "delivery history missing or inconsistent. Check the original verifier")
    record = dict(work_id=row["work_id"], version=row["version"], render_sha256=row["render_sha256"],
                  concept=chosen["id"], recipe=chosen["template"], metrics_status="pending",
                  delivered_at=prior["delivered_at"] if prior else datetime.now(timezone.utc).isoformat())
    if prior is None:
        row["deliverable"] = record
        row["deliverable_sha256"] = w.digest(record)
    else:
        w.need(prior == record and row.get("deliverable_sha256") == w.digest(record),
               "immutable deliverable changed")


def assigned_deliveries(host, refs):
    """Read only the exact private versions assigned to this analytics revision."""
    w.need(isinstance(refs, list) and len(refs) <= 60, "invalid deliverable sample")
    if not refs:
        return
    root = workspace.bind(host)/"state"
    seen = set()
    for ref in refs:
        w.need(isinstance(ref, dict), "invalid deliverable reference")
        job, version = w.key(ref.get("work_id")), w.key(ref.get("version"))
        folder = root/job
        path = folder/(version+".json")
        w.need((job, version) not in seen and version != "current" and not folder.is_symlink()
               and not (folder/".review-write").exists() and path.is_file() and not path.is_symlink(),
               "duplicate or unavailable deliverable")
        seen.add((job, version))
        row = w.read(path)
        item = row.get("deliverable")
        w.need(row.get("state") == "delivered" and row.get("mode") == "private-owner"
               and row.get("disposition") == "pass" and isinstance(item, dict)
               and set(item) == {"work_id","version","render_sha256","concept","recipe","delivered_at","metrics_status"}
               and item["metrics_status"] == "pending" and delivery_ref(item) == ref
               and row.get("deliverable_sha256") == ref["sha256"]
               and (row["work_id"], row["version"], row["render_sha256"]) == (job, version, item["render_sha256"]),
               "deliverable changed or held")
        yield dict(item, source="local-owner-review", observed=counts({}),
                   retention=None, attribution="unknown")


def build(route, docs, *, host=workspace.HOME):
    brief = docs["brief"]
    if "strategy" not in brief and "analytics" not in docs:
        return None
    s = brief.get("strategy")
    a = docs.get("analytics")
    voice = docs["brand"].get("voice")
    w.need(isinstance(s, dict) and s.get("schema") == 1 and isinstance(a, dict),
           "assign a versioned strategy and analytics together")
    w.need(route["intent"] == "organic" and route["platform"] == "instagram"
           and a.get("source_ref") == "analytics/clients" and a.get("feed") == "clients"
           and a.get("owner") == workspace.CLIENT, "wrong organic audience, source or platform")
    w.need(s.get("goal") in METRICS and all(text(s.get(k), 240) for k in
           ("business", "audience", "hypothesis", "check")), "missing creative direction")
    w.need(isinstance(voice, dict) and all(text(voice.get(k), 240) for k in
           ("source_ref", "revision", "direction", "avoid")), "missing voice reference")
    now = datetime.now(timezone.utc)
    checked = fresh(a.get("checked"), now)
    w.need(a.get("version") == 1 and a.get("timezone") == "America/New_York", "wrong aggregate growth projection")
    as_of = fresh(a.get("asOf"), now)
    ch = a.get("channel", {})
    report = ch.get("engagement", {})
    w.need(ch.get("platform") == route["platform"] and report.get("source") == "zernio-account-post-rollup"
           and report.get("coverage") in ("partial", "complete"), "missing organic rollup")
    seen = fresh(report.get("checked"), now)
    w.need(seen <= fresh(ch.get("checked"), now) <= as_of <= checked, "inconsistent feed dates")
    start, end = (date.fromisoformat(a["period"][k]) for k in ("start", "end"))
    w.need((end-start).days == 29 and 1 <= (seen.astimezone(ET).date()-end).days <= 2,
           "expected recent closed 30-day period")
    expected = dict(start=str(start-timedelta(days=30)), end=str(start-timedelta(days=1)))
    w.need(a.get("priorPeriod") == expected, "wrong prior window")
    current = counts(report.get("periodTotals"))
    prior = counts(report.get("priorTotals") or {})
    goal = s["goal"]
    w.need(current[goal] is not None, "unsupported goal metric")
    ledger = []
    rows = ch.get("posts", {}).get("rows", [])
    tags = a.get("tags", {})
    w.need(isinstance(rows, list) and len(rows) <= 60 and isinstance(tags, dict), "unbounded post sample")
    keys = set()
    for row in rows:
        key = row.get("key")
        w.need(isinstance(key, str) and re.fullmatch(r"post-[0-9a-f]{16,64}", key)
               and key not in keys, "ambiguous post source")
        keys.add(key)
        if key not in tags:
            continue
        labels = tags[key]
        w.need(isinstance(labels, list) and 1 <= len(labels) <= 8 and all(text(x, 40) for x in labels),
               "invalid reviewed creative tags")
        published = instant(row["publishedAt"])
        w.need(row.get("source") in ("native-public-post", "zernio-post-snapshot")
               and published <= fresh(row.get("checked"), now) <= as_of
               and start-timedelta(days=30) <= published.astimezone(ET).date() <= end,
               "post outside source window")
        ledger.append(dict(key=key, tags=labels, source=row["source"], published=row["publishedAt"],
                           checked=row["checked"], observed=counts(row.get("metrics", {})),
                           retention=None, attribution="unknown"))
    w.need(set(tags) <= keys, "creative tags lack exact post evidence")
    ledger.extend(assigned_deliveries(host, a.get("deliverables", [])))
    kit = {}
    if route.get("brand_kit_sha256"):
        approved = w.brand.active(route["brand_kit_sha256"])
        if "style_profile" in approved:
            kit["style_profile"] = approved["style_profile"]
        kit["brand_kit"] = dict(voice=approved["voice"],visual=approved["visual"],
                                sha256=route["brand_kit_sha256"])
    return dict(**kit, schema=1, author=w.key(s.get("author")), business=s["business"], voice={
        k: voice[k] for k in ("source_ref","revision","direction","avoid")},
        audience=s["audience"], goal=goal, hypothesis=s["hypothesis"], next_check=s["check"],
        evidence=dict(feed=a["source_ref"], revision=a["revision"], checked=report["checked"],
                      source=report["source"], platform=ch["platform"], coverage=report["coverage"],
                      period=[str(start), str(end)], current=current, prior=prior,
                      prior_period=[expected["start"], expected["end"]]),
        learning_ledger=ledger, paid_context=paid_context(a.get("paid_context"), now),
        limits="Synced post totals only. No retention, causal lift, organic-only distribution or sales inferred.")


def match(plan, packet):
    pin = packet.get("research_sha256")
    if pin is None:
        w.need("research_sha256" not in plan, "reviewed brief assignment removed")
        return
    w.need(plan.get("research_sha256") == pin, "bind the exact reviewed brief")
    for concept in plan["concepts"]:
        tags = concept.get("creative_tags")
        w.need(isinstance(tags, list) and 1 <= len(tags) <= 8 and all(text(x, 40) for x in tags),
               "tag each proposed treatment")
        w.need("benchmark" not in concept and concept.get("evidence_status") == "hypothesis",
               "keep measured evidence in the reviewed brief")


def project(client, revision, checked, tags, *, deliverables=None):
    """Trusted owner only. Reduce an already-read aggregate client row before staging analytics."""
    w.need(client.get("id") == workspace.CLIENT and type(revision) is int and revision > 0, "wrong feed owner")
    growth = client["organic"]["growth"]
    candidates = [c for c in growth["channels"] if c.get("platform") == "instagram"]
    w.need(len(candidates) == 1, "one verified Cut Desk Instagram channel required")
    ch = candidates[0]
    engagement = ch["engagement"]
    report = {k: engagement[k] for k in ("source","checked","coverage")}
    for k in ("periodTotals","priorTotals"):
        report[k] = counts(engagement.get(k) or {})
    rows = []
    for p in ch.get("posts", {}).get("rows", []):
        if p.get("key") in tags:
            row = {k: p[k] for k in ("key","source","checked","publishedAt")}
            rows.append(dict(row, metrics=counts(p.get("metrics") or {})))
    return dict(source_ref="analytics/clients", revision=str(revision),
                **({"deliverables": deliverables} if deliverables is not None else {}),
                feed="clients", owner=workspace.CLIENT, checked=checked, tags=tags,
                version=growth["version"], timezone=growth["timezone"], asOf=growth["asOf"],
                period={k:growth["period"][k] for k in ("start","end")},
                priorPeriod={k:growth["priorPeriod"][k] for k in ("start","end")},
                channel=dict(platform="instagram",checked=ch["checked"],
                             engagement=report, posts=dict(rows=rows)))
