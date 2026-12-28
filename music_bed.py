"""Operator-supplied, digest-pinned local music for private review."""
import re
import time
import workspace
from common import need, file_digest, json_digest
from brand_bootstrap import local
import json


def licensed(pin):
    need(isinstance(pin, dict) and set(pin) == {"id","manifest_sha256"}, "invalid music pin")
    name = pin["id"]
    need(isinstance(name,str) and re.fullmatch("[a-z0-9_-]{1,63}",name), "invalid bed id")
    folder = workspace.HOME/"context/music"
    try:
        doc = json.loads(local(folder,name+".json",{".json"},"unsafe music file").read_text())
    except FileNotFoundError:
        raise ValueError("music manifest unavailable") from None
    need(json_digest(doc) == pin["manifest_sha256"] and doc["tenant"] == workspace.CLIENT
         and doc["project"] == workspace.PROJECT and doc["private_review"] is True
         and all(isinstance(doc[k],str) and doc[k].strip() for k in ("source","license"))
         and type(doc["expires"]) is int and doc["expires"] > time.time(), "music license unavailable")
    track = local(folder,doc["file"],{".wav",".mp3",".m4a"},"unsafe music file")
    need(file_digest(track) == doc["sha256"], "licensed music bytes changed")
    return track


def mix(work,pin,cuts,frames):
    from cut_engine import ff, audio_lengths
    source = licensed(pin)
    duration = frames/30
    # Envelope follows reviewed speech intervals with 150 ms ramps.
    cursor = 0
    envelope = "0"
    for cut, samples in zip(cuts,audio_lengths(cuts)[0]):
        a, z = cursor/48000, (cursor+samples)/48000
        if cut.get("speech"):
            envelope = f"max({envelope},clip(min((t-{a}+.15)/.15,({z}+.15-t)/.15),0,1))"
        cursor += samples
    graph = (f"[1:a]aresample=48000,atrim=duration={duration},asetpts=PTS-STARTPTS,"
             f"volume='if(isnan(t),0,0.32*pow(0.1,{envelope}))':eval=frame,"
             f"afade=d=0.2,afade=t=out:st={max(0,duration-.3)}:d=0.3[bed];"
             f"[0:a][bed]amix=inputs=2:duration=first:normalize=0,"
             f"loudnorm=I=-16:TP=-2:LRA=7,aresample=48000,apad,atrim=end_sample={frames*1600}")
    ff("-f","s16le","-ar",48000,"-ac",2,"-i",work/"sound.raw","-stream_loop",-1,
       "-protocol_whitelist","file","-format_whitelist",{"m4a":"mov","mp3":"mp3","wav":"wav"}[source.suffix.lower()[1:]],
       "-i",source,"-filter_complex",graph,"-ac",2,"-f","s16le",work/"mixed.raw")
    (work/"mixed.raw").replace(work/"sound.raw")
    licensed(pin)
