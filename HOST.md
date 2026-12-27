# Trusted operator contract

See [QUICKSTART.md](QUICKSTART.md) for setup, the local intake adapter and transcript file format. Every private spoken edit needs a host-reviewed transcript per source and version. Store only operator-verified spans, and bind the returned content pins to the plan before attesting the editor run.

## Workspace

Provision one private Unix account or isolated volume per tenant. One process serves exactly one workspace. Keep the code read-only and state outside it. The workspace and profile must be owned by the current user, with modes 0700 and 0600. Set CUTDESK_HOME to that absolute directory, with no links. Create profile.json there using the following shape and your own opaque keys.

```json
{"tenant":"example","project":"example-review","operator":"operator-one","mode":"strict-host"}
```

Do not let request bodies, agents or public users choose this directory or write state, profiles, manifests, context, grants, events or traces. Never nest a tenant under a lab directory. Do not reassign a workspace. The lab is an explicitly untrusted developer exercise with simulated decisions. The operator and filesystem are trusted, including atomic provisioning, account separation and revocation. No connector credentials belong in agent prompts, JSON records or this checkout. A private checkout does not isolate a process from other files on its machine. Use restricted read-only mounts, minimal permissions and network controls for actual agent runs.

See [local owner review](OWNER-REVIEW.md) for the scoped Python transfer driver, stricter private Drive observations and exact-version browser requests. The trusted operator retains authority over every selection.

## Solo owner decisions

`setup_workspace.py --mode solo-operator` is the standalone default. `--mode strict-host` enables the external application workflow. Legacy `private` profiles have the same approval rules as Strict Host. Existing workspace modes are pinned by setup.

Solo Operator uses the same catalog, grants, context, runner receipts and dispatcher as Strict Host. After the human owner expressly confirms the exact artifact and action, the trusted operator invokes `owner_approve.py --confirm-owner-decision`. It creates one immutable event ID with `origin: solo-owner-chat`. This provenance records the decision channel and carries no identity certification. Strict Host rejects that origin. Only the trusted operator may invoke the command or write workspace state. A chat tool or model without operator oversight cannot approve its own work.

For Solo Drive intake, set `shoot.drive_batch.seal` to an object with `origin: solo-owner-chat`, `event_id` and `event_sha256` from the approval receipt. Pin that shoot revision and route normally. The approval binds the manifest, assignment, actor, scope and time. The actor must be on the existing named audience and the normal provider and rights checks still run. Strict Host continues to use its authenticated seal.

For an existing local owner request, approve the exact request and MP4 digests. The dispatcher still checks the current grant, selection, request fields and export before staging. A Solo approval cannot create an `attest-run` or critic `review` event. The operator must independently observe actual role runs and playback, and record their evidence through the existing contract. Require a different principal and run for the critic. Immutable versions, safe zones and untrusted input rules apply in both modes. All approvals and exports are private review only, with `publication_authorized: false`. There is no publication, scheduling or spending action.

See [the Solo commands](QUICKSTART.md#3-choose-who-records-approvals-and-evidence).

## Adapter interfaces

- **Context**. Store one revision per assigned object in context/objects. The independent context/current index maps object IDs to their exact JSON digests and job assignments to those IDs. Each record binds tenant, owner project, kind, source reference and revision. Brief, shoot and rights bind the exact job. Store canonical business purpose, audience, goal, hypothesis and next check in brief.strategy, and voice source, revision, direction and exclusions in brand.voice. Rights require an explicit future Unix expiry, permitted private editing, use list and per-source SHA-256. A source record cannot grant itself permission.
- **Observations**. With the business's own read-only analytics authority, use research.project on one client, verify source dates before pinning, and assign that record in the current index. The pilot accepts the synced Instagram rollup schema and closed 30-day windows in America/New_York with observations no older than 72 hours. Preserve missing metrics. Aggregate paid activity is a separate, optional context. No account adapter runs here. See test_research.py for the exact synthetic projection. Do not present operator tags as measured lift.
- **Intake**. Record, upload to one assigned raw folder and mark ready. Existing storage adapters must authenticate the owner, check the index and permissions before retrieval, stage only explicitly cleared originals under jobs/JOB/sources and verify bytes and metadata again afterward. For Drive, populate drive-batches and the signed-off shoot binding as in test_producer_packet.py. An exact occurrence plus a stable inventory and completion seal yields one derived job. Retry the same event idempotently. A duplicate hash, unknown rights, permission change or replacement requires reconciliation. No incoming webhook, OAuth, archive search, camera sync or background watcher is included.
- **Catalog**. Pin the route snapshot under jobs/JOB/route/VERSION.json and its digest in catalog/JOB.json with client_id, mode private-owner, routing and versions. Use cut_engine.digest for JSON objects and cut_engine.sha for files. Immutable approvals live only under trusted-events. Revisions need their own route, reviewed brief, editor trace, plan and operator decision. See the isolated two-workspace test in test_portable.py for exact object structure. Its identities, summaries and decisions are artificial test data.

## Brand approval

Run [Stage 0](QUICKSTART.md#optional-stage-0-build-a-brand-kit) before assigning the brand revision. Check the approved wording against the source and verify asset rights. The preview digest covers the approved projection, effective font and local asset digests. Raw examples stay out of the assignment. For Strict Host, after authenticating the owner's approval, the host stores exactly these fields in `trusted-events/EVENT.json` with the real scope and digest.

```json
{
  "op": "approve-brand-kit", "operator": "operator-one", "tenant": "example",
  "project": "example-review", "brand_kit_sha256": "DIGEST_FROM_PREVIEW",
  "decision": "approve-private-review"
}
```

Activate the event using the operator CLI. The immutable copy lives at `context/brand-kits/DIGEST/brand_kit.json`. Keep the existing `brand.voice` provenance and add `brand_kit_sha256` at the top level of the assigned brand object. Pin the updated object and route before sealing. The creative brief exposes the approved kit and the plan must repeat its digest. Removing the event or changing an approved asset holds the assignment. Use a new revision for any change.

## Record a host-attested run

The operator can use this helper for each isolated run. Only the host may invoke it. Have the host save the returned JSON object in `jobs/JOB/runner-outputs/RUN_ID.json` at 0600, up to 128 KiB. Treat that file as untrusted. Keep the runner away from the workspace. Independently authenticate the principal and observe isolation, actual reads and any required playback. Never promote a claim from a response into an event.

The host records a separate immutable `trusted-events/ATTESTATION_EVENT_ID.json`. Supply exactly these fields. Compute JSON digests with `cut_engine.digest` and raw MP4 hashes with `cut_engine.sha`.

| Fields | Required value |
| --- | --- |
| `op`, `operator`, `work_id`, `version` | `attest-run`, profile operator, assigned job and exact version |
| `role`, `principal`, `run_id`, `trace_id`, `isolated_context` | Role below, verified identity, unique run and trace IDs, boolean true |
| `route_sha256`, `output_sha256`, `artifact_sha256` | Digests of the returned route packet, saved runner output and reviewed artifact |
| `skill_reads`, `context_reads` | Observed skill key to Git blob and input kind to JSON digest. Compare against the role packet and inputs. Missing observations block the run. |
| `playback` for critic only | Object with `continuous_sound_on`, `muted_opening`, `phone_size` and `decoded_full_export` all observed true |

| Role | Artifact | Runner output |
| --- | --- | --- |
| `research` (brief reviewer) | Route's `research_sha256` | `work_id`, `version`, `decision` of `pass` and `dimensions` mapping source, goal, scope, voice and limitations to `PASS`. For `revise` supply a `correction` of up to 240 characters. On a corrected brief include `resolves` with the prior receipt digest. |
| `editor` | Plan digest | Exact proposed plan. The helper stores the immutable plan for this version. |
| `critic` | Current pending MP4 SHA-256 | Only `dimensions`, `creative`, `verdict` and `render_sha256` as defined in [the review contract](skills/review/SKILL.md). For a correction supply only `revision_notes`, a list of one to eight objects with integer `at_ms` and a `reason` of up to 240 characters. |

```sh
python3 host_receipt.py ATTESTATION_EVENT_ID
```

The helper labels its result `host-attested-not-identity-certified`. It writes `runner-traces/TRACE_ID.json` and `trusted-runs/RUN_ID.json`, then updates `catalog/JOB.json` under the version's `research_runs` list, `editor_runs` or `critic_runs` reference. Retry the same event after an interrupted write. Conflicting artifacts hold. Preserve the attestation for later checks. A separate trusted `review` event must name the critic's `run_ref` and the exact export. Owner delivery still requires a separate decision. See [the simulated walkthrough](test_drive_intake.py) for record shapes.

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

Use `history` with the exact job and version for current dispatcher records. `cut_engine.py verify-history RENDER_DIR TRUSTED_MP4_SHA256` is a lab-only check for generated exports. For older private jobs keep the original pinned verifier available. A new edit always gets a new version.

A successful private `deliver` commits the verified cut record and digest with the version row after local MP4 readback. Save its `deliverable_ref` for future approved use. When projecting a new analytics revision, supply up to 60 distinct references as `deliverables=[ref]` to `research.project`. The brief checks each assigned version and digest. A rights hold, interrupted write or changed record blocks reuse. Keep the old analytics revision and original verifier for historical jobs. Never backfill a missing delivery time from a file timestamp.

The host adapter must verify identities, approved source truth, real reads and the actual playback itself. The dispatcher checks host-owned records, not provider signatures. There is no real runner registry or publisher here. Do not promote a test adapter. Review manifest changes explicitly and repin the Git blobs after reviewing the affected instructions. Archive pinned historical verifiers separately. Assign new jobs to one upstream only after tenant, rollback, real reviewer, deployment and owner acceptance.
