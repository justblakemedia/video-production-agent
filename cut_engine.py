#!/usr/bin/env python3
"""Private, local worker for the existing short-form editor. No server or publisher."""
import workspace


import argparse, fcntl, hashlib, io, json, math, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path
import editorial
import brand_bootstrap as brand
import joblog
from common import file_digest as sha, json_digest as digest, need, run
from PIL import Image, ImageDraw

PLATFORMS = {"instagram": 90, "tiktok": 90, "shorts": 60, "facebook": 90, "linkedin": 90}
PROFILES = {"review-720": (720, 1280, "21"), "finish-1080": (1080, 1920, "17")}
TEMPLATES = {"place-first", "process-first", "reveal-first"}


def read(p):
    return json.loads(Path(p).read_text())


def save(p, v):
    Path(p).write_text(json.dumps(v, indent=2, ensure_ascii=False) + "\n")


def key(s):
    need(isinstance(s, str) and re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", s), "invalid identifier")
    return s


def bounded(root, rel):
    need(isinstance(rel, str) and not Path(rel).is_absolute(), "use a relative source")
    root = Path(root)
    need(not root.is_symlink() and ".." not in Path(rel).parts, "unsafe source symlink or path")
    root = root.resolve(strict=True)
    p = root
    for part in Path(rel).parts:
        p = p / part
        need(not p.is_symlink(), "unsafe source symlink")
    p = p.resolve(strict=True)
    need(
        p.is_relative_to(root) and p.is_file() and p.suffix.lower() in {".mov", ".mp4", ".m4v"},
        "source outside approved folder or unsupported",
    )
    return p


def inspect(p):
    info = json.loads(
        run(
            "ffprobe",
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            "mov",
            "-show_format",
            "-show_streams",
            "-of",
            "json",
            str(p),
        )
    )
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    return {
        "duration": float(info["format"]["duration"]),
        "width": v["width"],
        "height": v["height"],
        "audio": any(s["codec_type"] == "audio" for s in info["streams"]),
        "sha256": sha(p),
    }


def verify_sources(inventory, mismatch):
    """Check the entire authorized inventory before probing even its first source."""
    paths = set()
    digests = set()
    for path, expected in inventory.values():
        need(path not in paths and expected not in digests, "duplicate source path or content")
        need(sha(path) == expected, mismatch)
        paths.add(path)
        digests.add(expected)


def media(plan, root):
    need(plan["client"] == workspace.CLIENT, "wrong client")
    need(0 < len(plan["sources"]) <= 30, "1–30 source limit")
    result = {}
    for a in plan["sources"]:
        aid = key(a["id"])
        need(aid not in result, "duplicate source")
        need(
            a["client"] == plan["client"]
            and a.get("private_edit") is True
            and a.get("rights_reference"),
            "no private edit evidence",
        )
        uses = a.get("allowed_uses")
        need(
            isinstance(uses, list)
            and all(x in ("organic", "review", "paid") for x in uses)
            and len(set(uses)) == len(uses)
            and plan["usage"] in uses,
            "usage not cleared",
        )
        result[aid] = (bounded(root, a["file"]), a["sha256"])
    verify_sources(result, "source changed")
    for aid, (p, expected) in result.items():
        facts = inspect(p)
        need(facts["sha256"] == expected, "source changed")
        duration = facts["duration"]
        need(
            math.isfinite(duration)
            and 0.25 <= duration <= 1200
            and 0 < facts["width"] <= 8192
            and 0 < facts["height"] <= 8192,
            "source outside inspection bounds",
        )
        result[aid] = (p, facts)
    return result


def validate(plan, root, require_editorial=False):
    need(
        plan["platform"] in PLATFORMS and plan["usage"] in ("organic", "paid", "review"),
        "invalid destination",
    )
    need(plan.get("export_profile", "review-720") in tuple(PROFILES), "invalid export profile")
    assets = media(plan, root)
    cs = plan["concepts"]
    need(len(cs) == 3 and len({key(c["id"]) for c in cs}) == 3, "three distinct concepts required")
    advanced = (
        "editorial_version" in plan
        or require_editorial
        or (plan.get("fixture") is not True and plan["usage"] != "review")
    )
    if advanced:
        editorial.validate(plan, assets)
    else:
        need({c["template"] for c in cs} == TEMPLATES, "legacy proof requires distinct templates")
    max_cps = plan.get("caption_max_cps", 20)
    need(type(max_cps) is int and 1 <= max_cps <= 20, "invalid caption limit")
    openings = set()
    for c in cs:
        need(
            c["story"].strip() and c["rationale"].strip() and c["platform_treatment"].strip(),
            "missing editorial input",
        )
        need(
            c["evidence_status"] in ("hypothesis", "measured")
            and (c["evidence_status"] != "measured" or c.get("performance_reference")),
            "missing performance evidence",
        )
        need(1 <= len(c["cuts"]) <= 25, "cut count")
        editorial.picture_track(c, assets, sum(audio_lengths(c["cuts"])[1]), plan.get("observations", []), advanced)
        total = 0
        for b in c["cuts"]:
            _, f = assets[b["asset"]]
            a, e = b["in"], b["out"]
            need(
                all(type(n) in (float, int) and math.isfinite(n) for n in (a, e))
                and 0 <= a < e <= f["duration"] + 0.02
                and e - a >= 0.65,
                "bad source timecode",
            )
            need(
                isinstance(b["overlay"], str)
                and len(b["overlay"]) <= 76
                and all(len(x) <= 23 for x in b["overlay"].splitlines())
                and len(b["overlay"].splitlines()) <= 3,
                "overlay too long",
            )
            need(
                b["evidence"].strip()
                and b.get("framing", "fit") in ("fit", "center-crop", "food-detail"),
                "missing evidence/framing",
            )
            need(
                b["sound"] in ("original", "silent") and (b["sound"] != "original" or f["audio"]),
                "no original audio",
            )
            for cap in b.get("captions", []):
                need(
                    0 <= cap["in"] < cap["out"] <= e - a + 0.001
                    and isinstance(cap["text"], str)
                    and 0 < len(cap["text"]) <= 70
                    and not set("{}\\").intersection(cap["text"]),
                    "invalid source captions",
                )
            need(not b.get("speech") or b.get("captions"), "speech needs verified captions")
            hold = b.get("hold_last", 0)
            need(
                type(hold) in (float, int)
                and math.isfinite(hold)
                and 0 <= hold <= 3
                and (not hold or b["sound"] == "silent"),
                "freeze requires silent cut of 0–3s",
            )
            total += e - a + hold
        need(
            total
            <= (
                30
                if (plan["usage"] == "paid" or (advanced and plan.get("intent") == "paid"))
                else PLATFORMS[plan["platform"]]
            ),
            "template duration exceeded",
        )
        caption_windows(c["cuts"], max_cps)
        h = c["cuts"][0]
        openings.add((h["asset"], h["in"], h["overlay"].strip().casefold()))
    need(len(openings) == 3, "duplicate openings")
    return assets


def choices(plan):
    result = []
    for c in plan["concepts"]:
        summary = {
            k: c[k]
            for k in (
                "id",
                "template",
                "story",
                "rationale",
                "platform_treatment",
                "evidence_status",
            )
        }
        if plan.get("editorial_version") == 2:
            first = next(r for r in plan["observations"] if r["id"] == c["cuts"][0]["observation"])
            summary.update(
                viewer_question=c["viewer_question"],
                first_beat=first["visible_or_heard"],
                ending=c["ending"],
                limitation=c["limitation"],
            )
        result.append(summary)
    return result


def accept(plan, selection, proof=False, fixture_mode=False):
    need(selection["plan_sha256"] == digest(plan), "stale approval")
    if proof:
        need(
            plan["usage"] == "review"
            and selection["actor"] == "internal-reviewer"
            and selection["decision"] == "internal-technical-proof"
            and selection["source_reference"].strip(),
            "not an internal proof",
        )
        return next(c for c in plan["concepts"] if c["id"] == selection["concept"])
    need(not fixture_mode or (plan.get("fixture") is True and not proof), "not a fixture")
    need(not plan.get("fixture") or fixture_mode, "fixture jobs cannot use the normal render path")
    need(
        selection["actor"] == ("fixture-reviewer" if fixture_mode else workspace.OPERATOR)
        and selection["decision"] == "select-for-private-draft"
        and selection["source_reference"].strip(),
        "no attributable private selection",
    )
    return next(c for c in plan["concepts"] if c["id"] == selection["concept"])


def ff(*args, cwd=None):
    subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-nostdin",
            "-y",
            "-filter_threads",
            "1",
            *map(str, args),
        ],
        check=True,
        capture_output=True,
        cwd=cwd,
        timeout=300,
    )


def ass_ticks(t):
    return round(t * 100)


def caption_windows(cuts, max_cps):
    """Clip ASS exposure to the rendered scene and record zero-based, half-open frames."""
    windows = []
    offset = 0
    for index, (cut, count) in enumerate(zip(cuts, audio_lengths(cuts)[1], strict=True)):
        previous = 0
        for cue in cut.get("captions", []):
            first, end = (ass_ticks(cue[k]) for k in ("in", "out"))
            start = (first * 30 + 99) // 100
            stop = min(count, (end * 30 + 99) // 100)
            chars = len(cue["text"].strip())
            need(first >= previous and chars > 0 and end - first >= 50 and stop - start >= 15
                 and chars * 100 <= max_cps * (end - first)
                 and chars * 30 <= max_cps * (stop - start),
                 "caption exposure too short, overlapping or too fast")
            windows.append(dict(cut=index, start_frame=offset + start, end_frame_exclusive=offset + stop,
                                start_cs_in_cut=first, end_cs_in_cut=end, characters=chars))
            previous = end
        offset += count
    return windows


def ass_time(t):
    n = ass_ticks(t)
    return "%d:%02d:%02d.%02d" % (n // 360000, (n // 6000) % 60, (n // 100) % 60, n % 100)


def ass_color(rgb):
    return "&H00" + (rgb[5:7] + rgb[3:5] + rgb[1:3]).upper()


def captions(path, items, style=None, overlay=""):
    style = style or brand.active(None)
    palette = style["visual"]["palette"]
    primary, highlight, pill = [ass_color(palette[k]) for k in ("text","highlight","pill")]
    margin = {"lower":480, "center":560}[style["visual"]["preset"]]
    font = style["font"]
    bold = 0 if style["font_sha256"] else -1
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 720
PlayResY: 1280
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Speech,{font},34,{primary},{highlight},{pill},{pill},{bold},0,0,0,100,100,0,0,3,4,0,2,72,144,{margin},1
Style: Title,{font},38,{highlight},{primary},{pill},{pill},{bold},0,0,0,100,100,0,0,3,6,0,8,72,144,296,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    def dialogue(name, start, end, text):
        need(text.strip() and not set("{}\\").intersection(text)
             and all(ch == "\n" or ch.isprintable() for ch in text), "unsafe ASS text")
        return (f"Dialogue: 0,{ass_time(start)},{ass_time(end)},{name},,0,0,0,,"
                + text.replace("\n", r"\N") + "\n")

    if overlay:
        header += dialogue("Title", 0, 100, overlay)
    for c in items:
        header += dialogue(c.get("_probe_style","Speech"), c["in"], c["out"], c["text"])
    path.write_text(header, encoding="utf-8")


def safe_rect(width, height):
    # Half-open pixel coordinates. Reserve 16% total on the right for controls.
    need(width*16 == height*9, "Reels needs a 9:16 export")
    crop_top = (height - width*5//4)//2
    return [math.ceil(width*6/100), max(math.ceil(height*14/100),crop_top),
            width*84//100, min(height*65//100,height-crop_top)]


def graphics(work, cuts, profile, style):
    """Measure actual libass alpha, including line wrap and pills, on the output grid."""
    width, height, _ = PROFILES[profile]
    safe = safe_rect(width,height)
    layers, probes = [], []
    assets = workspace.HOME/"context/assets"
    if style["font_sha256"]:
        fonts = work/"fonts"
        fonts.mkdir(mode=0o700)
        path = assets/style["visual"]["font"]
        copy = fonts/("face"+path.suffix.lower())
        shutil.copyfile(path,copy)
        need(sha(copy)==style["font_sha256"], "brand font drift")
    if style["logo_sha256"]:
        data = (assets/style["visual"]["logo"]).read_bytes()
        need(hashlib.sha256(data).hexdigest()==style["logo_sha256"], "logo drift")
        with Image.open(io.BytesIO(data),formats=["PNG"]) as src:
            mark = src.convert("RGBA")
        mark.thumbnail((width//5,height//20))
        need(mark.getchannel("A").getbbox(), "empty brand logo")
        x = width//10 if style["visual"]["placement"]=="top-left" else width*4//5-mark.width
        y = height*16//100
        layer = Image.new("RGBA",(width,height))
        layer.paste(mark,(x,y))
        layer.save(work/"logo.png")
        layers.append(dict(kind="logo",box=[x,y,x+mark.width,y+mark.height]))
    for index, cut_item in enumerate(cuts):
        items = cut_item.get("captions",[])
        title = cut_item["overlay"]
        if not items and not title:
            continue
        # Never carry a caller-supplied ASS style or override through to the worker.
        clean = [{k:item[k] for k in ("in","out","text")} for item in items]
        captions(work/f"captions-{index}.ass",clean,style,title)
        labels = ([("Title",title)] if title else []) + [("Speech",item["text"]) for item in clean]
        for kind, text in labels:
            n = len(probes)
            probes.append({"in":n, "out":n+1, "text":text, "_probe_style":kind})
            layers.append(dict(kind="overlay" if kind=="Title" else "caption",cut=index))
    if probes:
        need(len(probes)<=205,"graphics budget exceeded")
        captions(work/"bounds.ass",probes,style)
        vf = "ass=bounds.ass:alpha=1" + (":fontsdir=fonts" if style["font_sha256"] else "")
        result = subprocess.run(["ffmpeg","-nostdin","-hide_banner","-nostats","-filter_threads","1",
            "-f","lavfi","-i",f"color=black@0:s={width}x{height}:r=1:d={len(probes)},format=rgba",
            "-vf",vf+",alphaextract,bbox=min_val=1","-threads","1","-f","null","-"],
            cwd=work,check=True,capture_output=True,timeout=45)
        boxes = re.findall(rb" x1:(\d+) x2:(\d+) y1:(\d+) y2:(\d+)",result.stderr)
        need(len(boxes)==len(probes),"missing safe-zone text measurement")
        for layer, coords in zip(layers[-len(probes):], boxes, strict=True):
            x1,x2,y1,y2 = map(int,coords)
            layer["box"] = [x1,y1,x2+1,y2+1]
            # Titles, captions and logos occupy disjoint vertical bands.
            if layer["kind"]=="overlay":
                need(y1>=height*22//100 and y2<height*38//100, "overlay outside safe band")
            else:
                need(y1>=height*38//100,"caption outside safe band")
    for layer in layers:
        left,top,right,bottom = layer["box"]
        need(safe[0]<=left<right<=safe[2] and safe[1]<=top<bottom<=safe[3],
             "graphic outside Reels safe zone. Shorten or split the text")
    return dict(safe_rect=safe, grid_4_5=[0,safe[1],width,height-safe[1]],
                right_reserved_pct=16, layers=layers, style_sha256=digest(style))


def audio_lengths(cuts):
    # Audio owns an exact 48-kHz sample clock. Snap only PICTURE boundaries to
    # nearest 30-fps frame; keep the last full fraction of approved speech.
    sizes = []
    frames = []
    elapsed = 0
    previous = 0
    for i, b in enumerate(cuts):
        samples = round((b["out"] - b["in"] + b.get("hold_last", 0)) * 48000)
        need(samples > 0, "empty sound edit")
        sizes.append(samples)
        elapsed += samples
        end = (elapsed + 1599) // 1600 if i == len(cuts) - 1 else (elapsed + 800) // 1600
        need(end > previous, "empty picture edit")
        frames.append(end - previous)
        previous = end
    return sizes, frames


def packet_integrity(path, total_frames):
    q = json.loads(
        run(
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "a:0",
            "-show_streams",
            "-show_packets",
            "-show_entries",
            "stream=codec_name,time_base,sample_rate,channels,start_pts,duration_ts:packet=pts,dts,duration:packet_side_data=side_data_type,skip_samples",
            "-of",
            "json",
            str(path),
        )
    )
    need(len(q["streams"]) == 1, "missing final sound track")
    s = q["streams"][0]
    packets = q["packets"]
    need(
        s.get("codec_name") == "aac"
        and s.get("time_base") == "1/48000"
        and s.get("channels") == 2
        and s.get("sample_rate") == "48000"
        and s.get("start_pts") == 0,
        "unexpected audio clock",
    )
    need(len(packets) >= 2, "empty final sound")
    last = None
    for i, p in enumerate(packets):
        pts = p.get("pts")
        n = p.get("duration")
        need(
            type(pts) is int and p.get("dts") == pts and type(n) is int and 0 < n <= 1024,
            "invalid AAC packet",
        )
        skips = sum(v.get("skip_samples", 0) for v in p.get("side_data_list", []))
        if i == 0:
            need(pts <= 0 and skips == -pts, "bad initial AAC priming")
        else:
            need(pts == last and not skips, "AAC packet gap/overlap or repeated priming")
        if i < len(packets) - 1:
            need(n == 1024, "interior AAC partial packet")
        last = pts + n
    need(last == s.get("duration_ts") == total_frames * 1600, "sound/picture sample lengths differ")
    return {
        "sample_rate": 48000,
        "channels": 2,
        "video_frames": total_frames,
        "presentation_samples": last,
        "packets": len(packets),
        "aac_encodes": 1,
        "internal_encoded_seams": 0,
    }


def cut(work, i, b, p, samples, frames, profile="review-720", pictures=()):
    width, height, crf = PROFILES[profile]
    d = b["out"] - b["in"]
    # Preserve the entire frame by default. Center crop requires the editor's specific approval.
    dims = f"{width}:{height}"
    fill = f"scale={dims}:force_original_aspect_ratio=increase,crop={dims}"
    layout = (f"scale={dims}:force_original_aspect_ratio=decrease,"
              f"pad={dims}:(ow-iw)/2:(oh-ih)/2:color=0x1B2016")
    if b.get("framing") == "center-crop":
        layout = fill
    if b.get("framing") == "food-detail":
        layout = "crop=trunc(iw*0.46/2)*2:trunc(ih*0.44/2)*2:(iw-ow)/2:ih-oh," + fill
    vf = layout + ",setsar=1,fps=30,format=yuv420p"
    if (work/"logo.png").is_file():
        vf += "[base];movie=logo.png:dec_threads=1[mark];[base][mark]overlay=0:0"
    if b["overlay"] or b.get("captions"):
        vf += f",ass=captions-{i}.ass"
        if (work/"fonts").is_dir():
            vf += ":fontsdir=fonts"
    hold = b.get("hold_last", 0)
    # The renderer may extend the final picture by less than a frame to contain
    # the exact approved audio slice. Never select an extra source image.
    vf += f",trim=duration={d},tpad=stop_mode=clone:stop_duration={hold + 0.1}"
    inputs = [
        "-ss",
        str(b["in"]),
        "-protocol_whitelist",
        "file",
        "-format_whitelist",
        "mov",
        "-i",
        p,
    ]
    video_inputs = list(inputs)
    if pictures:
        graph = [f"[0:v]{layout},setsar=1,fps=30,setpts=PTS-STARTPTS[v0]"]
        for n, (path, source_in, first, last) in enumerate(pictures, 1):
            video_inputs.extend(["-ss", str(source_in), "-protocol_whitelist", "file",
                                 "-format_whitelist", "mov", "-i", path])
            fit = (f"scale={dims}:force_original_aspect_ratio=decrease,"
                   f"pad={dims}:(ow-iw)/2:(oh-ih)/2:color=black")
            graph.append(f"[{n}:v]{fit},setsar=1,fps=30,setpts=PTS-STARTPTS+{first}/30/TB[p{n}]")
            graph.append(f"[v{n-1}][p{n}]overlay=enable='between(n,{first},{last-1})'[v{n}]")
        graph.append(f"[v{len(pictures)}]"+vf[len(layout)+1:]+"[picture]")
        filters = ["-filter_complex_threads", "1", "-filter_complex", ";".join(graph), "-map", "[picture]"]
    else:
        filters = ["-map", "0:v:0", "-vf", vf]
    ff(
        *video_inputs, *filters,
        "-an",
        "-frames:v",
        frames,
        "-c:v",
        "libx264",
        "-threads",
        "2",
        "-preset",
        "veryfast",
        "-crf",
        crf,
        f"s{i}.mp4",
        cwd=work,
    )
    raw = work / f"pcm-{i}.raw"
    if b["sound"] == "silent":
        with raw.open("wb") as f:
            f.truncate(samples * 4)
    else:
        ff(
            *inputs,
            "-map",
            "0:a:0",
            "-vn",
            "-af",
            f"aresample=48000:async=1:first_pts=0,atrim=end_sample={samples},asetpts=N/SR/TB",
            "-ac",
            "2",
            "-ar",
            "48000",
            "-c:a",
            "pcm_s16le",
            "-f",
            "s16le",
            raw,
            cwd=work,
        )
        actual = raw.stat().st_size
        need(actual <= samples * 4 and actual % 4 == 0, "invalid PCM slice")
        need(
            not b.get("speech") or actual == samples * 4,
            "incomplete spoken source: review audio selection",
        )
        # Real camera audio can end earlier than picture. Pad this missing tail
        # only when it was not declared speech, never repeated encoder priming.
        with raw.open("ab") as f:
            f.truncate(samples * 4)


# This is the exact renderer present at the last canonical pre-editorial module main.
LEGACY_WORKER = "654e6421927946065a49a4bf79abd06cd1993e22e6f00daaeb3f219f3809596f"
LEGACY_COMMIT = "45642366331fcb562cbc2721ae615fd76d238333"


def engine_stamp():
    return {"worker_sha256": sha(__file__), "editorial_sha256": sha(editorial.__file__)}


def historical_export(dest, expected_sha):
    """Owner-local, read-only recovery. No queue, rendering, delivery, catalog writes or approval."""
    dest = Path(dest)
    need(
        re.fullmatch(r"[0-9a-f]{64}", expected_sha) and dest.is_dir() and not dest.is_symlink(),
        "need private render folder and externally pinned MP4 SHA",
    )
    for name in (*FILES, "receipt.json"):
        f = dest / name
        need(f.is_file() and not f.is_symlink(), "missing or invalid historical artifact")
    r = read(dest / "receipt.json")
    plan = read(dest / "plan.json")
    sel = read(dest / "selection.json")
    need(
        isinstance(r, dict)
        and r.get("publication_authorized") is False
        and r.get("id") == dest.name,
        "invalid historical receipt",
    )
    need(
        isinstance(r.get("artifacts"), dict) and set(r["artifacts"]) == set(FILES),
        "incomplete historical inventory",
    )
    for name in FILES:
        need(sha(dest / name) == r["artifacts"][name], "historical artifact drift: " + name)
    need(
        r["artifacts"]["draft.mp4"] == expected_sha and inspect(dest / "draft.mp4") == r["media"],
        "historical MP4 does not match trusted SHA or metadata",
    )
    state = r["state"]
    need(
        state
        in (
            "private_draft_needs_critic",
            "synthetic_fixture_not_selected_by_owner",
            "internal_technical_proof_not_selected_by_owner",
        ),
        "unknown historical lane",
    )
    c = accept(
        plan,
        sel,
        proof=state == "internal_technical_proof_not_selected_by_owner",
        fixture_mode=state == "synthetic_fixture_not_selected_by_owner",
    )
    edl = {
        "platform": plan["platform"],
        "usage": plan["usage"],
        "template": c["template"],
        "story": c["story"],
        "cuts": c["cuts"],
        **{k:c[k] for k in ("audio_spine","picture_track") if k in c},
        **({"music_bed":plan["music_bed"]} if "music_bed" in plan else {}),
        "sources": plan["sources"],
        "revision": plan.get("revision", "initial"),
    }
    need(
        read(dest / "edit-list.json") == edl
        and r.get("source_sha256") == {a["id"]: a["sha256"] for a in plan["sources"]},
        "historical EDL or source inventory drift",
    )
    base = {"plan": plan, "selection": sel, "mode": state}
    if "scope_sha256" in r:
        base["scope_sha256"]=r["scope_sha256"]
    stamp = r.get("engine")
    if stamp is None:
        known = digest(dict(base, engine=LEGACY_WORKER)) == r["id"]
        version = LEGACY_COMMIT if known else None
    else:
        need(
            set(stamp) == {"worker_sha256", "editorial_sha256"}
            and all(
                isinstance(v, str) and re.fullmatch(r"[0-9a-f]{64}", v) for v in stamp.values()
            ),
            "invalid historical engine stamp",
        )
        need(
            digest(
                dict(
                    base, engine=stamp["worker_sha256"], editorial_engine=stamp["editorial_sha256"]
                )
            )
            == r["id"],
            "historical engine identity drift",
        )
        version = None
    return {
        "state": "verified_read_only_archive",
        "mp4_sha256": expected_sha,
        "original_lane": state,
        "engine": stamp,
        "known_pre_editorial_commit": version,
        "publication_authorized": False,
    }


def refuse_old_rerender(out, ref, plan, selection):
    for prior in out.glob("[0-9a-f]" * 64):
        if prior.name == ref or prior.is_symlink() or not prior.is_dir():
            continue
        pp, sp = prior / "plan.json", prior / "selection.json"
        if (
            all(p.is_file() and not p.is_symlink() for p in (pp, sp))
            and read(pp) == plan
            and read(sp) == selection
        ):
            raise ValueError(
                "identical job already rendered by another engine: pin the original verifier for history or prepare a new revision"
            )


FILES = ("draft.mp4", "contact.jpg", "edit-list.json", "plan.json", "selection.json")


def verify_cached(dest, ref, state, plan, selection, cutlist, source_sha):
    need(dest.is_dir() and not dest.is_symlink(), "invalid cache directory")
    for name in (*FILES, "receipt.json"):
        p = dest / name
        need(p.is_file() and not p.is_symlink(), "missing or invalid cached artifact: " + name)
    r = read(dest / "receipt.json")
    need(
        isinstance(r, dict)
        and r.get("id") == ref
        and r.get("state") == state
        and r.get("publication_authorized") is False,
        "cached identity, state or publication drift",
    )
    hashes = r.get("artifacts")
    need(isinstance(hashes, dict) and set(hashes) == set(FILES), "incomplete cached artifact set")
    for name in FILES:
        need(sha(dest / name) == hashes[name], "cached artifact drift: " + name)
    need(r.get("engine") == engine_stamp(), "cached engine drift")
    need(
        r.get("source_sha256") == source_sha
        and r.get("media") == inspect(dest / "draft.mp4")
        and r["media"]["sha256"] == hashes["draft.mp4"],
        "cached source/media drift",
    )
    need(
        r.get("audio_timeline")
        == packet_integrity(dest / "draft.mp4", sum(audio_lengths(cutlist["cuts"])[1])),
        "cached audio clock drift",
    )
    for name, obj in (
        ("plan.json", plan),
        ("selection.json", selection),
        ("edit-list.json", cutlist),
    ):
        need(read(dest / name) == obj, "cached request contents drift: " + name)
    need(
        r.get("evidence")
        == next(c["evidence_status"] for c in plan["concepts"] if c["id"] == selection["concept"]),
        "cached evidence drift",
    )


def scene_environment():
    # The process may be restarted after a host upgrade. Keep build and typeface
    # changes out of prior renders even when this Python source did not change.
    fonts = {}
    for face in ("DejaVu Sans", "DejaVu Sans:style=Bold"):
        path = run("fc-match", "-f", "%{file}", face).decode()
        fonts[face] = sha(path)
    return digest(dict(engine=engine_stamp(), brand=sha(brand.__file__), ffmpeg=run("ffmpeg", "-version").decode(),
                       fonts=fonts, pix_fmt="yuv420p", fps=30, pcm="s16le/48000/stereo"))


def scene(work, cache, scope, index, beat, source, samples, frames, phase, profile, pins, pictures=()):
    # The frame rounding error on entry can differ after an upstream trim.
    # Absolute position does not affect local cuts. Never cache AAC packets.
    identity = digest(dict(scope=scope, cut=beat, samples=samples, frames=frames, phase=phase))
    if pictures:
        identity = digest(dict(scene=identity,pictures=[(p.name,t,a,z) for p,t,a,z in pictures]))
    entry = cache / identity
    video, audio = work / f"s{index}.mp4", work / f"pcm-{index}.raw"

    def manifest(v, a):
        need(a.stat().st_size == samples * 4, "scene cache drift: PCM size")
        return dict(key=identity, samples=samples, frames=frames, phase=phase,
                    video_sha256=sha(v), pcm_sha256=sha(a))

    need(not entry.is_symlink(), "invalid scene cache")
    if entry.exists():
        need(entry.is_dir(), "invalid scene cache")
        for name in ("picture.mp4", "audio.raw", "manifest.json"):
            item = entry / name
            need(item.is_file() and not item.is_symlink(), "missing or unsafe scene artifact")
        record = read(entry / "manifest.json")
        if identity not in pins:
            # A crash can leave a complete cache entry without a committed job.
            # Regenerate from source and compare before pinning it for future use.
            cut(work, index, beat, source, samples, frames, profile, pictures)
            need(record == manifest(video, audio)
                 == manifest(entry / "picture.mp4", entry / "audio.raw"), "scene cache drift")
            return dict(record, reused=False)
        need(pins[identity] == digest(record), "scene cache drift: changed manifest")
        shutil.copyfile(entry / "picture.mp4", video)
        shutil.copyfile(entry / "audio.raw", audio)
        need(record == manifest(video, audio), "scene cache drift")
        return dict(record, reused=True)

    cut(work, index, beat, source, samples, frames, profile, pictures)
    record = manifest(video, audio)
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        stage = Path(tmp)
        shutil.copyfile(video, stage / "picture.mp4")
        shutil.copyfile(audio, stage / "audio.raw")
        save(stage / "manifest.json", record)
        stage.rename(entry)
    return dict(record, reused=False)


def render(plan, selection, root, out, proof=False, fixture_mode=False, *, cache_scope=None,
           check_live=None, finish_locked=False, scene_pins=None, committed_receipt=None):
    profile = plan.get("export_profile", "review-720")
    need(profile == "review-720" or (profile == "finish-1080" and finish_locked),
         "finish requires a dispatcher storyboard lock")
    need(workspace.LAB or (not proof and not fixture_mode and check_live and cache_scope), "private dispatch required")
    if "music_bed" in plan:
        from music_bed import licensed
        licensed(plan["music_bed"])
    assets = validate(plan, root, require_editorial=not (proof or fixture_mode))
    c = accept(plan, selection, proof, fixture_mode)
    out = Path(out)
    need(not out.is_symlink(), "unsafe render directory")
    out.mkdir(exist_ok=True, parents=True)
    state = (
        "internal_technical_proof_not_selected_by_owner"
        if proof
        else "synthetic_fixture_not_selected_by_owner"
        if fixture_mode
        else "private_draft_needs_critic"
    )
    binding = {} if workspace.LAB else {"scope_sha256":digest(dict(host=cache_scope, build=scene_environment()))}
    ref = digest(
        {
            **binding,
            "plan": plan,
            "selection": selection,
            "engine": sha(__file__),
            "editorial_engine": sha(editorial.__file__),
            "mode": state,
        }
    )
    # One log line when the render starts; the "rendered" or "cached" line
    # below closes it. The job id is the render ref, never a path.
    render_log = joblog.get_logger("desk.render")
    joblog.log_event(render_log, job_id=ref, decision="render", outcome="started")
    source_sha = {k: v[1]["sha256"] for k, v in assets.items()}
    cutlist = {
        "platform": plan["platform"],
        "usage": plan["usage"],
        "template": c["template"],
        "story": c["story"],
        "cuts": c["cuts"],
        **{k:c[k] for k in ("audio_spine","picture_track") if k in c},
        **({"music_bed":plan["music_bed"]} if "music_bed" in plan else {}),
        "sources": plan["sources"],
        "revision": plan.get("revision", "initial"),
    }
    with open(out / ".lock", "a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        dest = out / ref
        if dest.exists():
            if not workspace.LAB:
                need(committed_receipt and sha(dest/"receipt.json")==committed_receipt
                     and read(dest/"receipt.json").get("scope_sha256")==binding["scope_sha256"],
                     "uncommitted or foreign render cache")
            verify_cached(dest, ref, state, plan, selection, cutlist, source_sha)
            if check_live:
                check_live()
            joblog.log_event(render_log, job_id=ref, decision="render", outcome="cached")
            return dest
        need(not committed_receipt, "committed render missing")
        refuse_old_rerender(out, ref, plan, selection)
        with tempfile.TemporaryDirectory(dir=out) as tmp:
            w = Path(tmp)
            style = brand.active(plan.get("brand_kit_sha256"))
            layout = graphics(w, c["cuts"], profile, style)
            sizes, frames = audio_lengths(c["cuts"])
            scenes = []
            phase = 0
            if cache_scope is not None:
                cache = out / ".scenes"
                need(not cache.is_symlink(), "unsafe scene cache")
                cache.mkdir(mode=0o700, exist_ok=True)
                need(cache.stat().st_uid == os.getuid() and not cache.stat().st_mode & 0o077,
                     "owner-only scene cache required")
                scope = digest(dict(host=cache_scope, lane=state, sources=plan["sources"],
                                    usage=plan["usage"], platform=plan["platform"],
                                    intent=plan.get("intent"), profile=profile, build=scene_environment()))
            with (w / "sound.raw").open("wb") as combined:
                for i, b in enumerate(c["cuts"]):
                    source = assets[b["asset"]][0]
                    pictures = []
                    if "audio_spine" in c:
                        first = sum(frames[:i])
                        for shot in c.get("picture_track", []):
                            offset = shot.get("offset_frames", 0)
                            start = shot["start_frame"] + offset
                            a, z = max(first,start), min(first+frames[i],shot["end_frame"]+offset)
                            if a < z:
                                pictures.append((assets[shot["asset"]][0],shot["source_in"]+(a-start)/30,
                                                 a-first,z-first))
                    if cache_scope is None:
                        cut(w,i,b,source,sizes[i],frames[i],profile,pictures)
                    else:
                        scenes.append(scene(w, cache, scope, i, b, source, sizes[i], frames[i], phase, profile, scene_pins or {}, pictures))
                        phase += sizes[i] - frames[i] * 1600
                    with (w / f"pcm-{i}.raw").open("rb") as segment:
                        shutil.copyfileobj(segment, combined)
                combined.truncate(sum(frames) * 1600 * 4)
            if "audio_spine" in c:
                ff("-ss",c["cuts"][0]["in"],"-protocol_whitelist","file","-format_whitelist","mov",
                   "-i",assets[c["audio_spine"]][0],"-map","0:a:0","-af",
                   f"aresample=48000:async=1:first_pts=0,atrim=end_sample={sum(sizes)}",
                   "-ac","2","-f","s16le",w/"sound.raw")
                need((w/"sound.raw").stat().st_size == sum(sizes)*4, "incomplete continuous audio spine")
                with (w/"sound.raw").open("ab") as pcm:
                    pcm.truncate(sum(frames)*6400)
            if "music_bed" in plan:
                from music_bed import mix
                mix(w,plan["music_bed"],c["cuts"],sum(frames))
            (w / "list.txt").write_text(
                "".join(f"file s{i}.mp4\nduration {n / 30:.9f}\n" for i, n in enumerate(frames))
            )
            ff(
                "-f",
                "concat",
                "-safe",
                "1",
                "-i",
                "list.txt",
                "-f",
                "s16le",
                "-ar",
                "48000",
                "-ac",
                "2",
                "-i",
                "sound.raw",
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-video_track_timescale",
                "90000",
                "-movie_timescale",
                "48000",
                "-movflags",
                "+faststart",
                "draft.mp4",
                cwd=w,
            )
            audio_timeline = packet_integrity(w / "draft.mp4", sum(frames))
            if "music_bed" in plan:
                from export_evidence import mix_meter
                mix_meter(w/"draft.mp4")
            info = inspect(w / "draft.mp4")
            timing = [0]
            elapsed = 0
            for b in c["cuts"]:
                elapsed += b["out"] - b["in"] + b.get("hold_last", 0)
                timing.extend([max(0, elapsed - 0.09), elapsed + 0.09])
            need(
                abs(info["duration"] - elapsed) < 0.4
                and (info["width"], info["height"]) == PROFILES[profile][:2]
                and info["audio"],
                "bad export",
            )
            stamps = [
                float(x.split(",")[0])
                for x in run(
                    "ffprobe",
                    "-v",
                    "error",
                    "-select_streams",
                    "v:0",
                    "-show_entries",
                    "frame=best_effort_timestamp_time",
                    "-of",
                    "csv=p=0",
                    str(w / "draft.mp4"),
                )
                .decode()
                .splitlines()
                if x and x[0].isdigit()
            ]
            need(bool(stamps), "no decoded frames")
            need(
                len(stamps) == audio_timeline["video_frames"],
                "picture count differs from audio clock",
            )
            final_frame = len(stamps) - 1
            times = sorted({round(x, 2) for x in timing if x < elapsed - 0.035} | {stamps[-1]})
            frames = []
            for n, x in enumerate(times):
                if n == len(times) - 1:
                    ff(
                        "-i",
                        "draft.mp4",
                        "-frames:v",
                        "1",
                        "-vf",
                        f"select=eq(n\\,{final_frame}),scale=360:640",
                        "-threads",
                        "1",
                        f"f{n}.jpg",
                        cwd=w,
                    )
                else:
                    ff(
                        "-ss",
                        x,
                        "-i",
                        "draft.mp4",
                        "-frames:v",
                        "1",
                        "-vf",
                        "scale=360:640",
                        "-threads",
                        "1",
                        f"f{n}.jpg",
                        cwd=w,
                    )
                frames.append(Image.open(w / f"f{n}.jpg").convert("RGB"))
            cols = min(3, len(frames))
            sheet = Image.new(
                "RGB", (360 * cols, 668 * ((len(frames) + cols - 1) // cols)), "#19201b"
            )
            draw = ImageDraw.Draw(sheet)
            for n, im in enumerate(frames):
                x = (n % cols) * 360
                y = (n // cols) * 668
                sheet.paste(im, (x, y))
                draw.text((x + 8, y + 645), f"{times[n]:.2f} s", fill="white")
            sheet.save(w / "contact.jpg")
            for file in [
                *w.glob("s*.mp4"),
                *w.glob("pcm-*.raw"),
                w / "sound.raw",
                *w.glob("bounds.ass"),
                *w.glob("logo.png"),
                *w.glob("captions-*.ass"),
                *w.glob("f*.jpg"),
                w / "list.txt",
            ]:
                file.unlink()
            if (w/"fonts").exists():
                shutil.rmtree(w/"fonts")
            save(w / "plan.json", plan)
            save(w / "selection.json", selection)
            save(w / "edit-list.json", cutlist)
            save(
                w / "receipt.json",
                {
                    **binding,
                    "state": state,
                    "id": ref,
                    "engine": engine_stamp(),
                    "source_sha256": source_sha,
                    "audio_timeline": audio_timeline,
                    "graphics": layout,
                    "export_profile": profile,
                    **({"scenes": scenes} if scenes else {}),
                    "media": info,
                    "evidence": c["evidence_status"],
                    "frames_sec": times,
                    "last_decoded_frame": final_frame,
                    "frame_command": "ffmpeg -ss TIME -i draft.mp4 -frames:v 1 -vf scale=360:640 frame.jpg",
                    "artifacts": {n: sha(w / n) for n in FILES},
                    "publication_authorized": False,
                },
            )
            if check_live:
                check_live()
            w.rename(dest)
            joblog.log_event(render_log, job_id=ref, decision="render", outcome="rendered")
            return dest


def main():
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    s = p.add_subparsers(dest="op", required=True)
    inv = s.add_parser("inspect")
    inv.add_argument("root")
    inv.add_argument("files", nargs="+")
    archive = s.add_parser("verify-history")
    archive.add_argument("render_dir")
    archive.add_argument("trusted_mp4_sha256")
    route = s.add_parser("screen")
    route.add_argument("plan")
    route.add_argument("root")
    for op in ["concepts", "render", "internal-proof", "fixture-render"]:
        q = s.add_parser(op)
        q.add_argument("plan")
        q.add_argument("root")
        if op in ("render", "internal-proof", "fixture-render"):
            q.add_argument("selection")
            q.add_argument("private_out")
    q = s.add_parser("dashboard-status")
    q.add_argument("private_out")
    a = p.parse_args()
    need(workspace.LAB, "private operations require dispatch.py")
    if a.op == "render":
        raise ValueError(
            "unrouted private render disabled; use dispatch.py select with a verified host route and event"
        )
    if a.op == "inspect":
        print(json.dumps({f: inspect(bounded(a.root, f)) for f in a.files}, indent=2))
    elif a.op == "verify-history":
        print(json.dumps(historical_export(a.render_dir, a.trusted_mp4_sha256)))
    elif a.op == "dashboard-status":
        # Deliberately only counts. This command does not publish anything.
        print(
            json.dumps(
                {
                    "schema": 1,
                    "drafts_awaiting_review": len(
                        list(Path(a.private_out).glob("[0-9a-f]" * 64 + "/receipt.json"))
                    ),
                }
            )
        )
    elif a.op == "screen":
        plan = read(a.plan)
        print(
            json.dumps(
                {
                    "state": "screen_only_not_selected",
                    "recipes": editorial.screen(plan, media(plan, a.root)),
                },
                indent=2,
            )
        )
    elif a.op == "concepts":
        plan = read(a.plan)
        validate(plan, a.root)
        print(
            json.dumps(
                {
                    "state": "unrouted_local_inspection_only",
                    "plan_sha256": digest(plan),
                    "choices": choices(plan),
                    "publication_authorized": False,
                },
                indent=2,
            )
        )
    else:
        print(
            render(
                read(a.plan),
                read(a.selection),
                a.root,
                a.private_out,
                proof=a.op == "internal-proof",
                fixture_mode=a.op == "fixture-render",
            )
        )


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, StopIteration, OSError, subprocess.SubprocessError) as e:
        joblog.log_event(
            joblog.get_logger("desk.render"),
            job_id="desk-cut-cli",
            decision="cli",
            outcome="error",
            level="error",
        )
        sys.exit(f"HELD: {e}")
