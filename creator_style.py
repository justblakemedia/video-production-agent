"""Summarize owner-selected reference posts from a private annotated export or local reference videos."""
from collections import Counter
import math
import re
import subprocess
from common import need, file_digest, run

OPTIONS = {
    "format": {"a-roll-spine-plus-broll","voiceover-montage","talking-head-punch-in","music-montage"},
    "hook": {"question","cold-open","payoff-first","demonstration","statement"},
    "caption_placement": {"lower","center","none"},
    "audio_mix": {"licensed-bed","native-ig-audio","voice-nat-sound"},
}
VIDEO_LIMIT = 250 * 1024 * 1024
FORMATS = "mov,mp4,m4a,3gp,3g2,mj2"
SCENE = 0.3
NOTES = {"views", *OPTIONS, "caption_words"}


def summarize(rows):
    need(isinstance(rows,list) and 3 <= len(rows) <= 5, "select three to five top posts")
    ids = set()
    pacing, density, views = [], [], {}
    for row in rows:
        key = row["post_id"]
        need(isinstance(key,str) and re.fullmatch(r"[A-Za-z0-9_-]{1,100}",key)
             and key not in ids, "duplicate or invalid source post")
        ids.add(key)
        # Reference-video rows leave unobservable annotations null. Annotated exports stay strict.
        observed = row.get("source") == "reference-video"
        need(all(row[k] in choices or observed and row[k] is None for k,choices in OPTIONS.items()),
             "invalid reference annotation")
        seconds,shots,words = row["duration_seconds"],row["shot_count"],row["caption_words"]
        need(type(seconds) in (int,float) and math.isfinite(seconds) and 0 < seconds <= (1200 if observed else 600)
             and type(shots) is int and 1 <= shots <= 1000
             and (words is None and observed or type(words) is int and 0 <= words <= 3000),
             "invalid reference measurements")
        pacing.append(round(seconds/shots,3))
        if words is not None:
            density.append(round(words/seconds,3))
        count = row.get("views")
        need(count is None or type(count) is int and count >= 0,"invalid reported views")
        views[key] = count
    def dominant(field):
        counts = Counter(row[field] for row in rows if row[field] is not None)
        if not counts:
            return None
        return next(iter(counts)) if len(counts)==1 else (
            counts.most_common()[0][0] if counts.most_common()[0][1]>counts.most_common()[1][1] else None)
    modes = {field:dominant(field) for field in OPTIONS}
    # A within-sample pattern is descriptive. No comparison to the creator's entire feed.
    unusual = [dict(post_id=row["post_id"],views=views[row["post_id"]],
                    differences={k:row[k] for k,v in modes.items()
                                 if v and row[k] is not None and row[k]!=v})
               for row in rows if any(v and row[k] is not None and row[k]!=v for k,v in modes.items())]
    # Missing caption counts stay missing. Never fill them with zero.
    words_range = [min(density),max(density)] if len(density)==len(rows) else None
    return dict(dominant_format=modes["format"],hook_style=modes["hook"],
                caption_placement=modes["caption_placement"],audio_mix=modes["audio_mix"],
                shot_seconds_range=[min(pacing),max(pacing)],caption_words_per_second=words_range,
                views_by_post=views,within_sample_outliers=unusual,account_baseline=None)


def probe(path):
    import json
    info = json.loads(run(
        "ffprobe","-v","error","-protocol_whitelist","file","-format_whitelist",FORMATS,
        "-show_format","-show_streams","-of","json",str(path),timeout=60))
    streams = info.get("streams") or []
    video = next((s for s in streams if s.get("codec_type")=="video"), None)
    need(video is not None, "reference video has no picture")
    duration = float(info["format"]["duration"])
    width, height = int(video["width"]), int(video["height"])
    need(math.isfinite(duration) and 0.25 <= duration <= 1200
         and 0 < width <= 8192 and 0 < height <= 8192, "reference video outside inspection bounds")
    return dict(duration_seconds=round(duration,3), width=width, height=height,
                audio=any(s.get("codec_type")=="audio" for s in streams),
                sha256=file_digest(path))


def shot_count(path):
    done = subprocess.run(
        ["ffmpeg","-nostdin","-hide_banner","-protocol_whitelist","file","-format_whitelist",FORMATS,
         "-i",str(path),"-vf",f"select='gt(scene,{SCENE})',showinfo","-an","-f","null","-"],
        capture_output=True, timeout=180)
    need(done.returncode == 0, "reference scene detection failed")
    changes = len(re.findall(rb"pts_time:[0-9.]+", done.stderr))
    need(changes <= 999, "too many observed scene changes")
    return changes + 1


def speech_words(path, duration, audio):
    """Count spoken words with the existing offline local model. Missing model or silence stays null."""
    if not audio:
        return None
    try:
        import io
        import transcribe
        model = transcribe.local_model()
        audio_bytes = run("ffmpeg","-nostdin","-v","error","-xerror","-protocol_whitelist","file",
                          "-format_whitelist","mov","-i",str(path),"-map","0:a:0","-vn",
                          "-af","aresample=16000:async=1:first_pts=0","-ac","1","-ar","16000",
                          "-t",str(duration),"-c:a","pcm_s16le","-f","wav","-",timeout=180)
        segments, _ = model.transcribe(io.BytesIO(audio_bytes), word_timestamps=True, task="transcribe")
        words = 0
        for segment in segments:
            words += len(re.findall(r"\S+", segment.text or ""))
        return words if words else None
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError, ImportError):
        return None


def observe(path, post_id, notes=None):
    facts = probe(path)
    shots = shot_count(path)
    need(file_digest(path) == facts["sha256"], "reference video changed during analysis")
    words = speech_words(path, facts["duration_seconds"], facts["audio"])
    row = dict(post_id=post_id, source="reference-video", duration_seconds=facts["duration_seconds"],
               shot_count=shots, shot_seconds=round(facts["duration_seconds"]/shots,3),
               caption_words=words, views=None, format=None, hook=None, caption_placement=None,
               audio_mix=None, width=facts["width"], height=facts["height"], audio=facts["audio"],
               sha256=facts["sha256"], scene_threshold=SCENE)
    if notes:
        need(isinstance(notes,dict) and set(notes) <= NOTES, "invalid reference sidecar entry")
        for key, value in notes.items():
            row[key] = value
    return row


def sidecar(rows, ids):
    need(isinstance(rows,list), "expected a list of reference notes")
    notes = {}
    for row in rows:
        need(isinstance(row,dict) and isinstance(row.get("post_id"),str), "invalid reference sidecar entry")
        key = row["post_id"]
        need(key in ids and key not in notes, "sidecar post does not match one reference video")
        notes[key] = {k:v for k,v in row.items() if k != "post_id"}
        need(set(notes[key]) <= NOTES, "invalid reference sidecar entry")
    return notes
