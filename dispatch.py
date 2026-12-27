"""Owner-local dispatch adapter. Not a network endpoint or a certified agent route."""
import sys
sys.dont_write_bytecode = True
import workspace


import fcntl, json, os, shutil, tempfile
from pathlib import Path
import cut_engine as w
import review_state as review
import host_route as routing
import producer_packet
import drive_batch
import joblog
import benchmark
import research

MODES = {"synthetic", "private-owner", "internal-proof"}
OPS = {
    "inspect-sources",
    "inspect-drive-sources",
    "stage-owner-request",
    "route",
    "prepare",
    "storyboard",
    "inspect-export",
    "select",
    "revise",
    "review",
    "deliver",
    "status",
    "history",
}


def root_ok(p):
    p = Path(p)
    w.need(
        p.is_dir()
        and not p.is_symlink()
        and p.stat().st_uid == os.getuid()
        and (p.stat().st_mode & 0o077) == 0,
        "owner-only host directory required",
    )
    return p.resolve()


def record(base, name):
    w.key(name)
    p = base / (name + ".json")
    w.need(not p.is_symlink() and p.is_file(), "trusted record unavailable")
    data = w.read(p)
    return workspace.trusted_event(data) if base.name == "trusted-events" else data


def atomic(p, data):
    fd, name = tempfile.mkstemp(dir=p.parent)
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, p)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def verify_render_receipt(private, row):
    folder = private / "renders" / w.key(row["render_id"])
    receipt = folder / "receipt.json"
    w.need(not folder.parent.is_symlink() and not folder.is_symlink()
           and receipt.is_file() and not receipt.is_symlink()
           and w.sha(receipt) == row.get("render_receipt_sha256"), "render receipt drift")
    return folder


def rough_board(private, row, catalog):
    """Show the exact selected rough cut. The host records any lock separately."""
    review.check(row, private.name, row["version"], catalog)
    w.need(row["state"] in {"awaiting_critic", "reviewed", "delivered", "needs_changes"}
           and row.get("engine") == w.engine_stamp(), "current rough cut required")
    folder = verify_render_receipt(private, row)
    w.historical_export(folder, row["render_sha256"])
    plan = record(private / "plans", row["version"])
    w.need(w.digest(plan) == row["plan_sha256"] and plan == w.read(folder / "plan.json")
           and plan.get("export_profile", "review-720") == "review-720", "rough cut changed")
    cuts = w.read(folder / "edit-list.json")["cuts"]
    sizes, frames = w.audio_lengths(cuts)
    beats = []
    sample = frame = 0
    for i, (cut, n, count) in enumerate(zip(cuts, sizes, frames, strict=True)):
        beats.append(dict(index=i, start_sample=sample, samples=n, start_frame=frame,
                          frames=count, cut=cut))
        sample += n
        frame += count
    board = dict(work_id=row["work_id"], version=row["version"], plan_sha256=row["plan_sha256"],
                 concept=w.read(folder / "selection.json")["concept"], beats=beats,
                 rough_sha256=row["render_sha256"], contact_sha256=w.sha(folder / "contact.jpg"),
                 sample_rate=48000, fps=30, publication_authorized=False)
    edl = w.read(folder/"edit-list.json")
    board.update({k:edl[k] for k in ("audio_spine","picture_track","music_bed") if k in edl})
    return dict(board, storyboard_sha256=w.digest(board)), plan


def check_finish(private, previous, catalog, plan, selection):
    board, rough = rough_board(private, previous, catalog)
    w.need(previous["state"] != "needs_changes", "resolve review with a new rough cut")
    w.need(selection.get("storyboard_sha256") == board["storyboard_sha256"],
           "exact storyboard lock required")
    def content(p):
        return {k: v for k, v in p.items() if k not in ("revision", "export_profile")}
    w.need(board["concept"] == selection["concept"]
           and w.digest(content(rough)) == w.digest(content(plan)), "rough cut changed")


def _dispatch(host, request):
    host = root_ok(workspace.bind(host))
    w.need(isinstance(request, dict) and request.get("op") in OPS, "unknown operation")
    op = request["op"]
    expected = (
        {"op"}
        if op == "status"
        else {"op", "work_id", "version"}
        | (
            set()
            if op in ("inspect-sources", "inspect-drive-sources", "route", "prepare", "storyboard", "inspect-export", "history")
            else {"event_id"}
        )
    )
    if "event_id" in expected and set(request) == expected - {"event_id"}:
        raise ValueError("provide the trusted decision event_id for " + op)
    w.need(set(request) == expected, "unexpected request fields")
    out = host / "state"
    out.mkdir(exist_ok=True, mode=0o700)
    if op == "status":
        # Count current production JOBS, never fixture/proof or every historical version.
        counts = dict.fromkeys(review.STATES, 0)
        for d in out.iterdir():
            if d.is_symlink() or not d.is_dir():
                continue
            catalog = record(host / "catalog", d.name)
            w.need(catalog["client_id"]==workspace.CLIENT, "foreign status")
            with (d / ".lock").open("a+") as lock:
                fcntl.flock(lock, fcntl.LOCK_SH)
                w.need(
                    not (d / ".review-write").exists(),
                    "incomplete private write; resume the private job before status",
                )
                v = review.active(d, catalog)
                if not v or catalog["mode"] != "private-owner":
                    continue
                state = "unresolved_current" if v == "?" else record(d, v)["state"]
                counts[state] += 1
        return {"schema": 3, "counts": counts, "publication_authorized": False}
    job = w.key(request["work_id"])
    version = w.key(request["version"])
    w.need(version != "current", "reserved version name")
    allowed = record(host / "catalog", job)
    if op == "prepare" and version in allowed.get("routing", {}) and version not in allowed["versions"]:
        raise ValueError("prepare requires a host-pinned plan and catalog.editor_runs receipt for this version")
    w.need(
        allowed["client_id"] == workspace.CLIENT
        and (
            version in allowed["versions"]
            or (
                op in {"route", "inspect-sources", "inspect-drive-sources"}
                and version in allowed.get("routing", {})
            )
        ),
        "job/version outside catalog",
    )
    mode = allowed["mode"]
    w.need(mode in MODES and (workspace.LAB or mode == "private-owner"), "invalid host mode")
    # Host-only catalog resolves paths; request has no filesystem or connector authority.
    private = root_ok(host / "jobs" / job)
    if op == "stage-owner-request":
        import trim_candidate
        w.need(not workspace.LAB and mode == "private-owner", "private owner request required")
        return trim_candidate.trim(host, dict(work_id=job, event_id=request["event_id"]),
                                   owner_version=version)
    src = private / "sources"
    if op in {"inspect-sources", "inspect-drive-sources"}:
        w.need(mode == "private-owner", "inspection is only for the private host")
        return producer_packet.build(
            host, private, job, version, allowed, require_drive=op == "inspect-drive-sources"
        )
    if op == "route":
        w.need(mode == "private-owner", "route is for private host work, not fixtures")
        packet, context = routing.route(host, job, version, allowed)
        drive_batch.read_current(host, packet, context)
        return packet
    plan = record(private / "plans", version)
    pinned = allowed["versions"][version]
    w.need(w.digest(plan) == pinned and plan["client"] == allowed["client_id"], "uncatalogued plan")
    w.need((plan.get("fixture") is True) == (mode == "synthetic"), "fixture/catalog mode drift")
    rowdir = out / job
    rowdir.mkdir(exist_ok=True, mode=0o700)
    sp = rowdir / (version + ".json")
    with (rowdir / ".lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        review.recover(rowdir, atomic)
        row = w.read(sp) if sp.exists() else None
        if row:
            w.need(
                row["plan_sha256"] == pinned
                and row.get("mode") == mode
                and row["work_id"] == job
                and row["version"] == version,
                "catalog mode or version drift",
            )
        cur = review.active(rowdir, allowed)
        if op == "history":
            w.need(row, "unknown version")
            return dict(
                work_id=job,
                version=version,
                current=cur == version,
                mode=mode,
                render_sha256=row.get("render_sha256"),
                state=row["state"],
                disposition=row.get("disposition"),
                predecessor=row.get("predecessor"),
                decisions=row.get("review_history", []),
                critic_reference=row.get("critic_reference"),
                routing=row.get("routing"),
                critic_run=row.get("critic_run"),
                publication_authorized=False,
            )
        event_id = None
        e = None
        negative = False
        if op not in ("prepare", "storyboard", "inspect-export"):
            w.need(row, "prepare job first")
            if op == "deliver":
                w.need(row["state"] not in ("rights_hold", "needs_changes"),
                       "delivery not authorized. Resolve the hold in a new reviewed revision")
                w.need(row["state"] in ("reviewed", "delivered") and row.get("critic_reference")
                       and row.get("disposition") == "pass",
                       f"delivery not authorized. Missing state/{job}/{version}.json critic_reference for an independent critic pass on this export")
            if op == "review":
                w.need(row.get("render_sha256"), "select or revise a private draft before review")
            w.need(request.get("event_id"), "provide the trusted decision event_id for " + op)
            event_id = w.key(request["event_id"])
            e = record(host / "trusted-events", event_id)
            w.need(
                e["op"] == op
                and e["work_id"] == job
                and e["version"] == version
                and e["plan_sha256"] == pinned,
                "event binding mismatch",
            )
            negative = op == "review" and (e.get("disposition")=="rights_hold" or
                         mode!="private-owner" and e.get("disposition")=="needs_changes")
            if negative:
                w.need(
                    e.get("role") == "independent-critic"
                    or (e.get("role") == "rights-owner" and e["disposition"] == "rights_hold"),
                    "invalid negative review role",
                )
        drive_receipt = None
        research_review = None

        def check_current_drive():
            if drive_receipt is None and research_review is None:
                return
            live = routing.load_record(host / "catalog", job)
            live_packet, live_docs = routing.route(host, job, version, live)
            w.need(
                live.get("mode") == mode
                and live.get("versions", {}).get(version) == pinned
                and live.get("critic_runs",{}).get(version) == allowed.get("critic_runs",{}).get(version)
                and live.get("editor_runs",{}).get(version) == allowed.get("editor_runs",{}).get(version)
                and w.digest(live_packet) == w.digest(packet),
                "Drive job route changed during operation",
            )
            routing.match_plan(plan, live_packet, live_docs)
            if research_review:
                w.need(routing.research_gate(host, live, live_packet, live_docs) == research_review,
                       "research review changed during operation")
            if drive_receipt is None:
                if not workspace.LAB:
                    producer_packet.inventory(private, live_packet, live_docs)
                return
            w.need(
                drive_batch.read_current(host, live_packet, live_docs, required=True)
                == drive_receipt,
                "Drive seal changed during operation",
            )
            producer_packet.inventory(private, live_packet, live_docs)

        if not negative:
            if mode == "internal-proof":
                w.need(op not in ("review", "deliver"), "private test only")
            if row:
                w.need(
                    row.get("engine") == w.engine_stamp(),
                    "historical engine or unpinned row. Use the original pinned verifier for history or prepare a new version",
                )
            if mode == "private-owner":
                w.need(
                    plan.get("editorial_version") == 2,
                    "private job requires v2 source-conditioned plan",
                )
                packet, context = routing.route(host, job, version, allowed)
                drive_receipt = drive_batch.read_current(host, packet, context)
                research_review = routing.research_gate(host, allowed, packet, context)
                routing.match_plan(plan, packet, context)
                if not workspace.LAB:
                    files = context["shoot"].get("files", {})
                    w.need(all(files.get(a["id"])==a["file"] for a in plan["sources"]),
                           "plan file outside shoot")
                    producer_packet.inventory(private, packet, context)
                runs = allowed.get("editor_runs")
                w.need(isinstance(runs, dict) and isinstance(runs.get(version), str) and runs[version],
                       f"missing catalog/{job}.json editor_runs[{version}]. Record the host-attested editor receipt")
                ref = w.key(runs[version])
                w.need((host/"trusted-runs"/(ref+".json")).is_file(),
                       f"editor_runs[{version}] receipt unavailable at trusted-runs/{ref}.json")
                editor = routing.runtime_receipt(host, ref, "editor", packet, pinned)
                route_ref = {"packet_sha256": w.digest(packet), "editor": editor}
                if research_review:
                    routing.distinct_reviewer(research_review, editor)
                    route_ref["research"] = research_review
                if row:
                    w.need(
                        row.get("routing") == route_ref,
                        "old or changed editor route: create a reviewed new version",
                    )
                def critic_receipt(event):
                    ref = event.get("run_ref")
                    receipt = routing.runtime_receipt(host,ref,"critic",packet,row["render_sha256"],editor)
                    assigned = allowed.get("critic_runs",{})
                    if version in assigned or "attestation_id" in routing.load_record(host/"trusted-runs",ref):
                        w.need(assigned.get(version)==ref,
                               f"catalog/{job}.json critic_runs[{version}] must match the review event")
                    return receipt

                if op == "review":
                    critic = critic_receipt(e)
                    routing.distinct_reviewer(research_review, critic)
                    if e.get("disposition") == "needs_changes":
                        trace = routing.load_record(host/"runner-traces",critic["trace_id"])
                        w.need(trace.get("revision_notes")==e.get("notes"), "critic correction mismatch")
                    if e.get("disposition") == "pass" or e.get("verdict") == "pass-private-review":
                        routing.pass_trace(host, critic, row["render_sha256"])
                if op == "deliver":
                    ref = w.key(row["critic_reference"])
                    w.need((host/"trusted-events"/(ref+".json")).is_file(),
                           f"critic_reference points to missing trusted-events/{ref}.json")
                    pre = record(host / "trusted-events", ref)
                    w.need(
                        pre.get("op") == "review"
                        and row["events"].get(row["critic_reference"]) == w.digest(pre),
                        "review event drift",
                    )
                    check = critic_receipt(pre)
                    routing.distinct_reviewer(research_review, check)
                    routing.pass_trace(host, check, row["render_sha256"])
                    w.need(row.get("critic_run") == check, "reviewer run drift")
            # Do not probe any proposed media until its host-assigned source/rights route has passed.
            w.validate(plan, src, require_editorial=mode == "private-owner")
            check_current_drive()
        if op == "inspect-export":
            import export_evidence
            w.need(row and cur == version and row["state"] in
                   {"awaiting_critic","reviewed","needs_changes","delivered"}, "current export required")
            folder = verify_render_receipt(private,row)

            def recheck():
                w.need(record(host/"catalog",job)==allowed, "catalog changed during inspection")
                check_current_drive()
                for item in plan["sources"]:
                    w.need(w.sha(w.bounded(src,item["file"]))==item["sha256"],"source changed")

            return export_evidence.build(private,folder,row,plan,recheck)
        if op == "storyboard":
            w.need(row and cur == version, "current rough cut required")
            return rough_board(private, row, allowed)[0]
        if op == "prepare":
            if not row:
                row = {
                    "state": "awaiting_selection",
                    "mode": mode,
                    "work_id": job,
                    "version": version,
                    "plan_sha256": pinned,
                    "engine": w.engine_stamp(),
                    "events": {},
                }
                if mode == "private-owner":
                    row["routing"] = route_ref
                    if research_review:
                        row["creative_retries"] = 0
                w.need(
                    cur != "?",
                    "legacy current ambiguous: configure verified catalog current_version",
                )
                ptr = review.row_ref(record(rowdir, cur)) if cur else review.row_ref(row)
                review.commit(rowdir, row, ptr, atomic)
            return {
                "state": row["state"],
                "mode": mode,
                "publication_authorized": False,
                "plan_sha256": pinned,
                "choices": w.choices(plan),
            }
        replay = event_id in row["events"]
        if replay:
            w.need(row["events"][event_id] == w.digest(e), "changed trusted event")
        ptr = None
        if not replay:
            if op == "revise":
                w.need(cur == e.get("prior_version"), "prior revision is not current")
            else:
                w.need(cur == version, "not the current version")
        if op in ("select", "revise"):
            w.need(
                replay or row["state"] == "awaiting_selection",
                "different selection needs new version",
            )
            if op == "revise":
                prev = record(rowdir, w.key(e["prior_version"]))
                w.need(
                    prev["state"]
                    in ("awaiting_critic", "needs_changes", "rights_hold", "reviewed", "delivered")
                    and prev["render_sha256"] == e["prior_render_sha256"]
                    and e["prior_version"] != version,
                    "prior revision mismatch",
                )
                if not replay:
                    review.resolution(e, prev)
                    if "creative_retries" in prev:
                        w.need(research_review, "cannot remove research on revision")
                        row["creative_retries"] = prev["creative_retries"] + int(prev["state"] == "needs_changes")
            if replay and row["state"] not in ("rights_hold", "needs_changes"):
                verify_render_receipt(private, row)
            selection = e["selection"]
            finish = plan.get("export_profile") == "finish-1080"
            if finish:
                w.need(op == "revise", "finish requires a prior rough cut and storyboard lock")
                if not replay or row["state"] not in ("rights_hold", "needs_changes"):
                    check_finish(private, prev, allowed, plan, selection)
            if replay and row["state"] in ("rights_hold", "needs_changes"):
                # A repeated old approval may verify its artifact, but must never remake a held cut.
                target = private / "renders" / w.key(row["render_id"])
                w.need(
                    target.is_dir(), "held render unavailable: do not recreate; use review history"
                )
                archive = w.historical_export(target, row["render_sha256"])
                w.need(
                    archive["engine"] == row.get("engine")
                    and w.read(target / "selection.json") == selection
                    and w.digest(w.read(target / "plan.json")) == pinned,
                    "held replay archive mismatch",
                )
            else:
                # Job-local cache. Bind the current grant and inputs, never a
                # version or run ID that would defeat reuse on an authorized edit.
                scope = dict(job=job, mode=mode, client=allowed["client_id"], profile=w.digest(workspace.CONFIG))
                if mode == "private-owner":
                    scope.update(owner=packet["owner_project"], inputs=packet["inputs"],
                                 skills=packet["role_packets"])

                def recheck_render():
                    live = record(host / "catalog", job)
                    w.need(live == allowed, "catalog changed during render")
                    if mode == "private-owner":
                        current, docs = routing.route(host, job, version, live)
                        w.need(current == packet, "route changed during render")
                        routing.match_plan(plan, current, docs)
                    check_current_drive()
                    for asset in plan["sources"]:
                        w.need(w.sha(w.bounded(src, asset["file"])) == asset["sha256"],
                               "source changed during render")

                # Read hashes from committed job state independently of the cache.
                pins = {}
                for path in review.paths(rowdir).values():
                    saved = w.read(path)
                    if saved.get("mode") == mode and saved.get("work_id") == job:
                        pins.update(saved.get("scene_pins", {}))
                target = w.render(
                    plan,
                    selection,
                    src,
                    private / "renders",
                    proof=mode == "internal-proof",
                    fixture_mode=mode == "synthetic",
                    cache_scope=scope,
                    scene_pins=pins,
                    committed_receipt=row.get("render_receipt_sha256") if replay else None,
                    finish_locked=finish,
                    check_live=recheck_render,
                )
            if replay:
                w.need(row["render_id"] == target.name, "render id drift")
            else:
                row.update(
                    state="awaiting_critic",
                    disposition="pending",
                    render_id=target.name,
                    render_receipt_sha256=w.sha(target / "receipt.json"),
                    scene_pins={
                        item["key"]: w.digest({k: v for k, v in item.items() if k != "reused"})
                        for item in w.read(target / "receipt.json")["scenes"]
                    },
                    render_sha256=w.sha(target / "draft.mp4"),
                )
                if op == "revise":
                    row["predecessor"] = {
                        "version": e["prior_version"],
                        "render_sha256": e["prior_render_sha256"],
                        "resolution": e.get("resolution"),
                    }
                ptr = review.row_ref(row)
        else:
            w.need(
                "render_id" in row and e["render_sha256"] == row["render_sha256"],
                "review/delivery not bound to this exact render",
            )
            mp4 = private / "renders" / row["render_id"] / "draft.mp4"
            w.need(w.sha(mp4) == row["render_sha256"], "private export drift")
            if mode=="private-owner" and not negative and (op=="deliver" or
                    e.get("disposition")=="pass" or e.get("verdict")=="pass-private-review"):
                observed = check if op=="deliver" else critic
                trace = routing.load_record(host/"runner-traces", observed["trace_id"])
                benchmark.creative(trace["export_checks"].get("creative"), round(w.inspect(mp4)["duration"]*1000))
            if negative:
                # A withdrawn original must not prevent a trusted HOLD of the exact existing export.
                # Verify all archived artifacts, original lane, engine and recipe, without rematerializing media.
                archive = w.historical_export(mp4.parent, row["render_sha256"])
                lanes = {
                    "private-owner": "private_draft_needs_critic",
                    "synthetic": "synthetic_fixture_not_selected_by_owner",
                    "internal-proof": "internal_technical_proof_not_selected_by_owner",
                }
                w.need(
                    archive["engine"] == row.get("engine")
                    and archive["original_lane"] == lanes[mode]
                    and w.digest(w.read(mp4.parent / "plan.json")) == pinned,
                    "negative review archive mismatch",
                )
            if not negative:
                verify_render_receipt(private, row)
            if op == "review":
                verdict = review.decision(
                    e, row, event_id, round(w.inspect(mp4)["duration"] * 1000)
                )
                if not replay:
                    hold = verdict["disposition"] == "rights_hold" and row["state"] in (
                        "reviewed",
                        "delivered",
                        "needs_changes",
                    )
                    w.need(
                        row["state"] == "awaiting_critic" or hold,
                        "terminal review requires a new version",
                    )
                    if mode == "private-owner" and not negative:
                        row["critic_run"] = critic
                    row.setdefault("review_history", []).append(verdict)
                    row.update(
                        state=review.DISP[verdict["disposition"]],
                        disposition=verdict["disposition"],
                        critic_reference=event_id,
                    )
            else:
                w.need(
                    e["role"] == "private-owner"
                    and e["destination"] == "owner-private-review"
                    and row["state"] in ("reviewed", "delivered"),
                    "private review delivery not authorized",
                )
                if mode == "private-owner":
                    w.historical_export(mp4.parent, row["render_sha256"])
                folder = private / "delivery"
                folder.mkdir(mode=0o700, exist_ok=True)
                target = folder / (row["render_sha256"] + ".mp4")
                if not target.exists():
                    w.need(not replay, "missing private delivery")
                    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as tmp:
                        with mp4.open("rb") as source:
                            shutil.copyfileobj(source, tmp)
                    try:
                        w.need(
                            w.sha(tmp.name) == row["render_sha256"], "incomplete private delivery"
                        )
                        check_current_drive()
                        os.replace(tmp.name, target)
                    finally:
                        if os.path.exists(tmp.name):
                            os.unlink(tmp.name)
                w.need(w.sha(target) == row["render_sha256"], "delivery readback mismatch")
                if mode == "private-owner":
                    research.record_delivery(row, plan, mp4.parent)
                row["state"] = "delivered"
        if not negative:
            check_current_drive()
        if not replay:
            row["events"][event_id] = w.digest(e)
            review.commit(rowdir, row, ptr, atomic)
        return {
            "state": row["state"],
            "mode": mode,
            "work_id": job,
            "version": version,
            "render_sha256": row.get("render_sha256"),
            **({"deliverable_ref": research.delivery_ref(row["deliverable"])}
               if op == "deliver" and "deliverable" in row else {}),
            "publication_authorized": False,
        }


def _log_identifiers(request):
    """Derive the wrapper's log identifiers from a request, safely.

    The job id comes from work_id when it is a plain token; the status op
    has no work_id, so it logs as "status", and anything else unusable logs
    as "invalid". The decision is the op name, or "unknown-op" when the op
    itself is not a plain token. Nothing path-like ever reaches a log line.
    """
    op = request.get("op") if isinstance(request, dict) else None
    work_id = request.get("work_id") if isinstance(request, dict) else None
    fallback = "status" if op == "status" else "invalid"
    return joblog.safe_job_id(work_id, fallback), joblog.safe_token(op, "unknown-op")


def dispatch(host, request):
    """Logging wrapper: one structured line per op, job id only, never a path.

    The inner _dispatch emits no log lines; this wrapper is the only logger,
    so one op is exactly one line: an ERROR line when the op raises, an INFO
    line with the resulting state otherwise.
    """
    log = joblog.get_logger("desk.dispatch")
    job_id, decision = _log_identifiers(request)
    try:
        result = _dispatch(host, request)
    except Exception:
        joblog.log_event(log, job_id=job_id, decision=decision, outcome="error", level="error")
        raise
    state = result.get("state") if isinstance(result, dict) else None
    joblog.log_event(log, job_id=job_id, decision=decision, outcome=joblog.safe_token(state, "ok"))
    return result


if __name__ == "__main__":
    os.umask(0o077)
    try:
        w.need(len(sys.argv) == 2, "provide the trusted host directory; request JSON goes on stdin")
        raw = sys.stdin.read(4097)
        w.need(len(raw) <= 4096, "oversized request")
        print(json.dumps(dispatch(sys.argv[1], json.loads(raw))))
    except (ValueError, KeyError, OSError, StopIteration, TypeError, AttributeError) as e:
        reason = str(e) if isinstance(e, ValueError) else "check the assigned host records and files"
        print(json.dumps(dict(state="held", reason=reason, publication_authorized=False)))
        sys.exit(f"HELD: {reason}")
