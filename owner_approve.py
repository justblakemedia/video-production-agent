"""Record an explicit human decision for one private Solo Operator artifact."""
import argparse
from datetime import datetime, timezone
import json
import os
import re
import sys
import tempfile

import workspace
import cut_engine as w
from host_route import load_record


def digest_arg(value):
    if not re.fullmatch("[0-9a-f]{64}", value):
        raise argparse.ArgumentTypeError("expected a lowercase SHA-256")
    return value


def decision(home, args):
    scope = dict(operator=workspace.OPERATOR)
    if args.action == "approve-brand-kit":
        return dict(scope, op=args.action, tenant=workspace.CLIENT, project=workspace.PROJECT,
                    brand_kit_sha256=args.digest, decision="approve-private-review")
    if args.action == "approve-intake":
        return dict(scope, op=args.action, tenant=workspace.CLIENT, project=workspace.PROJECT,
                    work_id="desk-"+args.digest[:28], manifest_digest=args.digest,
                    assignment_id=args.assignment, actor=args.actor, shoot_completed=True,
                    at=datetime.now(timezone.utc).isoformat())

    job, version = w.key(args.job), w.key(args.version)
    row = load_record(home/"state"/job, version)
    catalog = load_record(home/"catalog", job)
    import review_state
    w.need(catalog["client_id"] == workspace.CLIENT and catalog["mode"] == "private-owner",
           "private job required")
    review_state.check(row, job, version, catalog)
    pin = row["plan_sha256"]
    base = dict(scope, work_id=job, version=version, plan_sha256=pin)
    if args.action == "select-concept":
        plan = load_record(home/"jobs"/job/"plans", version)
        w.need(pin == args.digest == w.digest(plan), "reviewed plan digest changed")
        selection = dict(actor=workspace.OPERATOR, concept=w.key(args.concept), plan_sha256=pin,
                         decision="select-for-private-draft", source_reference=workspace.SOLO_ORIGIN)
        w.accept(plan, selection)
        if args.prior_version is None:
            w.need(args.prior_render_sha256 is None, "provide --prior-version with its export digest")
            return dict(base, op="select", selection=selection)
        prior_version = w.key(args.prior_version)
        prior = load_record(home/"state"/job, prior_version)
        review_state.check(prior, job, prior_version, catalog)
        w.need(prior_version != version and args.prior_render_sha256
               and prior.get("render_sha256") == args.prior_render_sha256,
               "distinct predecessor and exact export digest required")
        w.need(prior["state"] not in ("needs_changes", "rights_hold"),
               "prior correction or rights hold requires the existing trusted resolution workflow")
        return dict(base, op="revise", selection=selection, prior_version=prior_version,
                    prior_render_sha256=args.prior_render_sha256)
    w.need(row.get("render_sha256") == args.digest, "reviewed export digest changed")
    if args.action == "approve-deliver":
        return dict(base, op="deliver", render_sha256=args.digest, role="private-owner",
                    destination="owner-private-review")

    request = load_record(home/"jobs"/job/"owner-requests", version)
    w.need(w.digest(request) == args.request_digest and request.get("render_sha256") == args.digest,
           "owner request or export changed")
    action = request["action"]
    ops = {"restore": "stage-restore-trim",
           "revise": "stage-revision-proposal"}
    # Trim actions encode the cut index in the request action.
    w.need(action in ops or re.fullmatch(r"trim:[0-9]+:[0-9]+", action), "reviewable edit request required")
    op = ops.get(action, "stage-tail-trim")
    event = dict(scope, op=op, work_id=job, prior_version=version,
                 target_version=w.key(args.target_version), prior_plan_sha256=pin,
                 prior_render_sha256=args.digest, concept=request["concept"],
                 role="private-editor", source_reference=workspace.SOLO_ORIGIN,
                 owner_request_sha256=args.request_digest)
    fields = request["fields"]
    if op == "stage-tail-trim":
        w.need(set(fields) == {"cut_index", "asset", "source_in_ms", "source_out_ms", "trim_tail_ms",
                               "retained_observation"},
               "reviewable trim request required")
        event.update(fields)
    elif op == "stage-restore-trim":
        w.need(set(fields) == {"trim_event_id"}, "reviewable restore request required")
        event.update(fields)
    else:
        w.need(fields == {} and review_state.text(args.revision_brief, 480),
               "operator revision brief required")
        event["revision_brief"] = args.revision_brief
    w.need(event["target_version"] not in (version, "current"), "new distinct version required")
    return event


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--confirm-owner-decision", action="store_true",
                        help="attest that the human owner explicitly approved these exact inputs")
    actions = parser.add_subparsers(dest="action", required=True)
    for action in ("approve-brand-kit", "approve-intake", "select-concept",
                   "approve-owner-request", "approve-deliver"):
        command = actions.add_parser(action)
        command.add_argument("event_id")
        command.add_argument("digest", type=digest_arg, help="exact kit, manifest, plan or export SHA-256")
        if action == "approve-intake":
            command.add_argument("assignment")
            command.add_argument("actor")
        if action in ("select-concept", "approve-owner-request", "approve-deliver"):
            command.add_argument("job")
            command.add_argument("version")
        if action == "select-concept":
            command.add_argument("concept")
            command.add_argument("--prior-version")
            command.add_argument("--prior-render-sha256", type=digest_arg)
        if action == "approve-owner-request":
            command.add_argument("request_digest", type=digest_arg)
            command.add_argument("target_version")
            command.add_argument("--revision-brief")
    args = parser.parse_args()
    home = workspace.bind(workspace.HOME)
    w.need(workspace.CONFIG["mode"] == "solo-operator", "solo-operator workspace required")
    w.need(args.confirm_owner_decision, "explicit human owner decision required")
    folder = home/"trusted-events"
    target = folder/(w.key(args.event_id)+".json")
    event = dict(decision(home, args), origin=workspace.SOLO_ORIGIN)
    # Publish a complete event once. A competing writer cannot replace it.
    with tempfile.NamedTemporaryFile(mode="w", dir=folder) as f:
        json.dump(event, f)
        f.flush()
        os.fsync(f.fileno())
        os.link(f.name, target)
    return dict(event_id=args.event_id, event_sha256=w.digest(event), origin=workspace.SOLO_ORIGIN,
                publication_authorized=False)


if __name__ == "__main__":
    try:
        print(json.dumps(main()))
    except (ValueError, OSError, KeyError, TypeError, StopIteration) as exc:
        sys.exit(f"HELD: {exc}")
