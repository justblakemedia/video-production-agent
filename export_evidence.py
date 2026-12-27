"""Bounded diagnostics for a verified current export. No verdict or release authority."""
import math
import re
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw
import cut_engine as w


def timeline(cuts, limit):
    sizes, counts = w.audio_lengths(cuts)
    total = sum(counts)
    w.need(0 < total <= 2700 and len(cuts) <= 25, "export outside review budget")
    captions = w.caption_windows(cuts, limit)
    edges = {0, total}
    planned = {"freeze": [], "silence": [], "black": []}
    frame = samples = 0
    for cut, count, size in zip(cuts, counts, sizes, strict=True):
        if cut.get("hold_last"):
            # trim runs at 30 fps before tpad clones the last source frame.
            start = frame + math.ceil(round((cut["out"]-cut["in"])*1_000_000)*30/1_000_000)
            if start < frame+count:
                edges.add(start)
                planned["freeze"].append((start/30, (frame+count)/30))
        if cut["sound"] == "silent":
            spans = planned["silence"]
            if spans and spans[-1][1] == samples/48000:
                spans[-1] = (spans[-1][0], (samples+size)/48000)
            else:
                spans.append((samples/48000, (samples+size)/48000))
        samples += size
        frame += count
        edges.add(frame)
    # Keep every cut and hold even when a dense caption track exceeds the image budget.
    frames = {f for edge in edges for f in (edge-1, edge) if 0 <= f < total}
    for cue in captions:
        a,b = cue["start_frame"],cue["end_frame_exclusive"]
        more = {f for f in (a-1,a,b-1,b) if 0 <= f < total}
        if len(frames | more) <= 120:
            frames.update(more)
    return sorted(frames), total, captions, planned


def diagnostics(log, total, planned):
    def measure(pattern):
        hits = re.findall(pattern,log)
        w.need(hits, "audio metering unavailable")
        value = float(hits[-1])
        return value if math.isfinite(value) else None

    peak = measure(r"Peak:\s+([-+\d.inf]+) dBFS")
    integrated = measure(r"I:\s+([-+\d.inf]+) LUFS")
    intervals = []
    for kind in ("black","freeze","silence"):
        starts = re.findall(kind+r"_start[:=]\s*([\d.e+-]+)",log)
        ends = re.findall(kind+r"_end[:=]\s*([\d.e+-]+)",log)
        if kind == "freeze" and len(starts)==len(ends)+1:
            ends.append(str(total/30))
        w.need(len(starts)==len(ends), "incomplete detector output")
        for a,b in zip(starts,ends,strict=True):
            start,end = float(a),float(b)
            expected = any(left-.07 <= start and end <= right+.07 for left,right in planned[kind])
            intervals.append(dict(kind=kind,start_ms=round(start*1000),end_ms=round(end*1000),
                                  planned=expected))
    return dict(intervals=intervals,true_peak_dbtp=peak,integrated_lufs=integrated if peak is not None else None)


def scan(mp4, frames, total, planned, sheet):
    width,height = 144,256
    selector = "+".join(f"eq(n\\,{n})" for n in frames)
    vf = ("blackdetect=d=0.25:pic_th=0.98,freezedetect=n=-50dB:d=0.5,"
          f"select={selector},scale={width}:{height}")
    af = "silencedetect=n=-45dB:d=0.5,ebur128=peak=true:framelog=verbose"
    try:
        p = subprocess.run(["ffmpeg","-nostdin","-hide_banner","-v","info","-nostats","-xerror",
            "-protocol_whitelist","file","-format_whitelist","mov","-i",str(mp4),
            "-map","0:v:0","-vf",vf,"-threads","1","-fps_mode","passthrough","-pix_fmt","rgb24",
            "-f","rawvideo","pipe:1","-map","0:a:0","-af",af,"-f","null","-"],
            check=True,capture_output=True,timeout=120)
    except (OSError,subprocess.SubprocessError) as err:
        raise ValueError("export inspection failed") from err
    stride=width*height*3
    w.need(len(p.stdout)==stride*len(frames),"incomplete decoded proof")
    image=Image.new("RGB",(width*4,(height+22)*math.ceil(len(frames)/4)),"#101820")
    draw=ImageDraw.Draw(image)
    for index,n in enumerate(frames):
        x,y=(index%4)*width,(index//4)*(height+22)
        image.paste(Image.frombytes("RGB",(width,height),p.stdout[index*stride:(index+1)*stride]),(x,y))
        draw.text((x+4,y+height+3),f"F{n}  {n/30:.3f}s",fill="white")
    image.save(sheet,quality=92)
    return diagnostics(p.stderr.decode(errors="replace"),total,planned)


def build(private, folder, row, plan, recheck):
    mp4=folder/"draft.mp4"
    pin=row["render_sha256"]
    w.historical_export(folder,pin)
    w.need(w.read(folder/"plan.json")==plan,"review plan changed")
    cuts=w.read(folder/"edit-list.json")["cuts"]
    frames,total,captions,planned=timeline(cuts,plan.get("caption_max_cps",20))
    receipt=w.read(folder/"receipt.json")
    w.need(total==receipt["audio_timeline"]["video_frames"],"export clock mismatch")
    root=private/"review-evidence"
    w.need(not root.is_symlink(),"unsafe evidence directory")
    root.mkdir(exist_ok=True,mode=0o700)
    with tempfile.TemporaryDirectory(dir=root) as name:
        stage=Path(name)
        profile = plan.get("export_profile","review-720")
        width,height,_ = w.PROFILES[profile]
        w.need((receipt["media"]["width"],receipt["media"]["height"]) == (width,height),
               "unexpected export dimensions")
        with tempfile.TemporaryDirectory(dir=stage) as probe:
            layout = w.graphics(Path(probe),cuts,profile,w.brand.active(plan.get("brand_kit_sha256")))
        w.need(layout == receipt.get("graphics"),"safe-zone or brand evidence drift")
        sheet=stage/"proof.jpg"
        stats=scan(mp4,frames,total,planned,sheet)
        report=dict(schema=1,state="needs_human_review",publication_authorized=False,
                    render_sha256=pin,receipt_sha256=row["render_receipt_sha256"],
                    version=row["version"],frames=frames,total_frames=total,fps=30,
                    graphics=layout,captions=captions,sheet_sha256=w.sha(sheet),**stats)
        report["evidence_id"]=w.digest(report)
        w.save(stage/"report.json",report)
        target=root/report["evidence_id"]
        recheck()
        w.need(w.sha(mp4)==pin and w.sha(folder/"receipt.json")==row["render_receipt_sha256"],
               "export changed during inspection")
        if target.exists() or target.is_symlink():
            w.need(target.is_dir() and not target.is_symlink() and
                   all(not (target/f).is_symlink() and (target/f).is_file()
                       and w.sha(target/f)==w.sha(stage/f) for f in ("proof.jpg","report.json")),
                   "evidence drift")
        else:
            stage.rename(target)
        return report


def mix_meter(path):
    """Meter the encoded AAC, including codec overshoot."""
    proc = subprocess.run(["ffmpeg","-nostdin","-hide_banner","-i",str(path),"-vn","-af",
                           "ebur128=peak=true","-f","null","-"],capture_output=True,check=True,timeout=120)
    log = proc.stderr.decode(errors="replace").rsplit("Summary:",1)[-1]
    result = diagnostics(log,0,dict(black=[],freeze=[],silence=[]))
    w.need(result["integrated_lufs"] is not None and -18 <= result["integrated_lufs"] <= -14
           and result["true_peak_dbtp"] <= -1, "licensed mix outside delivery loudness limits")
    return result
