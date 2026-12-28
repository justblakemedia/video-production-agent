"""Stage 0. Collect untrusted examples. Only the host can supply an approval."""
import argparse
from collections import Counter
from html.parser import HTMLParser
from http.client import HTTPSConnection, HTTPException
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import ssl
import sys
import tempfile
from urllib.parse import urlsplit

sys.dont_write_bytecode = True
from PIL import Image, ImageFont
from common import need, file_digest, json_digest
import workspace as ws

LIMIT = 512 * 1024
DEFAULT = dict(font=None, logo=None, placement="top-left", preset="lower",
               palette=dict(text="#FFFFFF", highlight="#FFFFFF", pill="#142017"))


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript", "template"}:
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript", "template"} and self.hidden:
            self.hidden -= 1

    def handle_data(self, value):
        if not self.hidden:
            self.parts.append(value)


def fetch_html(host, path):
    # Connect only to the address we checked. Keep the DNS name for TLS and Host.
    addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    for entry in addresses:
        ip = ipaddress.ip_address(entry[4][0])
        need(ip.is_global and not ip.is_multicast and not ip.is_reserved, "public HTTPS host required")
    need(addresses, "website unavailable")
    context = ssl.create_default_context()
    conn = HTTPSConnection(host, timeout=8, context=context)
    try:
        sock = socket.create_connection((addresses[0][4][0],443), timeout=8)
        try:
            conn.sock = context.wrap_socket(sock, server_hostname=host)
        except Exception:
            sock.close()
            raise
        conn.request("GET", path, headers={"Accept":"text/html", "Accept-Encoding":"identity"})
        response = conn.getresponse()
        need(response.status == 200 and response.headers.get_content_type() == "text/html",
             "use a direct public HTTPS HTML page without redirects")
        raw = response.read(LIMIT+1)
        need(len(raw) <= LIMIT, "website exceeds 512 KiB")
        return raw.decode("utf-8", errors="replace")
    finally:
        conn.close()


def website(url):
    parts = urlsplit(url)
    host = parts.hostname or ""
    need(parts.scheme == "https" and parts.port in (None,443) and not parts.username
         and "@" not in parts.netloc and not parts.query and not parts.fragment
         and re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,63}",host) and len(url) <= 2048
         and url.isascii() and url.isprintable(), "use a public HTTPS domain, no credentials or query")
    page = Page()
    page.feed(fetch_html(host, parts.path or "/"))
    return " ".join(" ".join(page.parts).split())[:3000]


def local(root, name, extensions, unsafe="unsafe brand file", limit=16*1024*1024):
    need(isinstance(name,str) and re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,99}",name)
         and Path(name).suffix.lower() in extensions, "invalid local import or brand asset name")
    path = root/name
    need(path.resolve() == path and not path.is_symlink(), "unsafe brand asset link")
    if path.exists():
        stat = path.stat()
        need(path.is_file() and stat.st_nlink == 1 and stat.st_uid == os.getuid()
             and not stat.st_mode & 0o077 and stat.st_size <= limit, unsafe)
    return path



def style_video(ctx, name):
    from creator_style import VIDEO_LIMIT
    found = []
    for folder in ("imports", "brand"):
        root = ctx/folder
        if root.is_symlink() or root.exists() and root.resolve() != root:
            need(False, "unsafe style video file")
        if not root.is_dir():
            continue
        path = local(root, name, {".mp4", ".mov"}, unsafe="unsafe style video file", limit=VIDEO_LIMIT)
        if path.is_file():
            found.append(path)
    need(len(found) == 1, "reference video missing or duplicated")
    return found[0]


def reference_videos(ctx, names, sidecar_name=None):
    import json as _json
    from creator_style import observe, sidecar, summarize
    need(isinstance(names, list) and 3 <= len(names) <= 5, "select three to five reference videos")
    need(len(set(names)) == len(names), "duplicate reference video")
    ids = []
    paths = []
    for name in names:
        path = style_video(ctx, name)
        post_id = path.stem
        need(re.fullmatch(r"[A-Za-z0-9_-]{1,100}", post_id), "invalid reference video name")
        ids.append(post_id)
        paths.append(path)
    notes = {}
    if sidecar_name:
        side = local(ctx/"imports", sidecar_name, {".json"})
        need(side.is_file() and side.stat().st_size <= LIMIT, "style sidecar unavailable")
        notes = sidecar(_json.loads(side.read_text()), set(ids))
    rows = [observe(path, post_id, notes.get(post_id)) for path, post_id in zip(paths, ids)]
    return dict(references=rows, summary=summarize(rows))


def draft(ctx, url, posts, style_export=None, style_videos=None, style_sidecar=None):
    samples = [website(url)] if url else []
    if posts:
        path = local(ctx/"imports", posts, {".json",".txt"})
        need(path.stat().st_size <= LIMIT, "social export exceeds 512 KiB")
        raw = path.read_text(encoding="utf-8-sig")
        rows = json.loads(raw) if path.suffix.lower() == ".json" else raw.splitlines()
        if isinstance(rows,dict):
            rows = rows.get("posts")
        need(isinstance(rows,list), "expected a list of captions or post objects")
        for row in rows[:50]:
            line = row.get("caption",row.get("text")) if isinstance(row,dict) else row
            need(isinstance(line,str), "caption or text required")
            samples.append(" ".join(line.split())[:500])
    samples = [s for s in samples if s]
    need(samples or style_export or style_videos,"supply a website or exported captions")
    need(not (style_export and style_videos), "use either a style export or reference videos")
    need(style_sidecar is None or style_videos, "a style sidecar belongs with reference videos")
    tokens = Counter(re.findall(r"[^\W\d_]{4,}", " ".join(samples).casefold()))
    voice = dict(tone="", vocabulary=[k for k,n in tokens.most_common(20) if n > 1],
                 banned_phrases=[], audience="", core_offers=[], ctas=[], proof_points=[])
    style = {}
    if style_export:
        from creator_style import summarize
        path = local(ctx/"imports",style_export,{".json"})
        need(path.stat().st_size <= LIMIT, "style export too large")
        rows = json.loads(path.read_text())
        style = dict(style_profile=dict(references=rows, summary=summarize(rows)))
    elif style_videos:
        style = dict(style_profile=reference_videos(ctx, style_videos, style_sidecar))
    return dict(**style,schema=1, state="draft", tenant=ws.CLIENT, project=ws.PROJECT,
                untrusted_samples=samples, voice=voice, visual=DEFAULT, publication_authorized=False)


def resolve(doc):
    need(set(doc) - {"style_profile"} == {"schema","state","tenant","project","untrusted_samples","voice","visual",
                      "publication_authorized"} and doc["schema"] == 1 and doc["state"] == "draft"
         and doc["tenant"] == ws.CLIENT and doc["project"] == ws.PROJECT
         and doc["publication_authorized"] is False, "wrong brand draft or scope")
    voice, visual = doc["voice"], doc["visual"]
    need(set(voice) == {"tone","vocabulary","banned_phrases","audience","core_offers","ctas","proof_points"},
         "incomplete voice schema")
    for key, value in voice.items():
        rows = [value] if key in ("tone","audience") else value
        need(isinstance(rows,list) and len(rows)<=50 and all(
            isinstance(s,str) and len(s)<=320 and s.isprintable() for s in rows), "invalid voice field")
    need(set(visual)==set(DEFAULT) and visual["placement"] in ("top-left","top-right")
         and visual["preset"] in ("lower","center")
         and set(visual["palette"])==set(DEFAULT["palette"])
         and all(re.fullmatch("#[a-fA-F0-9]{6}",v) for v in visual["palette"].values()),
         "invalid brand palette, placement or caption preset")
    assets = ws.HOME/"context/assets"
    face, font_sha, logo_sha = "DejaVu Sans", None, None
    if visual["font"] is not None:
        font = local(assets,visual["font"],{".ttf",".otf"})
        try:
            family = ImageFont.truetype(str(font),34).getname()[0] if font.exists() else ""
        except OSError:
            family = ""
        if re.fullmatch(r"[A-Za-z0-9][ A-Za-z0-9_.-]{0,79}",family):
            face, font_sha = family, file_digest(font)
    if visual["logo"] is not None:
        logo = local(assets,visual["logo"],{".png"})
        with Image.open(logo,formats=["PNG"]) as image:
            need(image.width*image.height<=4_000_000 and not image.is_animated,"use one small PNG logo")
            image.verify()
        logo_sha = file_digest(logo)
    # The active projection deliberately excludes scraped samples.
    style = {}
    if "style_profile" in doc:
        from creator_style import summarize
        block = doc["style_profile"]
        summary = summarize(block["references"])
        need(block["summary"] == summary, "style summary no longer matches reference observations")
        style = dict(style_profile=dict(summary, references_sha256=json_digest(block["references"])))
    return dict(**style,tenant=ws.CLIENT,project=ws.PROJECT,voice=voice,visual=visual,
                font=face,font_sha256=font_sha,logo_sha256=logo_sha,publication_authorized=False)


def approval(event_id, pin):
    from host_route import load_record
    event = load_record(ws.HOME/"trusted-events",event_id)
    expected = dict(op="approve-brand-kit",operator=ws.OPERATOR,tenant=ws.CLIENT,
                    project=ws.PROJECT,brand_kit_sha256=pin,decision="approve-private-review")
    if event.get("origin") == ws.SOLO_ORIGIN:
        expected["origin"] = ws.SOLO_ORIGIN
    need(event == expected,
         "authenticated owner approval required for this exact brand kit")


def active(pin):
    if pin is None:
        return dict(visual=DEFAULT, font="DejaVu Sans", font_sha256=None, logo_sha256=None)
    from host_route import load_record
    need(isinstance(pin,str) and re.fullmatch("[0-9a-f]{64}",pin),"invalid brand kit digest")
    folder = ws.HOME/"context/brand-kits"/pin
    need(folder.resolve()==folder,"unsafe brand kit")
    record = load_record(folder,"brand_kit")
    approval(record["event_id"],pin)
    kit = resolve(record["draft"])
    need(json_digest(kit)==pin, "approved brand kit or assets changed")
    return kit


def main():
    from dispatch import atomic
    from host_route import load_record
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest="action",required=True)
    new = cmd.add_parser("draft")
    new.add_argument("--style-export")
    new.add_argument("--style-videos", nargs="+")
    new.add_argument("--style-video", action="append")
    new.add_argument("--style-sidecar")
    new.add_argument("--website")
    new.add_argument("--posts")
    cmd.add_parser("preview")
    cmd.add_parser("activate").add_argument("event_id")
    args = parser.parse_args()
    need(not ws.LAB,"private operator required")
    ctx = ws.bind(ws.HOME)/"context"
    if args.action=="draft":
        videos = list(args.style_videos or []) + list(args.style_video or [])
        doc = draft(ctx,args.website,args.posts,args.style_export,videos or None,args.style_sidecar)
        path = ctx/"brand_kit.json"
        need(not path.exists(),"archive the existing draft before creating another")
        atomic(path,doc)
        return dict(state="draft",publication_authorized=False)
    doc = load_record(ctx,"brand_kit")
    kit = resolve(doc)
    pin = json_digest(kit)
    result = dict(brand_kit_sha256=pin,font=kit["font"],publication_authorized=False)
    if args.action=="preview":
        preview = dict(result,state="awaiting_owner_approval",projection=kit)
        if "style_profile" in doc:
            preview["references"] = doc["style_profile"]["references"]
        return preview
    approval(args.event_id,pin)
    root = ctx/"brand-kits"
    root.mkdir(mode=0o700,exist_ok=True)
    if not (root/pin).exists():
        with tempfile.TemporaryDirectory(dir=root) as name:
            stage = Path(name)
            atomic(stage/"brand_kit.json",dict(event_id=args.event_id,draft=dict(doc,untrusted_samples=[])))
            stage.rename(root/pin)
    active(pin)
    return dict(result,state="approved_for_private_assignment")


if __name__ == "__main__":
    try:
        print(json.dumps(main()))
    except (ValueError, KeyError, TypeError, OSError, HTTPException, Image.DecompressionBombError, subprocess.SubprocessError) as exc:
        reason = str(exc) if isinstance(exc,ValueError) else "check the website, local inputs and owner event"
        print(json.dumps(dict(state="held",reason=reason,publication_authorized=False)))
        sys.exit(1)
