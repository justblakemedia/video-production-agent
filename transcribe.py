"""Local, offline speech drafts and cut-local caption cues for reviewed source intervals."""
import argparse
import io
import json
import math
import os
import re
import subprocess
import sys

sys.dont_write_bytecode = True
import cut_engine as w
import workspace


def validate(doc, duration=1200):
    w.need(isinstance(doc, dict) and set(doc) == {
        "schema", "work_id", "version", "asset", "source_sha256", "reviewed",
        "review_reference", "spans", "publication_authorized"
    } and type(doc["schema"]) is int and doc["schema"] == 1
        and doc["publication_authorized"] is False and type(doc["reviewed"]) is bool
        and isinstance(doc["source_sha256"], str) and re.fullmatch("[0-9a-f]{64}", doc["source_sha256"]),
        "invalid transcript schema or source hash")
    for key in ("work_id", "version", "asset"):
        w.key(doc[key])
    ref = doc["review_reference"]
    w.need((w.editorial.words(ref) and len(ref) <= 240) if doc["reviewed"] else ref is None,
           "reviewed transcripts require an operator listening reference")
    spans = doc["spans"]
    w.need(isinstance(spans, list) and 1 <= len(spans) <= 2400, "no speech or too many transcript spans")
    last = 0
    for span in spans:
        w.need(isinstance(span, dict) and set(span) == {"in", "out", "text", "confidence"}
               and w.editorial.time_pair(span["in"], span["out"])
               and last <= span["in"] < span["out"] <= duration
               and w.editorial.words(span["text"]) and len(span["text"]) <= 2000
               and span["text"].isprintable() and not set("{}\\").intersection(span["text"]),
               "invalid transcript span, timing or text")
        value = span["confidence"]
        w.need((value is None and doc["reviewed"]) or
               (type(value) in (float, int) and math.isfinite(value) and 0 <= value <= 1),
               "expected word confidence between 0 and 1")
        last = span["out"]


def local_model():
    os.environ["HF_HUB_OFFLINE"] = "1"
    try:
        from faster_whisper import WhisperModel
    except (ImportError, OSError, RuntimeError) as exc:
        raise ValueError("faster-whisper unavailable. Use manual transcription or see QUICKSTART.md") from exc
    model = workspace.HOME/"models"/"whisper"
    w.need(model.resolve() == model and all((model/name).is_file() and not (model/name).is_symlink()
           for name in ("model.bin", "tokenizer.json", "config.json")),
           "local Whisper model missing. Use manual transcription or run model setup in QUICKSTART.md")
    return WhisperModel(str(model), device="cpu", compute_type="int8", local_files_only=True)


def draft(model, path, packet, asset, pin, duration):
    # Preserve initial audio offsets. Never let a decoder open arbitrary embedded URLs.
    audio = w.run("ffmpeg", "-nostdin", "-v", "error", "-xerror", "-protocol_whitelist", "file",
                  "-format_whitelist", "mov", "-i", str(path), "-map", "0:a:0", "-vn",
                  "-af", "aresample=16000:async=1:first_pts=0", "-ac", "1", "-ar", "16000",
                  "-t", str(duration), "-c:a", "pcm_s16le", "-f", "wav", "-")
    segments, _ = model.transcribe(io.BytesIO(audio), word_timestamps=True, task="transcribe")
    spans = []
    for segment in segments:
        w.need(segment.words, "missing ASR word confidence. Transcribe manually")
        probabilities = [float(word.probability) for word in segment.words]
        w.need(all(0 <= p <= 1 for p in probabilities), "invalid ASR confidence")
        spans.append({"in":float(segment.start), "out":float(segment.end),
                      "text":segment.text.strip(), "confidence":min(probabilities)})
    doc = dict(schema=1, work_id=packet["work_id"], version=packet["version"], asset=asset,
               source_sha256=pin, reviewed=False, review_reference=None, spans=spans,
               publication_authorized=False)
    validate(doc, duration)
    return doc


def cue(doc, index):
    """One reviewed source span becomes one cut. Longer text needs operator splitting."""
    validate(doc)
    w.need(doc["reviewed"], "operator review required before captioning")
    w.need(type(index) is int and 0 <= index < len(doc["spans"]), "unknown transcript span")
    span = doc["spans"][index]
    length = span["out"] - span["in"]
    w.need(length >= .65 and len(span["text"]) <= 70, "review cut duration or split long caption")
    cut = {"asset":doc["asset"], "in":span["in"], "out":span["out"], "speech":True,
           "sound":"original", "captions":[{"in":0, "out":length, "text":span["text"]}]}
    w.caption_windows([cut], 20)
    return cut


def content_pin(doc):
    # The file location and reviewed() bind the exact version separately. The
    # same approved words must keep a locked storyboard identical at finish.
    return w.digest({k:v for k,v in doc.items() if k != "version"})


def reviewed(packet, asset, pin):
    job, version = w.key(packet["work_id"]), w.key(packet["version"])
    path = workspace.HOME/"jobs"/job/"transcripts"/version/(w.key(asset)+".json")
    w.need(path.resolve() == path and path.is_file() and path.stat().st_nlink == 1
           and path.stat().st_uid == os.getuid() and not path.stat().st_mode & 0o077
           and path.stat().st_size <= 1024*1024, "host-reviewed transcript file required")
    doc = w.read(path)
    validate(doc)
    w.need(doc["reviewed"] and (doc["work_id"], doc["version"], doc["asset"], doc["source_sha256"])
           == (job, version, asset, pin), "transcript review missing or bound to another source or version")
    return doc


def match(plan, packet, assets):
    """A plan cannot supply its own reviewed words. Editorial still checks every cue."""
    spoken = [b for c in plan["concepts"] for b in c["cuts"] if b.get("speech")]
    pins = plan.get("transcript_sha256", {})
    w.need(isinstance(pins, dict) and set(pins) == {b["asset"] for b in spoken},
           "pin one reviewed transcript per spoken asset in transcript_sha256")
    if not spoken:
        return
    references = {}
    for asset, sha in pins.items():
        doc = reviewed(packet, asset, assets[asset])
        w.need(content_pin(doc) == sha, "reviewed transcript changed")
        references[asset] = (doc["review_reference"],
                             {(s["in"], s["out"], s["text"]) for s in doc["spans"]})
    observations = {obs["id"]:obs for obs in plan["observations"]}
    for cut in spoken:
        ref, spans = references[cut["asset"]]
        obs = observations.get(cut.get("observation"), {})
        w.need(cut["speech"] is True and obs.get("review_reference") == ref
               and (cut["in"], cut["out"], obs.get("verbatim")) in spans,
               "spoken cut must match a reviewed transcript span and listening reference")


def main():
    import host_route
    import drive_batch
    import producer_packet
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job")
    parser.add_argument("version")
    parser.add_argument("asset")
    parser.add_argument("--cue", type=int, help="return a cut for a reviewed span, numbered from zero")
    args = parser.parse_args()
    job, version, asset = map(w.key, (args.job, args.version, args.asset))
    w.need(not workspace.LAB and version != "current", "private job and exact version required")

    def authorized():
        host = workspace.bind(workspace.HOME)
        catalog = host_route.load_record(host/"catalog", job)
        w.need(catalog["mode"] == "private-owner" and catalog["client_id"] == workspace.CLIENT,
               "private owner assignment required")
        packet, docs = host_route.route(host, job, version, catalog)
        drive_batch.read_current(host, packet, docs)
        check = host_route.research_gate(host, catalog, packet, docs)
        inventory = producer_packet.inventory(host/"jobs"/job, packet, docs)
        w.need(asset in inventory, "asset outside assigned shoot")
        return packet, check, inventory[asset]

    packet, check, (path, pin) = authorized()
    facts = producer_packet.media_read(w.inspect, path)
    w.need(facts["audio"] and facts["sha256"] == pin and .25 <= facts["duration"] <= 1200,
           "need a verified source with audio of at most 20 minutes")
    if args.cue is None:
        result = draft(local_model(), path, packet, asset, pin, facts["duration"])
    else:
        doc = reviewed(packet, asset, pin)
        validate(doc, facts["duration"])
        span = cue(doc, args.cue)
        result = dict(cut=span, transcript_sha256={asset:content_pin(doc)},
                      verbatim=span["captions"][0]["text"], review_reference=doc["review_reference"],
                      publication_authorized=False)
    w.need(authorized() == (packet, check, (path, pin)), "source authority changed")
    return result


if __name__ == "__main__":
    try:
        print(json.dumps(main(), ensure_ascii=False, allow_nan=False))
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, subprocess.SubprocessError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) else "check the host assignment, audio and local model"
        print(json.dumps(dict(state="held", reason=reason, publication_authorized=False)))
        sys.exit(1)
