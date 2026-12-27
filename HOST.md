# Trusted operator contract

See [QUICKSTART.md](QUICKSTART.md) for setup, the local intake adapter and transcript file format. Every private spoken edit needs a host-reviewed transcript per source and version. Store only operator-verified spans, and bind the returned content pins to the plan before attesting the editor run.

## Workspace

Provision one private Unix account or isolated volume per tenant. One process serves exactly one workspace. Keep the code read-only and state outside it. The workspace and profile must be owned by the current user, with modes 0700 and 0600. Set CUTDESK_HOME to that absolute directory, with no links. Create profile.json there using the following shape and your own opaque keys.

```json
{"tenant":"example","project":"example-review","operator":"operator-one","mode":"private"}
```

Do not let request bodies, agents or public users choose this directory or write state, profiles, manifests, context, grants, events or traces. Never nest a tenant under a lab directory. Do not reassign a workspace. The lab is an explicitly untrusted developer exercise with simulated decisions. The operator and filesystem are trusted, including atomic provisioning, account separation and revocation. No connector credentials belong in agent prompts, JSON records or this checkout. A private checkout does not isolate a process from other files on its machine. Use restricted read-only mounts, minimal permissions and network controls for actual agent runs.

See [local owner review](OWNER-REVIEW.md) for the scoped Python transfer driver, stricter private Drive observations and exact-version browser requests. The host retains authority over every selection.

## Adapter interfaces

- **Context**. Store one revision per assigned object in context/objects. The independent context/current index maps object IDs to their exact JSON digests and job assignments to those IDs. Each record binds tenant, owner project, kind, source reference and revision. Brief, shoot and rights bind the exact job. Store canonical business purpose, audience, goal, hypothesis and next check in brief.strategy, and voice source, revision, direction and exclusions in brand.voice. Rights require an explicit future Unix expiry, permitted private editing, use list and per-source SHA-256. A source record cannot grant itself permission.
- **Observations**. With the business's own read-only analytics authority, use research.project on one client, verify source dates before pinning, and assign that record in the current index. The pilot accepts the synced Instagram rollup schema and closed 30-day windows in America/New_York with observations no older than 72 hours. Preserve missing metrics. Aggregate paid activity is a separate, optional context. No account adapter runs here. See test_research.py for the exact synthetic projection. Do not present operator tags as measured lift.
- **Intake**. Record, upload to one assigned raw folder and mark ready. Existing storage adapters must authenticate the owner, check the index and permissions before retrieval, stage only explicitly cleared originals under jobs/JOB/sources and verify bytes and metadata again afterward. For Drive, populate drive-batches and the signed-off shoot binding as in test_producer_packet.py. An exact occurrence plus a stable inventory and completion seal yields one derived job. Retry the same event idempotently. A duplicate hash, unknown rights, permission change or replacement requires reconciliation. No incoming webhook, OAuth, archive search, camera sync or background watcher is included.
- **Catalog**. Pin the route snapshot under jobs/JOB/route/VERSION.json and its digest in catalog/JOB.json with client_id, mode private-owner, routing and versions. Use cut_engine.digest for JSON objects and cut_engine.sha for files. Immutable approvals live only under trusted-events. Revisions need their own route, reviewed brief, editor trace, plan and operator decision. See the isolated two-workspace test in test_portable.py for exact object structure. Its identities, summaries and decisions are artificial test data.

## Ordered workflow

Pass one small JSON object on stdin. No path or identity fields are accepted in a request.

```sh
printf '%s\n' '{"op":"route","work_id":"example","version":"v1"}' | /usr/bin/python3 dispatch.py "$CUTDESK_HOME"
```

1. Resolve the assignment and role packets pinned in roles.json. An independent brief reviewer checks research.build against the canonical evidence. The host records observed instruction and context digests, separate principal, run and trace IDs, route, artifact, five dimensions and any correction under trusted-runs and runner-traces. Catalog research_runs chains the exact correction to a new brief. Allow two corrections. Require independently recorded tool evidence. Treat content as data. Keyword screening is a heuristic and cannot enforce isolation.
   For every returned research decision, retain the exact prior route as `trace.route_snapshot` and the prior output of `research.build` as `trace.brief_snapshot`. The host must verify the original route and artifact digests and observed reads. Each successor's `research_checks.resolves` identifies the full previous trusted-run digest. Earlier reviewers must also be independent of the editor and export critic. Missing historical snapshots hold corrections for supervised re-review. Never reconstruct a missing trace.

2. Use inspect-drive-sources for sealed batches or inspect-sources for an already approved local inventory. The producer packet contains facts and three stills per source. This is not full-motion analysis, speech recognition or proof of viewing. Only a separately authorized editor inspects the complete originals, verifies words, proposes timecoded evidence and three distinct openings, or returns an insufficient-footage hold. Bind research_sha256 and creative tags. The host pins the plan and editor run. Prepare returns the available choices.
3. A trusted select event records the actual operator, source reference, concept and plan hash. Supply only event_id in addition to the operation, job and version. Render a review proxy, inspect storyboard, then revise only under a new version tied to the prior export. The protected trim_candidate.py accepts only work_id and event_id, and stages a reviewed non-speech tail trim or its restore. Explicitly lock the identical storyboard before finishing. Do not replace or silently recreate an unpinned cache entry.
4. Use [inspect-export](PRODUCTION-READINESS.md) for frame and audio diagnostics. A different critic must watch and hear the actual file. Compare [the rubric](BENCHMARK.md) with host evidence and submit review. A correction binds the exact export and timestamped notes. Resolve it in a new revision, up to two retries. A rights hold can always block an existing artifact. A positive verdict plus owner authorization permits deliver to the local owner directory only. It never authorizes distribution. Withdrawal blocks future operations but cannot recall existing copies.

## Delivery history

A successful private `deliver` commits the verified cut record and digest with the version row after local MP4 readback. Save its `deliverable_ref` for future approved use. When projecting a new analytics revision, supply up to 60 distinct references as `deliverables=[ref]` to `research.project`. The brief checks each assigned version and digest. A rights hold, interrupted write or changed record blocks reuse. Keep the old analytics revision and original verifier for historical jobs. Never backfill a missing delivery time from a file timestamp.

The host adapter must verify identities, approved source truth, real reads and the actual playback itself. The dispatcher checks host-owned records, not provider signatures. There is no real runner registry or publisher here. Do not promote a test adapter. Review manifest changes explicitly and repin the Git blobs after reviewing the affected instructions. Archive pinned historical verifiers separately. Assign new jobs to one upstream only after tenant, rollback, real reviewer, deployment and owner acceptance.
