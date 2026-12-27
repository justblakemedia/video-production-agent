"""Single-job owner review on a private computer. No public listener or selection authority."""
import workspace

import argparse
import copy
import fcntl
import hashlib
import http.server
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import parse_qs

import dispatch as d

import cut_engine as w
import review_state as review
import trim_candidate

HERE = Path(__file__).resolve().parent
MODE = 'internal-proof'
CLIENT = workspace.CLIENT

def initialize(root, job, title, plan, sources):
    """Operator only, after verifying the current scope and review grant independently."""
    workspace.bind(root, lab_only=True)
    w.key(job)
    w.need(plan['client'] == CLIENT and plan['usage'] == 'review' and plan['intent'] == 'organic'
           and plan['editorial_version'] == 2 and not plan.get('fixture')
           and plan.get('export_profile', 'review-720') == 'review-720', 'review scope required')
    root.mkdir(mode=0o700)
    private = root/'jobs'/job
    # parents=True applies mode only to the leaf. The dispatcher checks the job itself.
    for folder in [root/'jobs', private, private/'sources', private/'plans', root/'catalog', root/'trusted-events']:
        folder.mkdir(mode=0o700)
    for item in plan['sources']:
        path = w.bounded(sources, item['file'])
        w.need(item['file'] == path.name and item['private_edit'] is True
               and item['allowed_uses'] == ['review'] and item['rights_reference'].strip()
               and w.sha(path) == item['sha256'], 'review source required')
        with path.open('rb') as src, (private/'sources'/path.name).open('xb') as dst:
            os.fchmod(dst.fileno(), 0o600)
            shutil.copyfileobj(src, dst)
    d.atomic(root/'base.json', plan)
    d.atomic(root/'catalog'/f'{job}.json', dict(mode=MODE, client_id=CLIENT, versions={}))
    d.atomic(root/'queue.json', [])
    d.atomic(root/'grant.json', dict(work=job, title=title, base=w.digest(plan),
            scope=secrets.token_hex(16), expires=int(time.time())+86400, engine=w.engine_stamp()))


def tail_options(plan,concept,mode):
    result = {}
    for i, cut in enumerate(concept['cuts']):
        for obs in plan['observations']:
            ms = round(1000*(cut['out']-obs['out']))
            if not 100 <= ms <= 1500:
                continue
            fields = dict(cut_index=i, asset=cut['asset'], source_in_ms=round(1000*cut['in']),
                          source_out_ms=round(1000*cut['out']), trim_tail_ms=ms,
                          retained_observation=obs['id'])
            try:
                trim_candidate.protect_trim(plan, mode, copy.deepcopy(cut), fields,
                                            (fields['source_out_ms']-ms)/1000)
            except ValueError:
                continue
            result[f'trim:{i}:{ms}'] = (f'Shorten shot {i+1} by {ms/1000:g} s', fields)
    return result


class Session:
    def issue(self):
        code = secrets.token_urlsafe(32)
        self.unlock = hashlib.sha256(code.encode()).digest()
        self.until = time.time()+900
        path = self.root/'unlock'
        path.unlink(missing_ok=True)
        with path.open('x') as f:
            os.fchmod(f.fileno(), 0o600)
            f.write(code+'\n')

    def login(self, code):
        with self.lock:
            self.live()
            w.need(time.time() < self.until and self.unlock and
                   secrets.compare_digest(self.unlock, hashlib.sha256(code.encode()).digest()),
                   'unavailable')
            (self.root/'unlock').unlink()
            self.unlock = None
            token = secrets.token_urlsafe(32)
            self.sessions[token] = time.time()+3600
            return token

    def authorize(self, token):
        w.need(self.sessions.get(token, 0) > time.time(), 'sign in')
        self.live()


class Desk(Session):
    def __init__(self, root):
        self.root = d.root_ok(workspace.bind(root, lab_only=True))
        self.grant = d.record(root, 'grant')
        self.job = w.key(self.grant['work'])
        self.private = d.root_ok(root/'jobs'/self.job)
        self.plan = d.record(root, 'base')
        self.lock = threading.RLock()
        self.sessions = {}
        self.live()
        self.writer = (root/'.desk-writer').open('a')
        try:
            fcntl.flock(self.writer, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.jobs = w.read(root/'queue.json')
            previous = None
            for j in self.jobs:
                w.need(j['scope'] == w.digest(self.grant) and j['parent'] == previous,
                       'queue scope mismatch')
                previous = j['id']
                if j['state'] in ('queued', 'rendering'):
                    j['state'] = 'held'
                if j['state'] == 'ready':
                    self.export(j)
            self.save()
            self.issue()
        except Exception:
            self.writer.close()
            raise

    def close(self):
        self.writer.close()

    def live(self):
        workspace.bind(self.root, lab_only=True)
        g = self.grant
        w.need(d.record(self.root, 'grant') == g and time.time() < g['expires']
               and g['engine'] == w.engine_stamp() and g['base'] == w.digest(self.plan)
               and self.plan == d.record(self.root, 'base'), 'grant unavailable')

        catalog = d.record(self.root/'catalog', self.job)
        w.need(catalog['mode'] == MODE and catalog['client_id'] == CLIENT, 'scope changed')
        for a in self.plan['sources']:
            w.need(w.sha(w.bounded(self.private/'sources', a['file'])) == a['sha256'], 'source drift')
        for row_path in review.paths(self.root/'state'/self.job).values():
            row = w.read(row_path)
            review.check(row, self.job, row_path.stem, catalog)
            w.need(row['state'] in ('awaiting_selection','awaiting_critic'), 'review held')
        return catalog

    def save(self):
        d.atomic(self.root/'queue.json', self.jobs)

    def options(self):
        result = {'open:'+c['id']: (c['viewer_question'], {}) for c in self.plan['concepts']}
        if not self.jobs:
            return result
        last = self.jobs[-1]
        if last['state'] != 'ready':
            return {}
        result.pop('open:'+last['concept'])
        if last['action'].startswith('trim:'):
            result['restore'] = ('Restore original timing', dict(trim_event_id='t'+last['version']))
            return result
        concept = next(c for c in self.plan['concepts'] if c['id'] == last['concept'])
        result.update(tail_options(self.plan,concept,MODE))
        return result

    def submit(self, body):
        with self.lock:
            self.live()
            if not isinstance(body, dict) or set(body) != {'action','parent'} or not isinstance(body['action'],str):
                return 400, {}
            action, parent = body['action'], body['parent']
            for j in self.jobs:
                if (action, parent) == (j['action'], j['parent']):
                    return 202, {'id':j['id']}
            prev = self.jobs[-1] if self.jobs else None
            if parent != (prev['id'] if prev else None) or (prev and prev['state'] != 'ready'):
                return 409, {}
            options = self.options()
            if action not in options or len(self.jobs) >= 24:
                return 400, {}
            concept = action[5:] if action.startswith('open:') else prev['concept']
            j = dict(id=secrets.token_hex(16), version='r'+str(len(self.jobs)+1),
                     action=action, parent=parent, label=options[action][0], concept=concept,
                     fields=options[action][1], state='queued', scope=w.digest(self.grant),
                     submitted=time.time())
            self.jobs.append(j)
            self.save()
            return 202, {'id':j['id']}

    def call(self, req, script='dispatch.py'):
        self.live()
        p = subprocess.run([sys.executable, str(HERE/script), str(self.root)], timeout=180,
                           input=json.dumps(dict(req, work_id=self.job)), text=True, capture_output=True)
        w.need(p.returncode == 0, 'worker held')
        self.live()
        return json.loads(p.stdout)

    def render(self, j, parent):
        cat = self.live()
        v = j['version']
        w.need(j['scope'] == w.digest(self.grant) and v not in cat['versions'], 'stale job')
        ref = 'Private Cut Desk operator request '+j['id']+'. Internal review only.'
        if parent:
            self.export(parent)
            w.need(self.call(dict(op='history', version=parent['version']))['current'], 'stale parent')
        if j['action'].startswith('open:'):
            plan = dict(self.plan, revision=v)
            d.atomic(self.private/'plans'/f'{v}.json', plan)
            cat['versions'][v] = w.digest(plan)
            d.atomic(self.root/'catalog'/f'{self.job}.json', cat)
        else:
            event = dict(op='stage-restore-trim' if j['action']=='restore' else 'stage-tail-trim',
                         role='private-editor', work_id=self.job, prior_version=parent['version'],
                         target_version=v, prior_plan_sha256=parent['plan'], prior_render_sha256=parent['sha256'],
                         concept=j['concept'], source_reference=ref, **j['fields'])
            d.atomic(self.root/'trusted-events'/f't{v}.json', event)
            self.call(dict(event_id='t'+v), 'trim_candidate.py')
        prepared = self.call(dict(op='prepare', version=v))
        pin = prepared['plan_sha256']
        selection = dict(actor='internal-reviewer', decision='internal-technical-proof',
                         concept=j['concept'], plan_sha256=pin, source_reference=ref)
        event = dict(work_id=self.job, op='revise' if parent else 'select', version=v,
                     plan_sha256=pin, selection=selection)
        if parent:
            event.update(prior_version=parent['version'], prior_render_sha256=parent['sha256'])
        d.atomic(self.root/'trusted-events'/f'{v}.json', event)
        r = self.call(dict(op=event['op'], version=v, event_id=v))
        w.need(r['state']=='awaiting_critic' and r['publication_authorized'] is False, 'wrong lane')
        board = self.call(dict(op='storyboard', version=v))
        result = dict(plan=pin, sha256=r['render_sha256'])
        folder, receipt = self.export(dict(j, **result))
        mp4 = folder/'draft.mp4'
        for suffix, filters in [('poster','scale=360:640'),('strip','fps=2,scale=90:160,tile=8x1')]:
            w.run('ffmpeg','-nostdin','-v','error','-i',str(mp4),'-vf',filters,'-frames:v','1',
                  str(self.root/(v+'-'+suffix+'.webp')))
        samples = w.run('ffmpeg','-v','error','-xerror','-i',str(mp4),'-map','0:a','-ac','1',
                        '-ar','8000','-f','u8','-')
        width = max(1,len(samples)//180)
        peaks = [max(abs(x-128) for x in samples[i:i+width]) for i in range(0,len(samples),width)]
        spec = dict(file=j['id'], sha256=result['sha256'], bytes=mp4.stat().st_size, fps=30,
                    frames=receipt['audio_timeline']['video_frames'], title=self.grant['title'],
                    starts=[b['start_frame'] for b in board['beats']],
                    names=[b['cut']['evidence'] for b in board['beats']],
                    description=j['label'], credit='Private review · QA pending')
        return dict(result, spec=spec, peaks=peaks, previews={s: w.sha(self.root/(v+s)) for s in ('-poster.webp','-strip.webp')}, reused=[s['reused'] for s in receipt['scenes']])

    def export(self, item):
        cat = self.live()
        v = item['version']
        row = d.record(self.root/'state'/self.job, v)
        review.check(row,self.job,v,cat)
        folder = d.verify_render_receipt(self.private,row)
        receipt = w.read(folder/'receipt.json')
        w.need(item['scope']==w.digest(self.grant) and row['state']=='awaiting_critic'
               and row['plan_sha256']==item['plan'] and row['render_sha256']==item['sha256']
               and receipt['state']=='internal_technical_proof_not_selected_by_owner'
               and w.sha(w.bounded(folder,'draft.mp4'))==item['sha256'], 'export changed')
        return folder, receipt

    def work(self, stop):
        while not stop.wait(.2):
            with self.lock:
                if not self.jobs or self.jobs[-1]['state']!='queued':
                    continue
                j = self.jobs[-1]
                j['state']='rendering'
                self.save()
                prev = self.jobs[-2] if len(self.jobs)>1 else None
            try:
                result = self.render(j,prev)
                self.live()
                result.update(state='ready', completed=time.time())
            except Exception as exc:
                print('Review held:', type(exc).__name__, str(exc)[:100], file=sys.stderr, flush=True)
                result = dict(state='held')
            with self.lock:
                j.update(result)
                self.save()

    def state(self):
        with self.lock:
            return dict(title=self.grant['title'], publication_authorized=False,
                        options={k:v[0] for k,v in self.options().items()},
                        jobs=[{k:j[k] for k in ('id','version','state','label','spec','reused') if k in j}
                              for j in self.jobs])

LOGIN = b"""<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Private Cut Desk</title><style>body{background:#fbf5ef;color:#34271c;margin:12vh auto;
max-width:360px;padding:24px;font:17px system-ui}input,button{font:inherit;padding:12px;
box-sizing:border-box;width:100%;margin-top:16px}button{background:#35281f;color:white}</style>
<h1>Private Cut Desk</h1><form action="/cut-desk/login" method="post">
<label>One-time operator code<input type="password" name="code" autocomplete="off" required></label>
<button>Open private review</button></form>"""


def assets():
    return {key:(HERE/"ui"/name).read_bytes() for key,name in (
        ("","index.html"), ("desk.css","desk.css"), ("cutroom.js","cutroom.js"),
        ("desk_review.js","desk_review.js"))}


class Handler(http.server.BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def log_message(self, *args):
        pass

    def reply(self, code, data=b'', mime='text/plain', cookie=None, *, stream=None, span=None):
        if isinstance(data, dict):
            data = json.dumps(data).encode()
            mime = 'application/json'
        self.send_response(code)
        self.send_header('Content-Type', mime)
        if span:
            self.send_header("Accept-Ranges","bytes")
            if code in (206,416):
                self.send_header("Content-Range",span)
        self.send_header('Content-Length', str(len(data) if stream is None else stream[1]))
        self.send_header('Cache-Control','private, no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','same-origin')
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        self.send_header('Content-Security-Policy', "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
        if cookie:
            self.send_header('Set-Cookie','desk='+cookie+'; Path=/cut-desk/; HttpOnly; SameSite=Strict; Max-Age=3600'
                             + ('; Secure' if self.server.origin.startswith('https:') else ''))
            self.send_header('Location','/cut-desk/')
        self.end_headers()
        self.sent = True
        if stream is None:
            self.wfile.write(data)
            return
        source, remaining, token = stream
        while remaining:
            self.server.desk.authorize(token)
            block = source.read(min(remaining,512*1024))
            w.need(block,"incomplete export")
            self.wfile.write(block)
            remaining -= len(block)

    def owner_media(self,desk,item,suffix,token):
        if suffix!=".mp4":
            desk.authorize(token)
            return self.reply(200,item["previews"][suffix],"image/webp")
        total = item["spec"]["bytes"]
        ranges = self.headers.get_all("Range",[])
        start,end = 0,total-1
        if ranges:
            match = re.fullmatch(r"bytes=(\d{0,15})-(\d{0,15})",ranges[0])
            if not match or len(ranges)!=1 or not any(match.groups()):
                return self.reply(416,span=f"bytes */{total}")
            if match[1]:
                start = int(match[1])
                if match[2]:
                    end = min(end,int(match[2]))
            else:
                start = max(total-int(match[2]),0)
            if start>end:
                return self.reply(416,span=f"bytes */{total}")
        with item["path"].open("rb") as source:
            w.need(hashlib.file_digest(source,"sha256").hexdigest()==item["spec"]["sha256"],"export drift")
            source.seek(start)
            desk.authorize(token)
            self.reply(206 if ranges else 200,mime="video/mp4",stream=(source,end-start+1,token),
                       span=f"bytes {start}-{end}/{total}")

    def do_GET(self):
        try:
            self.route()
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            if not getattr(self,"sent",False):
                self.reply(403)

    do_POST = do_GET

    def route(self):
        desk = self.server.desk
        origin = self.server.origin
        w.need(self.headers.get_all('Host') == [origin.split('//')[1]], 'bad host')
        w.need(self.headers.get_all("Origin",[]) in ([],[origin]),"foreign request")
        post = self.command=='POST'
        if post:
            w.need(self.headers.get_all('Origin')==[origin] and 'Transfer-Encoding' not in self.headers
                   and len(self.headers.get_all('Content-Length',[]))==1, 'bad request')
            length = int(self.headers['Content-Length'])
            w.need(0 < length <= 1024, 'bad length')
            body = self.rfile.read(length).decode()
        if self.path=='/favicon.ico' and not post:
            return self.reply(204)
        if self.path=='/' and not post:
            return self.reply(200,LOGIN,'text/html')
        w.need(self.path.startswith('/cut-desk/'), 'wrong route')
        name = self.path[len('/cut-desk/'):]
        if post and name=='login':
            w.need(self.headers.get_content_type()=='application/x-www-form-urlencoded','bad form')
            return self.reply(303,cookie=desk.login(parse_qs(body)['code'][0]))
        cookies = SimpleCookie(self.headers.get('Cookie',''))
        token = cookies['desk'].value if 'desk' in cookies else ''
        if not name and not post and desk.sessions.get(token,0)<=time.time():
            return self.reply(200, LOGIN, 'text/html')
        desk.authorize(token)
        if post:
            w.need(name=='submit' and self.headers.get('X-Desk')=='1'
                   and self.headers.get_content_type()=='application/json', 'unsupported request')
            return self.reply(*desk.submit(json.loads(body)))
        if name=='state':
            return self.reply(200,desk.state())
        if name in self.server.ui:
            return self.reply(200,self.server.ui[name],
                              {'':'text/html; charset=utf-8','desk.css':'text/css',
                               }.get(name,'text/javascript'))
        match = re.fullmatch(r'reference/([0-9a-f]{32})(\.mp4|-poster\.webp|-strip\.webp|-wave\.json)', name)
        if match:
            item = next((j for j in desk.jobs if j['id']==match[1] and j['state']=='ready'),None)
            if item:
                if item["spec"].get("owner"):
                    return self.owner_media(desk,item,match[2],token)
                folder, _ = desk.export(item)
                if match[2]=='.mp4':
                    data = (folder/'draft.mp4').read_bytes()
                    w.need(hashlib.sha256(data).hexdigest()==item['sha256'], 'media changed')
                    desk.authorize(token)
                    return self.reply(200,data,'video/mp4')
                if match[2]=='-wave.json':
                    return self.reply(200,dict(peaks=item['peaks'],frames=item['spec']['frames']))
                path = desk.root/(item['version']+match[2])
                w.need(not path.is_symlink() and w.sha(path)==item['previews'][match[2]], 'preview changed')
                return self.reply(200,path.read_bytes(),'image/webp')
        return self.reply(404)


def server(desk, ui, port, origin=None):
    w.need(origin is None,'loopback only')
    srv = http.server.ThreadingHTTPServer(('127.0.0.1',port), Handler)
    srv.origin = origin or 'http://127.0.0.1:'+str(srv.server_port)
    srv.desk, srv.ui = desk, ui
    return srv


if __name__ == '__main__':
    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('host',type=Path)

    cli.add_argument('--port',type=int,default=3000)

    args = cli.parse_args()
    ui = assets()
    app = Desk(args.host)
    with server(app,ui,args.port) as srv:
        stop = threading.Event()
        worker = threading.Thread(target=app.work,args=(stop,))
        worker.start()
        try:
            srv.serve_forever()
        finally:
            stop.set()
            worker.join()
            app.close()
