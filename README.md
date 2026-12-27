# Cut Desk • private beta

**[Start here](QUICKSTART.md)** to check your workstation, run a synthetic shoot through private delivery and connect your own host.

A Linux workstation can turn a reviewed, source-timed plan into a vertical private cut. This package contains a generated browser exercise and a private operator dispatcher with a local owner review page. They run in separate workspaces. There is no hosting, platform login, automatic ingestion, publishing action or paid generation.

**Review an existing private job** with [the owner handoff](OWNER-REVIEW.md). The trusted operator pins the exact revisions and access grant. Use `owner_review.py` on the same workstation. Browser requests remain separate from trusted events.

## Open the generated lab locally

Use Python 3.11+ on Linux, Pillow, FFmpeg and FFprobe with libx264, AAC, libass, drawtext and WebP, fontconfig, DejaVu Sans and the time zone database. Ubuntu 24.04 packages are shown below. No Node, Docker, account or API key is needed for the lab.

```sh
sudo apt-get install ffmpeg fontconfig fonts-dejavu-core python3-pil tzdata
umask 077
work=$(mktemp -d)
/usr/bin/python3 lab.py "$work/study"
```

Open the loopback URL printed by the command **on that computer**. Read the one-time code from the displayed local file in a second terminal. Do not paste it into chat. Choose an opening, play the generated study, shorten the middle shot, restore timing and revisit the first version. A session lasts up to an hour. The code is valid for 15 minutes or one login. Stop with Ctrl-C. Use a new directory for another exercise. This screen is for generated studies only. Never point it at business media. Session notes are browser-local.

The worker renders 720×1280 review proxies at 30 fps. A 1080×1920 finish requires an exact rough storyboard lock through the dispatcher. Each revision records source and output digests, per-scene reuse, decoded frame counts, audio packet timing and private disposition. One continuous 48 kHz encode avoids AAC boundaries between shots. A technical result is separate from the creative verdict.

## Verify a fresh checkout

```sh
/usr/bin/python3 verify.py
/usr/bin/python3 verify.py test_portable test_drive_batch -v
# Optional system Chromium with H.264 and a Python interpreter with requirements-browser.txt
python browser_check.py
python owner_browser.py --long
```

The suite generates original geometric clips and diagnostic tones under a disposable directory. No media ships here. The optional phone-size check clicks through the real loopback page and verifies playback, a changed hash, scene reuse and exact restore. GitHub Actions runs the worker tests on pushes to main and by manual dispatch. Browser acceptance must be recorded separately.

## Use the private dispatcher

**Solo Operator** is the default for a standalone Linux worker used with Grok Bot, Codex, Claude Code or Muse. After an explicit human owner decision, the trusted operator runs `owner_approve.py` for the exact private artifact. This uses the local CLI and workspace.

**Strict Host** is for an external application that authenticates the owner and writes trusted approval events. Set `setup_workspace.py --mode strict-host` when provisioning. Existing `private` profiles still use Strict Host behavior.

Follow [QUICKSTART.md](QUICKSTART.md) for commands and [HOST.md](HOST.md) for the record contract. Both modes require independently observed runs, a critic with a distinct principal and run, and actual playback evidence. Role files and test receipts cannot prove a run. The beta supports scoped organic Instagram review. Paid editing, music generation, raw account connections and external delivery are disabled. A missing runner, permission, fresh observation, operator decision or independent review is a hold. The lab does not qualify a real client job.

Use [production readiness](PRODUCTION-READINESS.md) for the current release gates and the `inspect-export` command. It produces a frame sheet and technical observations without changing review status.

Read [BENCHMARK.md](BENCHMARK.md) before a pilot. Do not infer quality, retention or time savings from engineering tests. Keep private business context in the business's own restricted store. The portable codebase is the intended single upstream after acceptance. Keep historical jobs and their exact verifier in place, with no concurrent writer. No client cutover is part of this package.
