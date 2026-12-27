"""One independently authorized, local private review. No render, approval or delivery authority."""
import fcntl
import os
import secrets
import threading
import time

import cut_engine as w
import dispatch as d
import drive_batch
import host_route as route
import private_desk as ui
import producer_packet
import review_state as review
import workspace as ws


def permission(home):
    ws.bind(home)
    file = home/"owner-access.json"
    st = file.lstat()
    w.need(not ws.LAB and file.is_file() and not file.is_symlink() and st.st_nlink == 1
           and st.st_uid == os.getuid() and not st.st_mode & 0o077, "private owner grant required")
    g = route.load_record(home,"owner-access")
    w.need(set(g)=={"tenant","project","operator","work_id","expires","decision","exports"}
           and (g["tenant"],g["project"],g["operator"])==(ws.CLIENT,ws.PROJECT,ws.OPERATOR)
           and g["decision"]=="local-review-only" and type(g["expires"]) is int
           and time.time()<g["expires"]<=time.time()+3600
           and isinstance(g["exports"],list) and 1<=len(g["exports"])<=6, "grant unavailable")
    return g


def previews(path, frames):
    def decode(*args):
        return w.run("ffmpeg","-nostdin","-v","error","-xerror","-i",str(path),*args,"-",timeout=45)
    def image(filters):
        return decode("-vf",filters,"-frames:v","1","-c:v","libwebp","-f","image2pipe")
    samples = decode("-map","0:a","-ac","1","-ar","8000","-f","u8")
    step = max(1,len(samples)//180)
    peaks = [max(abs(x-128) for x in samples[i:i+step]) for i in range(0,len(samples),step)]
    return {"-poster.webp":image("scale=360:640"),
            "-strip.webp":image(f"fps=240/{frames},scale=90:160,tile=8x1"),
            "-wave.json":dict(peaks=peaks,frames=frames)}


def request_options(private, plan, concept):
    result = {"keep":("Keep for review",{}), "revise":("Request an editorial revision",{})}
    if plan.get("export_profile","review-720")!="review-720":
        return result
    if plan.get("trim_edit"):
        for path in (private/"trim-receipts").glob("*.json"):
            record = w.read(path)
            if record["event_sha256"]==plan["trim_edit"] and record["trim_tail_ms"]:
                result["restore"] = ("Request original timing",dict(trim_event_id=w.key(path.stem)))
                return result
    return {**result, **ui.tail_options(plan,concept,"private-owner")}


class Owner(ui.Session):
    def __init__(self):
        self.root = d.root_ok(ws.HOME)
        self.grant = permission(self.root)
        self.job = w.key(self.grant["work_id"])
        self.private = d.root_ok(self.root/"jobs"/self.job)
        self.rows = self.root/"state"/self.job
        self.lock = threading.RLock()
        self.sessions = {}
        self.jobs = []
        self.stamps = {}
        self.check(initial=True)
        self.live()
        self.issue()
        self.until = min(self.until,self.grant["expires"])

    def live(self):
        with self.lock:
            try:
                self.check()
            except Exception:
                self.sessions.clear()
                raise

    def check(self,initial=False):
        w.need(permission(self.root)==self.grant,"grant changed")
        catalog = d.record(self.root/"catalog",self.job)
        w.need(catalog["client_id"]==ws.CLIENT and catalog["mode"]=="private-owner"
               and not (self.rows/".review-write").exists()
               and review.active(self.rows,catalog)==self.grant["exports"][-1]["version"],
               "current review unavailable")
        previous = None
        for pin in self.grant["exports"]:
            v = w.key(pin["version"])
            row = d.record(self.rows,v)
            review.check(row,self.job,v,catalog)
            eid = w.key(pin["selection_event"])
            event = d.record(self.root/"trusted-events",eid)
            w.need(set(pin)=={"version","selection_event","render_sha256","receipt_sha256"}
                   and row["state"] in {"awaiting_critic","reviewed","needs_changes","delivered"}
                   and row["engine"]==w.engine_stamp() and row["render_sha256"]==pin["render_sha256"]
                   and row["render_receipt_sha256"]==pin["receipt_sha256"]
                   and row["events"][eid]==w.digest(event)
                   and event["op"] in {"select","revise"} and event["work_id"]==self.job
                   and event["version"]==v and event["plan_sha256"]==row["plan_sha256"],
                   "not a verified version")
            if previous:
                pred = row["predecessor"]
                w.need((pred["version"],pred["render_sha256"])==previous,"unrelated revision")
            packet, docs = route.route(self.root,self.job,v,catalog)
            drive_batch.read_current(self.root,packet,docs)
            research = route.research_gate(self.root,catalog,packet,docs)
            editor = route.runtime_receipt(self.root,catalog["editor_runs"][v],"editor",packet,row["plan_sha256"])
            route.distinct_reviewer(research,editor)
            w.need(research and row["routing"]==dict(packet_sha256=w.digest(packet),editor=editor,research=research),
                   "review route changed")
            plan = d.record(self.private/"plans",v)
            w.need(w.digest(plan)==row["plan_sha256"] and all(
                docs["shoot"]["files"][a["id"]]==a["file"] for a in plan["sources"]), "source mapping drift")
            route.match_plan(plan,packet,docs)
            if initial:
                sources = producer_packet.inventory(self.private,packet,docs)
                for path,_ in sources.values():
                    self.stamps[path] = producer_packet.fingerprint(path)
            folder = d.verify_render_receipt(self.private,row)
            if initial:
                self.add(pin,plan,event,folder)
            previous = (v,row["render_sha256"])
        w.need(all(producer_packet.fingerprint(f)==sig for f,sig in self.stamps.items()),
               "source or export changed")
        w.need(time.time()<self.grant["expires"],"expired")

    def add(self,pin,plan,event,folder):
        mp4 = folder/"draft.mp4"
        self.stamps[mp4] = producer_packet.fingerprint(mp4)
        w.historical_export(folder,pin["render_sha256"])
        receipt = d.record(folder,"receipt")
        choice = event["selection"]
        concept = w.accept(plan,choice)
        cuts = concept["cuts"]
        w.need(plan==d.record(folder,"plan") and choice==d.record(folder,"selection")
               and cuts==d.record(folder,"edit-list")["cuts"], "export selection drift")
        counts = w.audio_lengths(cuts)[1]
        frames = sum(counts)
        w.need(0<frames<=2700 and frames==receipt["audio_timeline"]["video_frames"],"clock mismatch")
        ident = secrets.token_hex(16)
        spec = dict(file=ident,sha256=pin["render_sha256"],bytes=mp4.stat().st_size,
                    fps=30,frames=frames,title="Owner review",starts=[sum(counts[:i]) for i in range(len(cuts))],
                    names=[b["evidence"] for b in cuts],description="Private draft",credit="Review only",owner=True)
        self.jobs.append(dict(id=ident,version=pin["version"],state="ready",spec=spec,label="Owner review",
                              path=mp4,previews=previews(mp4,frames),reused=[s["reused"] for s in receipt["scenes"]]))
        self.plan, self.concept = plan, concept

    def options(self):
        return request_options(self.private, self.plan, self.concept)

    def state(self):
        last = self.jobs[-1]
        pending = (self.private/"owner-requests"/(last["version"]+".json")).exists()
        return dict(title="Private draft",publication_authorized=False,owner=True,pending=pending,
                    options={} if pending else {k:v[0] for k,v in self.options().items()},
                    jobs=[{k:j[k] for k in ("id","version","state","label","spec","reused")} for j in self.jobs])

    def submit(self,body):
        with self.lock:
            self.live()
            last = self.jobs[-1]
            options = self.options()
            if not isinstance(body,dict) or set(body)!={"action","parent"} or body["action"] not in options:
                return 400,{}
            if body["parent"]!=last["id"]:
                return 409,{}
            folder = self.private/"owner-requests"
            folder.mkdir(mode=0o700,exist_ok=True)
            path = folder/(last["version"]+".json")
            req = dict(work_id=self.job, version=last["version"], grant_sha256=w.digest(self.grant),
                       operator=ws.OPERATOR,render_sha256=last["spec"]["sha256"],
                       action=body["action"],fields=options[body["action"]][1],concept=self.concept["id"],
                       state="requested_only",publication_authorized=False)
            if path.exists():
                if w.read(path)!=req:
                    return 409,{}
            else:
                self.live()
                d.atomic(path,req)
            return 202,dict(id=w.digest(req))


def main():
    os.umask(0o077)
    w.need(not ws.LAB,"owner workspace required")
    home = d.root_ok(ws.bind(ws.HOME))
    with (home/"profile.json").open("rb") as file:
        fcntl.flock(file,fcntl.LOCK_EX|fcntl.LOCK_NB)
        desk = Owner()
        with ui.server(desk,ui.assets(),0) as server:
            print(server.origin+"/cut-desk/",flush=True)
            try:
                while time.time()<desk.grant["expires"]:
                    server.timeout=1
                    server.handle_request()
            finally:
                (home/"unlock").unlink(missing_ok=True)


if __name__=="__main__":
    main()
