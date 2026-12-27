# Local owner review

An operator can open verified revisions of **one private job on the same computer**. The web page cannot look up a shoot, authorize access, select an opening for production, run an editor, approve an export or publish. It submits a local request for the operator. Use a fresh browser profile on an isolated, trusted workstation without other untrusted loopback services. Cookies on a host are shared across ports. Never forward the port, reverse proxy it or transmit an unlock code.

## Check the installation

Install the Linux packages in [README](README.md). Run these commands from the checkout. The first test needs no accounts, browser or connector. The browser checks require a local Chromium with H.264 and a Python environment with `requirements-browser.txt` installed.

```sh
/usr/bin/python3 verify.py test_owner -v
python owner_browser.py
python owner_browser.py --long
```

The browser checks create new disposable profiles with generated shapes and tones. They verify mobile and desktop playback, seek, hashes, idempotent requests, a protected trim and restore, version selection and revocation. The test driver and role traces are simulations. Do not run the test helpers on business state.

## Give the worker a single authorized shoot

Use the existing [operator contract](HOST.md) with an absolute `CUTDESK_HOME`, one private Unix account or equivalent isolation per tenant, a 0700 workspace, 0600 files and mode `private`. A real host must authenticate the operator, confirm the actual audience and private use rights, and retain the evidence outside the checkout. Never accept a profile, driver, event, receipt, grant or source path from an agent or web request.

A job already staged under the local-only contract can use its existing assigned inventory. For a Drive shoot, use the original sealed batch and its derived job ID throughout. Never relabel a Drive job as local to skip the checks.

1. The host verifies the named calendar occurrence and the explicitly assigned raw folder. Require a complete, direct ready drop of 1–12 authorized clips with unique digests, the exact named audience and provider SHA-256, size, modified time and download permission. Reject unrelated or duplicate clips. No archive traversal, shared drives or public links. Check the clock and permissions on each observation.
2. Before deriving the seal, include `shoot.drive_ids` mapping each `drive_batch.asset_id(file_id)` to that exact file ID. Use the same asset keys for `shoot.assets` (SHA-256), `shoot.files` (unique local basenames) and review-only rights. Use short ASCII basenames with letters, digits, dash or underscore plus .mp4, .m4v or .mov. Require an independent owner-ready event with the canonical manifest digest from `drive_batch.snapshot`. Preserve all original identity, revision and expiry checks. Legacy private Drive batches missing these observations require a new authenticated handoff.
3. In the isolated Python host process call the interface below. The trusted host supplies the driver already bound to the authenticated connection. The code never loads a plugin from caller text. No provider login or network driver ships here.

```python
import drive_batch, workspace
receipt = drive_batch.stage(workspace.HOME, assigned_job, assigned_version, driver)
```

- `driver.observe(binding, ids)` returns the event, folder and complete listing as three dictionaries in the existing snapshot format. Use fresh observations before and after transfer. Include explicit `trashed=False` on folder and files and `sha256_checksum` on every file. Only query the assigned folder, occurrence and IDs. See the generated contract in `test_owner.Driver`.
- `driver.chunks(file_id)` yields bytes for that exact authorized file, at most 4 MiB per chunk. The worker checks the seal before transfer, rechecks authority while streaming, measures all bytes, rechecks metadata and atomically places the verified directory under the job. Repeating a successful stage rechecks the files without downloading again. The returned receipt identifies the job, manifest digest and number of verified sources. Private observations and measured digests remain under `drive-batches`. The receipt alone grants no access.
- An attempted refresh removes the old observation first. A failure holds the job until a fresh successful check. Observations are valid for at most 30 minutes. There is no automatic refresh or provider revocation feed. On any known withdrawal, immediately revoke the access file and remove the relevant observation or rights assignment. A change at the provider alone cannot reach an offline process until reported or checked.

Run `inspect-drive-sources`, the independent research and editor checks, operator selection and rendering using [HOST.md](HOST.md). Keep the authenticated identities and separately observed traces. A private draft can be viewed while awaiting critique. Viewing or retaining it does not satisfy creative review.

## Open a review

After authenticating the operator, the host atomically writes `owner-access.json` under the workspace with mode 0600. Use precisely these fields. All strings below are placeholders. Replace the zero with an absolute Unix expiry no more than one hour in the future.

```json
{
  "tenant": "example",
  "project": "example-review",
  "operator": "operator-one",
  "work_id": "assigned-job",
  "decision": "local-review-only",
  "expires": 0,
  "exports": [{
    "version": "v1",
    "selection_event": "trusted-selection-event",
    "render_sha256": "exact-render-sha256-from-state",
    "receipt_sha256": "exact-render-receipt-sha256-from-state"
  }]
}
```

Use one to six consecutive revisions ending at the current version. Each entry requires the original select or revise event ID and the corresponding committed row's `render_sha256` and `render_receipt_sha256`. All listed revisions must still have their original valid context, role evidence, authority and unmodified files. An interrupted state transaction or historical engine requires operator recovery before opening.

```sh
umask 077
/usr/bin/python3 owner_review.py
```

On that computer, open the printed loopback URL and enter the one-time code from `$CUTDESK_HOME/unlock` using a second local terminal. The code lasts at most 15 minutes. Session access ends on process exit, revocation, stale evidence or the earliest applicable expiry. Stop with Ctrl-C. A new grant or revision requires a fresh listener and code. The process binds only to 127.0.0.1 on an ephemeral port.

The owner page uses single byte ranges and checks the complete MP4 hash on the server before serving bytes. Access is checked on each request and between stream blocks. The client rechecks state every five seconds. Closing access cannot recall bytes already buffered or copied. Notes are local to the tab. No deliberate download or edit-list export is offered on this page.

## Handle a request

For the latest version only, one decision goes to `jobs/JOB/owner-requests/VERSION.json`. A repeat returns the same digest. A conflicting request is refused. The record includes the exact version, MP4, access grant digest, operator, concept, action and proposed fields. It is **untrusted editorial input**. It never enters `trusted-events` automatically.

Verify the current grant, selected concept, original plan and export. Authenticate the operator decision separately. The host records a trusted event with `op`, `operator`, `work_id`, `prior_version`, unused `target_version`, `prior_plan_sha256`, `prior_render_sha256`, `concept`, `role` of `private-editor`, an independent `source_reference` and `owner_request_sha256` computed with `cut_engine.digest` on the complete request.

| Owner choice | Event and additional fields | Result |
| --- | --- | --- |
| Trim | `stage-tail-trim`. Verify the retained interval independently. Include `cut_index`, `asset`, `source_in_ms`, `source_out_ms`, `trim_tail_ms` and `retained_observation` at the top level. | Staged rough plan and trim receipt |
| Restore | `stage-restore-trim`. Verify the original receipt and include `trim_event_id`. | Staged rough plan with restored timing |
| Editorial revision | `stage-revision-proposal`. Supply the operator's `revision_brief` of up to 480 characters. | Only `jobs/JOB/revision-proposals/TARGET.json` for the editor |
| Keep | No event or staging | No edit or approval |

While the grant is current, run this with the **reviewed version** and the host event ID. Replace the placeholders with actual values.

```sh
printf '%s\n' '{"op":"stage-owner-request","work_id":"JOB","version":"v1","event_id":"OPERATOR_EVENT"}' | python3 dispatch.py "$CUTDESK_HOME"
```

The dispatcher compares the request with the options for that exact export. Staging never selects or renders a cut. Give the new version its own route, reviewed brief and editor receipt. Use `revise` only with a separate trusted selection. Require fresh independent critique and issue a fresh grant only for the permitted versions. See [the generated owner exercise](test_owner.py) for a trim, restore and proposal.

The next acceptance is one newly cleared shoot on a real authenticated connection. Confirm authorized transfer, provider withdrawal, host identities, actual review on the intended device, one supervised revision and a second independent playback check. No remote partner access or unattended ingestion is enabled.
