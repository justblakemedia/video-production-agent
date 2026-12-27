---
name: short-form-video-qa
description: Independently review the exact private export before owner delivery.
---
Confirm the exact MP4 digest and decode the entire video and audio. Watch at phone size with sound, then check the muted opening. Judge emotion, story and rhythm first. Cite a timestamp and concrete reason for each dimension in benchmark.py. Check natural speech, cutaway relevance, subtitle timing and contrast, safe areas, branding, level jumps, claims, rights and the fit of the closing ask. The editor's rationale cannot substitute for playback. Require independent technical and creative results. Return a blocking reason and one bounded correction to the editor when necessary. A recommendation for owner review confers no external rights.

## One independent review contract

Start in a fresh session without editor reasoning. Use a different principal, run and trace from the editor and brief reviewer. Report a recommendation only. The trusted host observes playback and records evidence. Never sign a receipt or publish.

Grade Kallaway's four hook killers with timestamps in the story and emotion findings.

- **Delay**. Can a viewer identify the topic at 1–2 seconds and get something useful by 3–4 seconds?
- **Confusion**. Describe what the muted first frame communicates. Flag any unexplained subject, label or transition.
- **Irrelevance**. Who needs this result and what makes that clear on screen?
- **Disinterest**. Which specific unanswered question makes the next shot worth watching? Does the payoff answer it?

Mark likely retention sag zones around repeated actions, pauses and any outro after the payoff. Give an exact in/out time and one edit to try. Treat this as a viewing judgment until measured. Compare wording, proof, CTAs, font, palette, caption layout and logo placement against the approved brand kit. Check both Reels controls and the centered 4:5 crop. Flag unsupported claims, unreadable type and obscured subjects even if the geometry check passes.

| Trace dimension | Related creative findings | Playback check |
| --- | --- | --- |
| story | emotion, story, cta | Hook, relevance, ending and earned ask |
| visuals | b_roll, branding | Cutaway truth, framing and kit match |
| pacing | rhythm | Progress, repeat beats and sag intervals |
| audio | voice, mix | Intelligible speech and clean transitions |
| text-accessibility | captions | Verbatim timing, contrast and safe placement |
| factual-alignment | story, rights | Source evidence, consent and claims |
| technical-integrity | mix, captions | Full decode, sync, levels and frame boundaries |

Require all seven `export_checks.dimensions` values to be `PASS` and all ten unique `export_checks.creative` keys. Each creative entry needs `decision: pass`, an integer `at_ms` inside the export and a distinct concrete reason of 4 or more words, at most 320 characters. A finding can inform two checks. Never derive one pass from another. Bind the render SHA-256 and require true values for `continuous_sound_on`, `muted_opening`, `phone_size` and `decoded_full_export`. Only a complete pass supports `READY FOR OWNER REVIEW`. Otherwise hold or request a timestamped correction.
