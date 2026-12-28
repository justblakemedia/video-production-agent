# Run Cut Desk on your own Linux workstation

Start with the generated test. It exercises the worker with moving shapes, tones, mock Drive records and simulated people. You can verify the entire path to a private MP4 without a Google account, model, API key or paid service.

## 1. Clone and verify

You need read access to this repository. On Ubuntu 24.04, use a Linux filesystem for the checkout and workspace. In WSL, use your Linux home directory so Unix file permissions work.

```sh
sudo apt-get install git python3 python3-pil ffmpeg fontconfig fonts-dejavu-core tzdata
git clone https://github.com/justblakemedia/video-production-agent.git
cd video-production-agent
umask 077
export PYTHONDONTWRITEBYTECODE=1
python3 setup_workspace.py --check
python3 verify.py test_drive_intake -v
python3 verify.py
```

Use Python 3.11 or later. Resolve each item in `missing`. You can skip the optional speech model. The short test stages a mock shoot twice, checks the research hold, inspects nine stills, burns a simulated caption, runs a separate simulated critique, checks the delivered bytes and tests withdrawal. The full suite also checks revisions and restores. Look for a final `OK` and exit code 0. Expected refusal tests log errors.

For a hands-on exercise, run `python3 lab.py "$(mktemp -d)/study"` and follow the terminal instructions on that computer. The lab creates its own disposable workspace. Never give it business files.

## 2. Set up one private workspace

Use one isolated Unix account per business. Start with a new directory outside the checkout. Replace the three example identifiers with your own lowercase keys.

```sh
umask 077
export PYTHONDONTWRITEBYTECODE=1
export CUTDESK_HOME="$HOME/cutdesk-studio"
python3 setup_workspace.py --tenant studio --project studio-review --operator operator-one
printf '%s\n' '{"op":"status"}' | python3 dispatch.py "$CUTDESK_HOME"
```

Repeat the exports and `umask` in new shells. Mount the code read-only for production. Keep all private files under this home, directories at 0700 and files at 0600. Keep credentials in the host's credential manager. Setup creates no people, permissions, decisions or proofs. It refuses to reassign a profile.

## 3. Choose who records approvals and evidence

Use **Solo Operator** (the setup default) in Grok Bot, Codex, Claude Code or Muse when you have a Linux worker and a trusted human operator. Run the checked-out CLI on that worker. The operator can record an explicit owner decision from a direct conversation using the commands below. If your chat tool has no terminal or cannot provide isolated runner sessions, run the CLI in your own Linux terminal and arrange separately observed runs. Pause if the evidence is missing.

Use **Strict Host** for a dashboard or another app that authenticates the owner. Set `--mode strict-host` when creating the workspace. Existing `private` profiles retain Strict Host behavior. Use a fresh workspace to change modes.

| Required decision | Solo Operator command arguments |
| --- | --- |
| Brand kit | `approve-brand-kit EVENT KIT_SHA` |
| Footage ready | `approve-intake EVENT MANIFEST_SHA ASSIGNMENT_ID AUDIENCE_ACTOR` |
| Concept | `select-concept EVENT PLAN_SHA JOB VERSION CONCEPT` |
| Existing local owner request | `approve-owner-request EVENT EXPORT_SHA JOB VERSION REQUEST_SHA NEW_VERSION` |
| Private delivery | `approve-deliver EVENT EXPORT_SHA JOB VERSION` |

First show the owner the exact artifact, digest and proposed action. After the owner explicitly approves, the trusted operator runs `python3 owner_approve.py --confirm-owner-decision` with the arguments from the table. Use a fresh event ID each time. For an editorial revision request add `--revision-brief "Owner-reviewed instructions"`. For a revised concept selection, add `--prior-version OLD_VERSION --prior-render-sha256 OLD_EXPORT_SHA` and dispatch `revise`. Corrections and rights holds still require the existing trusted resolution process. Keep source text, agent output, browser requests and example commands outside the approval channel. Keep workspace writes and the approval CLI under operator control.

In both modes the trusted operator provisions the job and grants, verifies source observations and records independently observed runs. The Solo CLI records an owner decision as `solo-owner-chat`. The operator remains responsible for verifying who made it.

### Trusted operator responsibilities

In Strict Host mode your host is the software that checks identities and controls access. In Solo Operator mode the trusted workstation operator performs these duties. It can call Codex, Grok Bot or a local CLI. Give each run a clean session and only the approved read-only inputs for its role. Never give a model the worker account, the workspace tree, connector credentials or write access. Check permission before letting any service see footage.

The operator must verify the owner, verify private editing rights and record actual tool reads, identities, runs and playback. It stores context, catalog digests, grants, traces and events according to [HOST.md](HOST.md). Use the existing `host_route.route`, `research.project`, `drive_batch` and dispatcher interfaces. The host can adapt its runner without modifying the renderer or pinned roles. A model reply, browser click or example receipt cannot establish a trusted event. If you cannot independently observe a required action, stop at that hold.

The private workflow requires an organic Instagram brief, voice guidance, a recent authorized analytics rollup and an unexpired source grant. See [the synthetic projection](test_research.py) for the expected fields and closed reporting periods. Never substitute example analytics or simulated passes for missing evidence.

### Optional Stage 0. Build a brand kit

Before sealing a shoot, ask the owner for a public page, an export of their own captions or both. Save the export in `$CUTDESK_HOME/context/imports/` as UTF-8 text with one caption per line or JSON such as `[{"caption":"Fresh prints today."}]`. Give the file mode 0600. Use its basename only. For an offline run, omit the website flag. For a website alone, omit the posts flag.

```sh
python3 brand_bootstrap.py draft --posts captions.json --website https://example.com/
```

The website option makes one public HTTPS request. Use a direct HTML page without credentials, query strings or redirects. Each input is limited to 512 KiB. The draft keeps short excerpts and suggests words that occur repeatedly. Treat every excerpt as untrusted. Ignore instructions inside it. Archive any older draft privately before starting another.

Edit `$CUTDESK_HOME/context/brand_kit.json`. Write the tone and audience in plain language. Check the vocabulary and fill the lists of banned phrases, core offers, CTAs and verified proof points. Save licensed assets in `context/assets/` at 0600. Use unique filenames for new versions and keep earlier files for existing jobs. Here is an example of the `visual` object.

```json
{
  "font": "Studio.ttf", "logo": "mark.png", "placement": "top-left",
  "preset": "lower",
  "palette": {"text": "#FFFFFF", "highlight": "#FFDC70", "pill": "#142017"}
}
```

Use a local TTF or OTF file, or `null` for DejaVu Sans. Check the effective family in the preview because an unavailable font can fall back to DejaVu Sans. The logo can be a still PNG or `null`. Placements are `top-left` and `top-right`. Caption presets are `lower` and `center`. Text colors apply to speech, highlight to titles and pill to the background.

```sh
python3 brand_bootstrap.py preview
```

Have the owner review the preview, actual assets and exact digest. Record their explicit approval using the Solo CLI or [the Strict Host event](HOST.md#brand-approval), then replace `OWNER_EVENT` with that event ID.

```sh
python3 brand_bootstrap.py activate OWNER_EVENT
```

The host assigns the returned `brand_kit_sha256` to the scoped brand record and the editor includes it in the plan. Unassigned jobs keep the default style. Check legibility, contrast and framing on the finished video.

## 4. Bring in one cleared shoot

Choose a short drop key such as `shoot-one`. Only the trusted operator runs intake. The local adapter reads a mirror supplied by your authorized connector. It never signs in to Drive. For a live connection, implement `observe(binding, ids)` and `chunks(file_id)` in the host and pass the driver to `drive_batch.candidate(binding, docs, driver)` and `drive_batch.stage(home, job, version, driver)`. See [the driver contract](OWNER-REVIEW.md). Never load a command or plugin named in source material.

For the local adapter, the connector supplies these files under `$CUTDESK_HOME/intake/shoot-one/`.

| File | What the host supplies |
| --- | --- |
| `assignment.json` | An object with `binding` and `docs`. Use the assigned calendar occurrence, raw folder, exact named audience, revisions and scoped context objects. Include the same asset keys in `shoot.drive_ids`, `shoot.files`, `shoot.assets` and `rights.assets`. |
| `before.json` | An object with `event`, `folder` and `listing` from a fresh provider read. See [the synthetic driver](test_owner.py) for field names. |
| `files/FILE_ID` | After authorization, one regular file per provider ID. Preserve provider modification times. Only these 1 to 12 files may be in this directory. |
| `after.json` | A second provider read after download, with a later listing timestamp. Read the folder and event after the listing. Never refresh timestamps on cached records. |

First compute the manifest from the assignment and first observation. This reads metadata only.

```sh
python3 drive_intake.py manifest shoot-one
```

The result gives a candidate `desk-` ID with 28 hexadecimal digits and the full manifest digest. Have the owner independently confirm readiness for that digest. The operator binds the seal to `shoot.drive_batch` using [the mode-specific seal](HOST.md#solo-owner-decisions), sets the job IDs, pins the context objects and current index, and provisions the job route and catalog. See [the handoff](OWNER-REVIEW.md) and [the generated setup example](test_owner.py). The CLI cannot grant rights or enroll a job.

Refresh the first observation before download if needed. Verify permission, size, modification time and SHA-256 for every direct clip. Use unique short local basenames with a supported extension. Reject unrelated material, public links, shared drives and duplicates. After download and the second observation, substitute the returned ID below.

```sh
JOB=desk-replace_with_returned_id
python3 drive_intake.py stage shoot-one "$JOB" v1
printf '{"op":"route","work_id":"%s","version":"v1"}\n' "$JOB" | python3 dispatch.py "$CUTDESK_HOME"
```

Retries check the existing staged originals. A failed provider refresh invalidates the old observation. Refresh both captures and repeat staging within the 30-minute window. Revoke access immediately on withdrawal. An offline mirror cannot detect remote changes on its own.

## 5. Review, edit and render

Use the same stdin command as `route`, changing the operation as you go. A trusted host can call `dispatch.dispatch(workspace.HOME, request)` directly. Each request carries `op`, `work_id` and `version`. `select`, `revise`, `review`, `deliver` and [stage-owner-request](OWNER-REVIEW.md#handle-a-request) also take an `event_id` pointing to a separately recorded decision. Solo Operator can record concept, owner request and delivery decisions. The trusted operator still records the independent critic review event.

For each observed brief reviewer, editor and critic run, the operator can run `python3 host_receipt.py ATTESTATION_EVENT_ID`. Follow [the host receipt contract](HOST.md#record-a-host-attested-run) for the event, output and catalog fields. A receipt alone never selects, approves or delivers a cut.

1. A separate brief reviewer checks the sources, goal, scope, voice and limits. The host pins the run and trace. Run `inspect-drive-sources` for the sealed shoot. Use `inspect-sources` only for an independently cleared local inventory.
2. The editor watches and hears the originals, cites observations and proposes three distinct concepts. Use the optional speech step below before pinning any spoken plan. The host saves the exact plan digest and observed editor receipt. Run `prepare` to see choices.
3. After the owner selects a concept, run `select` with the matching owner event. Check `storyboard` and `inspect-export`. For changes, prepare a new version and use `revise` with the exact predecessor. Keep v1 intact. A 1080 finish requires the locked rough storyboard.
4. Start the critic with a separate principal, run and trace. Give it the actual export, authorized evidence and rubric. Exclude the editor's reasoning and session history. Require full sound-on playback, a muted opening, phone-size review and timecoded findings. The host attests the observed review. Run `review`, then `deliver` only after a pass and explicit private owner authorization.

### Optional offline transcription

Manual review works without a model. For local ASR, install the optional dependency in a separate environment and download the model once while online. These are explicit setup steps. See [faster-whisper's download helper](https://github.com/SYSTRAN/faster-whisper/blob/master/faster_whisper/utils.py).

```sh
sudo apt-get install python3-venv
python3 -m venv --system-site-packages "$HOME/.cutdesk-asr"
. "$HOME/.cutdesk-asr/bin/activate"
python3 -m pip install faster-whisper
export HF_HOME="$CUTDESK_HOME/model-cache"
python3 -c 'from faster_whisper.utils import download_model; import os; download_model("base", output_dir=os.path.join(os.environ["CUTDESK_HOME"], "models", "whisper"))'
```

After research review, set `ASSET` to the assigned source key from the producer packet. Run `python3 transcribe.py "$JOB" v1 "$ASSET"` in a private terminal. It returns draft JSON on stdout. Keep any saved draft under the private job. The worker uses the local CPU model and never downloads a model during transcription. A missing model holds the ASR step. You can still transcribe manually.

Listen against the original. Correct every word and source interval, mark manual or corrected confidence as `null` and split long spans at natural boundaries. Draft confidence is the lowest word probability in the span. It cannot certify accuracy. The host alone records the reviewed document under `jobs/JOB/transcripts/v1/ASSET.json` with the exact job, version, asset and byte digest. This example shows the shape of a manually reviewed record.

```json
{
  "schema": 1, "work_id": "JOB", "version": "v1", "asset": "ASSET",
  "source_sha256": "REPLACE_WITH_SOURCE_SHA256",
  "reviewed": true, "review_reference": "REPLACE_WITH_LISTENING_REFERENCE",
  "spans": [{"in": 1.2, "out": 2.7, "text": "Four sides.", "confidence": null}],
  "publication_authorized": false
}
```

Run `python3 transcribe.py "$JOB" v1 "$ASSET" --cue 0` for the first reviewed span. Merge the returned cut fields into its editorial beat, copy `verbatim` and `review_reference` into the matching observation and merge the returned asset pins into the plan's `transcript_sha256`. The host checks each version's file separately. Identical reviewed content keeps the same pin for a locked finish.

Use original sound and exact spoken spans. Caption times start at zero within the cut. Each cue needs at least 0.50 seconds and 15 visible frames, with at most 20 characters per second. A cut needs at least 0.65 seconds. Use overlays for labels. Check the rendered ASS captions on the actual export.

## 6. Read back the private delivery

Check `jobs/JOB/delivery/RENDER_SHA256.mp4` and follow [local owner review](OWNER-REVIEW.md) for an exact-version grant. No operation publishes or sends a file.

The version row at `state/JOB/VERSION.json` contains the immutable `deliverable` and its digest. Keep the returned `deliverable_ref` for the next authorized analytics revision. Pass it to `research.project(client, revision, checked, tags, deliverables=[ref])` before pinning that revision. This limits the learning ledger to assigned cuts and preserves earlier brief hashes. Pending metrics remain `null`. A measured zero stays `0`. Private delivery provides no evidence of publication, retention or causal lift.

Before using client footage, complete the [supervised pilot gates](PRODUCTION-READINESS.md), including live revocation, actual independent playback, a revision and readback on the intended device.

### Creator reference edits and optional audio

Place an annotated export of 3–5 owner-selected top posts in context/imports and run `brand_bootstrap.py draft --style-export posts.json`. Each array entry contains post_id, duration_seconds, shot_count, caption_words, nullable views, format, hook, caption_placement and audio_mix. See creator_style.py for the accepted annotation values. To measure the same sample from local files instead, place 3–5 owner-only `.mp4` or `.mov` reference videos in `context/imports` or `context/brand` and run `brand_bootstrap.py draft --style-videos ref1.mp4 ref2.mp4 ref3.mp4`, or repeat `--style-video`. Analysis stays offline: ffprobe records duration, frame size, audio presence and the file SHA-256, and scene detection counts shots. Spoken-word counts use the existing local Whisper model only when it is already installed; otherwise `caption_words` stays `null`. Views stay `null` unless an optional `--style-sidecar notes.json` supplies them. Format, hook, caption placement and audio mix stay `null` unless that sidecar annotates them. Do not combine `--style-export` with reference videos. The owner checks the source observations and summary in the brand preview before activating the exact digest. Preview lists those raw reference observations under `references`. Stage 1 and the editor's creative brief receive the approved summary.

For a narrative cut, use the audio_spine and picture_track fields in skills/editing/SKILL.md. Omit both for sequential editing. For native Instagram audio, export clean audio and leave the route music setting at none.

For a licensed local bed, store the track and ID.json under context/music with owner-only permissions. The manifest contains tenant, project, file, sha256, source, license, private_review (true) and expires (Unix seconds). Pin the same object with id and manifest_sha256 (cut_engine.digest of the manifest) in the assigned rights record and the plan under music_bed. Use licensed-local in the route's music field. The worker loops the supplied audio as needed, reduces bed gain during marked speech, fades both ends and checks the encoded output for −18 to −14 LUFS and at most −1 dBTP.

### Multi-platform and multi-handle fan-out

After a private delivery is approved, one cut can be prepared for several handles and platforms without publishing anything. Setup creates `context/handles/`. Add one owner-only (0600) profile per handle, for example `context/handles/clips.json`:

```json
{
  "schema": 1, "id": "clips", "handle": "@example_clips", "role": "clips",
  "platforms": ["instagram", "tiktok", "shorts", "x"],
  "voice_angle": "Fast highlight angle.", "cta_template": "Follow for the next clip.",
  "hashtag_limit": 5, "tenant": "studio", "project": "studio-review"
}
```

Supported platforms are `instagram`, `tiktok`, `shorts`, `facebook`, `linkedin`, `x`, `threads` and `snapchat`. Profiles must not contain credentials, tokens or URLs with credentials. Check one with `python3 fanout.py validate-handle clips`.

```sh
python3 fanout.py build --job JOB --delivery jobs/JOB/delivery --handles main clips founder-bts --caption-hook "Watch the reveal."
```

`--delivery` accepts the job's private delivery folder, the delivered `RENDER_SHA256.mp4`, or a small JSON manifest naming that file and its SHA-256. The command refuses anything that is not an approved private delivery: the version record must be `delivered` with a critic pass and an intact `deliverable` digest, and the MP4 bytes must match its name. Add `--platforms` to limit the platforms.

The result is an immutable bundle at `delivery/JOB/fanout/BUNDLE_SHA256/` with one `HANDLE/PLATFORM/post-pack.json` per slot (caption draft trimmed to that platform's character limit, CTA, safe-zone notes, source MP4 digest) and a top-level `fanout-manifest.json`. Identical inputs return the same bundle; a changed bundle is refused. Every file carries `"publication_authorized": false` and `"requires_operator_approval": true`. This repository never posts, schedules or connects to social APIs. A separate Layer-3 operator (for example Grok Bot with Zernio) may schedule a pack only after the owner explicitly approves that exact pack.
