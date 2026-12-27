# Production readiness

**Supervised engineering beta.** The worker can make a real file from staged, approved inputs. The lab opens generated studies only. A separate [loopback owner entry point](OWNER-REVIEW.md) reads verified private exports under a short-lived host grant. Automated acceptance uses generated media and a simulated driver. There is no live Drive downloader, registered reviewer host, remote partner UI, unattended phone sync, paid lane or publication route here. Existing supervised workflows must retain their original verifier and writer until a separate pilot passes.

## What the operator can establish

| Interface | Verified behavior | Evidence still needed |
|---|---|---|
| `route`, `inspect-sources`, `inspect-drive-sources` | Scoped context, independent research records, rights, source fingerprints, sealed Drive observations and three navigation stills per source. Both local intake and preparation reject identical paths and duplicate SHA-256 content before probing. | A real host must authenticate the people, current permissions and observed reads. Check full source intervals for privacy, actions, speech, factual accuracy, releases and background audio. |
| `prepare`, `select`, `storyboard`, `revise` | Three evidence-linked concepts or hold, private operator selection, protected tail trim and restore, cached scenes, 720 proxy and locked 1080 finish. | Validate source observations against motion and sound. Compare two plausible openings blind at phone width. Keep the creator's natural voice, including motivated pauses. |
| `inspect-export` | Exact current MP4 and receipt hashes, frame sheet, timed caption windows, loudness, true peak and detector intervals. | Watch the entire export at phone size with sound and the opening muted. Inspect every flag, including declared holds. Listen for edits that change meaning, cadence or ambience. |
| `review`, `deliver` | Separate technical and timestamped creative findings, exact-version corrections, local owner copy with digest readback. | Actual independent playback and explicit human approval. Recheck the file and playback on the authorized destination device. No external send is implemented. |

## Operator evidence

After selecting the current rough or finished version, run the following under [the host contract](HOST.md).

```sh
printf '%s\n' '{"op":"inspect-export","work_id":"example","version":"v1"}' | /usr/bin/python3 dispatch.py "$CUTDESK_HOME"
```

The private job receives `review-evidence/<evidence_id>/report.json` and `proof.jpg`. Keep both under the same access and retention policy as the footage. The output stays at `needs_human_review`. It never records a reviewer pass. Repeating the request checks current authority, decodes again and rejects changed evidence at the same address.

- The renderer measures the visible bounds of generated ASS text and pills and checks the logo rectangle. `inspect-export` repeats the measurement and compares `graphics` with the render receipt. Keep the top 14%, bottom 35% and each side's 6% clear on 9:16. Cut Desk reserves 16% total on the right for Reels icons and also fits graphics inside the centered 4:5 grid crop. The resulting rectangles are `[44,190,604,832]` at 720×1280 and `[65,285,907,1248]` at 1080×1920, with exclusive right and bottom coordinates. Shorten labels or split reviewed speech at a verified boundary if text overflows. Check faces, source lettering, contrast and actual app controls by eye.
- Frame numbers start at zero. The sheet includes the first and last decoded pictures, adjacent frames at cuts and planned hold boundaries, then caption transitions within a 120-image budget. All caption windows are in the report. A cut-local subtitle uses rounded ASS centiseconds and an exclusive end frame. The pilot requires at least 0.50 seconds and 15 visible frames, with at most 20 characters per second on both clocks. An integer plan field `caption_max_cps` from 1 to 20 can tighten the limit. Split or retime dense text without changing verbatim speech. Short graphic labels use overlays. Windows describe timing, not OCR, word accuracy or human readability.
- FFmpeg checks near-black intervals of at least 250 ms at 98% black, freezes of at least 500 ms at −50 dB, and silence of at least 500 ms below −45 dB. A silence or freeze contained within a corresponding planned span with 70 ms tolerance is marked planned. All intervals remain visible. Measure integrated LUFS and true peak in dBTP for the whole file. A digital mute has no finite peak. No automatic gain or rejection threshold is implied.
- Processing is limited to current 30 fps exports up to 90 seconds, 25 shots and 120 seconds of diagnostic subprocess time. Review the exact MP4, including anything outside the proof images. Labels and intent cannot establish that a hold looks natural.

## Release gates

**P0 — before real client use.** A trusted adapter must enforce one isolated account per tenant, validate live source and audience before and after transfer, record independent identities and observations, and demonstrate revocation. Test a newly authorized recording through upload, explicit readiness, deduplication and private device readback. Require verified transcript intervals, claims, likeness, location and sound permissions. Record source digests, versions, approval, exact export hash, critic findings and destination readback privately. Run the [blind quality and timing protocol](BENCHMARK.md) before claiming professional parity or savings. Current tests use simulated actors. A host that invents its own evidence cannot establish independent approval.

**P1 — operational hardening.** Add quarantine and explicit reconciliation for a crash between render rename and state commit. Fault-inject both sides of commit. Preserve rejection of orphaned cache entries. Restrict all low-level lab CLI path arguments to the lab and test sibling directories. Use only disposable, trusted local examples today. Test rotated phone MOV, VFR, source frame rate, color management, typography, safe cropping, long captions and multi-track dialogue. Compare dry audio and any isolated or repaired version by ear with sample offsets recorded. Test larger exports on the intended device. Owner playback supports authenticated single ranges and verifies the full digest on the server. The lab currently reads the full MP4 and output is fixed at vertical 30 fps.

**Optional improvements (P2).** Validate local ASR confidence against real listening checks. Add reusable motion treatments and reconcile private cut records to post outcomes only with the required evidence and rights. Track missing observations separately from zero. No automatic camera transfer claim until a recording arrives in the approved folder without a manual upload and one ready event produces one job with matching bytes on replay.

### Analytics portability

The editing engine accepts isolated business workspaces. The current analytics reader in `research.py` requires one organic Instagram channel, a Zernio account post rollup and closed periods in America/New_York. A future analytics adapter must demonstrate a synthetic non-Zernio provider and a non-Eastern zone near local midnight. Verify provenance, matched closed windows, timezone boundaries, missing versus zero observations and paid versus organic separation before adding a second reader.

## Reusable guidance and research

| Source | Decision for this package |
|---|---|
| Local video-production guidance and the review-export and compare-selects helpers | Adapt inventory, interval review, cut-frame evidence, metering and blind comparisons. The helpers and provider job script are not runtime dependencies. |
| Editorial, research and QA skills shipped here | Use the pinned role packets. Short-form editing and critique are separate assignments. A skill file or a still frame cannot attest to a completed run. |
| Video understanding, speech-to-text and voice isolation | Optional analysis only. Installed guidance does not guarantee a callable connector. Even a path-based adapter may upload bytes. Verify capability, authorization and processing scope first. The [optional offline transcription CLI](QUICKSTART.md#optional-offline-transcription) produces drafts for operator review. It does not run during dispatch. No isolation runs here. |
| Provider video, original music and ad-music workflows | Reference or separately authorized production options only. No soundtrack module, provider job or embedded music is included. |
| Content strategy, social, ad creative and paid analysis | Inform the private brief. Keep private voice guides in the business context. Keep paid outcomes apart from organic observations. |
| Motion graphics and UI animation | Consider optional titles and captions separately from browser interaction. [Remotion's caption model](https://www.remotion.dev/docs/captions/caption) separates timing and confidence. Keep a single cue source and leave unknown confidence unset. |
| [Hayden Hillier-Smith](https://www.musicbed.com/articles/filmmaking/masterminding-viral-edits-with-hayden-hillier-smith/) and [Walter Murch](https://www.webofstories.com/play/walter.murch/293) | Judge whether footage conveys feeling, story and rhythm before adding an explanation or effect. Ask which shot can be removed without losing meaning. |
| [Blackmagic training](https://www.blackmagicdesign.com/products/davinciresolve/training) and [Frame.io review](https://blog.frame.io/2020/05/26/workflow-from-home-episode-11-asynchronous-review/) | Review dialogue, mix, color and captions separately. Tie every correction to a time and immutable version. |
| [Instagram best practices](https://about.fb.com/news/2024/10/best-practices-education-hub-creators-instagram/amp/) and [Meta Reels guidance](https://www.facebook.com/business/learn/lessons/create-fb-ig-reels) | Decide the goal and audience per account. Test an authentic opening and a relevant closing ask. No generic scaling or retention claim. |

## Acceptance commands

Run `/usr/bin/python3 verify.py` for the generated suite. For the specific evidence check run `/usr/bin/python3 verify.py test_scene_revision.Revision.test_export_proof_uses_actual_frames_and_cannot_approve -v`. It independently decodes caption pixels, checks both sides of cuts and a hold, distinguishes planned and unplanned events, verifies the report and rejects tampered evidence and source bytes. No camera footage or speech model is involved.
