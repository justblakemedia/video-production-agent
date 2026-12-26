"""Producer packet acceptance at private stdin dispatch; generated media, never a model/identity receipt."""
import json,os,tempfile,subprocess,sys,unittest
from pathlib import Path
from unittest.mock import patch
import dispatch,fixture,host_route as route,cut_engine as w
import test_host_route as cases

class ProducerPacket(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.sources=Path(cls.tmp.name)/"sources"
        cls.assets=fixture.make(cls.sources)["sources"]
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def setUp(self):
        import shutil
        self.case=cases.Routes("test_plan_alone_does_not_offer_choices");self.case.setUp();self.addCleanup(self.case.doCleanups)
        c=self.case;shutil.copytree(self.sources,c.j/"sources")
        c.artifacts={v["id"]:v["sha256"] for v in self.assets};c.create()
        c.docs["brief"]["editor_summary"]="Find three different openings in original paper shapes; no claims."
        c.update_doc("brief");s=c.docs["shoot"];s["files"]={v["id"]:v["file"] for v in self.assets};c.update_doc("shoot");c.pin()
    def test_real_stills_and_named_host_input_not_fake_run(self):
        c=self.case;out=c.call("inspect-sources");self.assertFalse(out["provider_called"]);self.assertFalse(out["model_invoked"])
        folder=c.j/"producer-packets"/out["packet_sha256"];packet=json.loads((folder/"packet.json").read_text())
        self.assertEqual(out["state"],"awaiting_authenticated_editor")
        self.assertEqual(packet["context"]["brief"]["editor_summary"],c.docs["brief"]["editor_summary"])
        self.assertEqual(len(packet["sources"]),3)
        self.assertEqual(packet["next_role"]["name"],"short-form-video-editor")
        for item in packet["sources"]:
            self.assertEqual(item["facts"]["sha256"],c.artifacts[item["id"]])
            self.assertEqual(len(item["stills"]),3)
            for f in item["stills"]:self.assertEqual(w.sha(folder/f["file"]),f["sha256"])
        self.assertEqual(c.call("inspect-sources"),out);self.assertEqual(list((c.h/"trusted-runs").iterdir()),[])
        self.assertFalse((c.h/"state/test/v1.json").exists())
        frame=folder/packet["sources"][0]["stills"][0]["file"];frame.write_bytes(b"drift")
        with self.assertRaisesRegex(ValueError,"packet artifact drift"):c.call("inspect-sources")
    def test_withdrawal_wrong_files_and_fake_completion_block_without_decoding(self):
        c=self.case
        with self.assertRaisesRegex(ValueError,"unexpected"):c.call("inspect-sources",principal="owner")
        src=c.docs["shoot"];src["files"]["s0"]="../outside.mp4";c.update_doc("shoot");c.pin()
        with self.assertRaises(ValueError):c.call("inspect-sources")
        src["files"]["s0"]="s0.mp4";c.update_doc("shoot");c.idx["objects"].pop("rights");c.save("context/current",c.idx)
        with patch.object(w,"inspect",side_effect=AssertionError("no unauthorized probe")),self.assertRaisesRegex(ValueError,"stale or withdrawn"):c.call("inspect-sources")
    def test_rights_are_checked_for_every_source_before_first_decode(self):
        c=self.case;c.docs["rights"]["assets"]["s2"]["private_edit"]=False;c.update_doc("rights");c.pin()
        with patch.object(w,"inspect",side_effect=AssertionError("check all rights before probe")),self.assertRaisesRegex(ValueError,"private inspection rights"):c.call("inspect-sources")

    def test_stdin_before_editor_plan_and_withdrawal_afterward(self):
        c=self.case;(c.j/"plans/v1.json").unlink();c.cat["versions"].clear();c.save("catalog/test",c.cat)
        argv=[sys.executable,str(Path(dispatch.__file__)),str(c.h)]
        query=json.dumps(dict(op="inspect-sources",work_id="test",version="v1"))
        run=lambda:subprocess.run(argv,input=query,capture_output=True,text=True,timeout=45)
        first=run();self.assertEqual(first.returncode,0,first.stderr)
        self.assertEqual(json.loads(first.stdout)["state"],"awaiting_authenticated_editor")
        c.idx["objects"].pop("rights");c.save("context/current",c.idx)
        again=run();self.assertNotEqual(again.returncode,0);self.assertIn("stale or withdrawn",again.stderr)
        self.assertEqual(len(list((c.j/"producer-packets").glob("*/packet.json"))),1)
    def test_synthetic_public_mode_and_wrong_bytes_never_inspect(self):
        c=self.case
        with patch.object(w,"inspect",side_effect=AssertionError("no probe permitted")):
            c.cat["mode"]="synthetic";c.save("catalog/test",c.cat)
            with self.assertRaisesRegex(ValueError,"private host"):c.call("inspect-sources")
            c.cat["mode"]="private-owner";c.save("catalog/test",c.cat)
            (c.j/"sources"/self.assets[-1]["file"]).write_bytes(b"replaced")
            with self.assertRaisesRegex(ValueError,"shoot revision"):c.call("inspect-sources")

    def test_any_asset_replaced_while_later_asset_decodes_holds_new_and_replay(self):
        import producer_packet as producer
        c=self.case;first=self.assets[0];last=self.assets[-1]
        victim=c.j/"sources"/first["file"];original=victim.read_bytes()
        real=producer.extract
        def drift(src,sec,out):
            if src.name==last["file"]:victim.write_bytes(b"new upload arrived")
            return real(src,sec,out)
        for replay in (False,True):
            if replay:c.call("inspect-sources")
            with patch.object(producer,"extract",side_effect=drift), self.assertRaisesRegex(ValueError,"shoot revision|changed during"):
                c.call("inspect-sources")
            self.assertEqual(len(list((c.j/"producer-packets").glob("*/packet.json"))),int(replay))
            victim.write_bytes(original)

    def test_drive_entry_requires_sealed_upload_and_plain_inspection_holds_bad_seal(self):
        c=self.case
        with patch.object(w,"inspect",side_effect=AssertionError("no unsealed probe")):
            with self.assertRaisesRegex(ValueError,"seal required"):c.call("inspect-drive-sources")
            c.docs["shoot"]["drive_batch"]={"bad":"binding"};c.update_doc("shoot");c.pin()
            (c.h/"drive-batches").mkdir(exist_ok=True);c.save("drive-batches/test",{})
            with self.assertRaisesRegex(ValueError,"stable Drive seal"):c.call("inspect-sources")
        self.assertFalse((c.j/"producer-packets").exists())

    def test_drive_packet_sealed_fixture_and_repeat(self):
        self.sealed_fixture(False)

    def test_scoped_drive_brief_from_stdin(self):
        self.sealed_fixture(True)

    def sealed_fixture(self, with_research):
        import copy, shutil, datetime
        import drive_batch as batch
        c=self.case;now=datetime.datetime.now(datetime.timezone.utc)
        ids={f"Test_GDrive_{i}":v for i,v in enumerate(self.assets)}
        rows=[];observed={};local_files={}
        for fid,v in ids.items():
            path=c.j/"sources"/v["file"];size=path.stat().st_size
            local_files[batch.asset_id(fid)]=v["file"]
            rows.append(dict(id=fid,file_or_folder="file",mime_type="video/mp4",parent_ids=["fixture-folder"],can_download=True,modified_time="2026-01-01T12:00:00Z",size=str(size),source_visibility_status="permission_metadata_available",permissions=[dict(type="user",emailAddress="fixture@example.test",role="owner")],observed_at=(now-datetime.timedelta(seconds=30)).isoformat()))
            observed[fid]=dict(size=size,sha256=w.sha(path),modified_time="2026-01-01T12:00:00Z")
        if with_research:
            from test_research import stage
            stage(c)
        docs=copy.deepcopy(c.docs);assets={batch.asset_id(k):v["sha256"] for k,v in observed.items()}
        docs["shoot"].update(assets=assets,files=local_files)
        docs["rights"]["assets"]={k:dict(sha256=v,private_edit=True,uses=["review"]) for k,v in assets.items()}
        binding=dict(schema=1,assignment_id="fixture-only",client=route.CLIENT,owner_project=route.OWNER,calendar_id="fixture@example.test",event_uid="fixture@example.test",occurrence_start="2026-01-01T10:00:00Z",raw_folder_id="fixture-folder",audience={"fixture@example.test":"owner"},brief_revision=docs["brief"]["revision"],brand_revision=docs["brand"]["revision"],rights_revision=docs["rights"]["revision"])
        evt=dict(calendar_id="fixture@example.test",i_cal_uid="fixture@example.test",start="2026-01-01T10:00:00Z",end="2026-01-01T11:00:00Z",status="confirmed",observed_at=(now-datetime.timedelta(seconds=30)).isoformat())
        folder=dict(id="fixture-folder",mime_type="application/vnd.google-apps.folder",source_visibility_status="permission_metadata_available",permissions=[dict(type="user",emailAddress="fixture@example.test",role="owner")],observed_at=(now-datetime.timedelta(seconds=30)).isoformat())
        first=dict(complete=True,observed_at=(now-datetime.timedelta(minutes=2)).isoformat(),files=rows)
        second=dict(complete=True,observed_at=(now-datetime.timedelta(minutes=1)).isoformat(),files=copy.deepcopy(rows))
        manifest=batch.snapshot(binding,evt,folder,first,second,observed,docs,now=now)
        sha=batch.digest(manifest);job="desk-"+sha[:28]
        docs["shoot"]["drive_batch"]=dict(binding=binding,seal=dict(trusted_host_event=True,actor="fixture@example.test",assignment_id="fixture-only",shoot_completed=True,manifest_digest=sha,at=(now-datetime.timedelta(seconds=30)).isoformat()))
        root=c.h/"jobs"/job;root.mkdir(mode=0o700);(root/"route").mkdir();shutil.copytree(c.j/"sources",root/"sources")
        (c.h/"drive-batches").mkdir(exist_ok=True)
        obs=dict(event=evt,folder=folder,before=first,after=second,verified_bytes=observed)
        c.save("drive-batches/"+job,obs)
        refs={};index=dict(owner_project=route.OWNER,client=route.CLIENT,objects={},assignments={job:{}})
        for kind,doc in docs.items():
            doc["work_id"]=job;pin=w.digest(doc)
            index["objects"][kind]=pin;index["assignments"][job][kind]=kind;refs[kind]=dict(id=kind,sha256=pin)
            c.save("context/objects/"+kind,doc)
        c.save("context/current",index)
        snapshot=dict(schema=1,client=route.CLIENT,owner_project=route.OWNER,job=job,version="v1",intent="organic",platform="instagram",music="none",inputs=refs)
        c.save("jobs/"+job+"/route/v1",snapshot);c.save("catalog/"+job,dict(client_id=route.CLIENT,mode="private-owner",routing={"v1":w.digest(snapshot)},versions={}))
        req=dict(op="inspect-drive-sources",work_id=job,version="v1")
        if with_research:
            # Synthetic trace contract. No specialist, identity or approval is claimed.
            q = dispatch.dispatch(c.h, dict(req, op="route"))
            with patch.object(w, "inspect", side_effect=AssertionError("unreviewed evidence")):
                with self.assertRaisesRegex(ValueError, "independent research"):
                    dispatch.dispatch(c.h, req)
            c.receipt(q, "research", q["research_sha256"], "qc", "test-qc", "test-run")
            trace = w.read(c.h/"runner-traces/tr-qc.json")
            trace["research_checks"] = dict(work_id=job, version="v1", decision="pass",
                dimensions=dict.fromkeys(("source","goal","scope","voice","limitations"),"PASS"))
            c.save("runner-traces/tr-qc",trace)
            run = w.read(c.h/"trusted-runs/qc.json")
            c.save("trusted-runs/qc",dict(run,trace_sha256=w.digest(trace)))
            catalog = w.read(c.h/"catalog"/(job+".json"))
            c.save("catalog/"+job,dict(catalog,research_runs={"v1":["qc"]}))
            out = json.loads(subprocess.run([sys.executable,str(Path(dispatch.__file__)),str(c.h)],
                             input=json.dumps(req),text=True,check=True,capture_output=True).stdout)
            body = w.read(root/"producer-packets"/out["packet_sha256"]/"packet.json")
            self.assertEqual(w.digest(body["creative_brief"]), q["research_sha256"])
            print("Synthetic inspect-drive-sources", out["packet_sha256"], out["state"], flush=True)
        else:
            out=dispatch.dispatch(c.h,req)
        self.assertEqual(out["state"],"awaiting_authenticated_editor");self.assertFalse(out["model_invoked"]);self.assertEqual(out["stills"],9)
        payload=w.read(root/"producer-packets"/out["packet_sha256"]/"packet.json")
        self.assertEqual(payload["drive_batch"]["manifest_sha256"],sha)
        self.assertEqual(dispatch.dispatch(c.h,req),out)
        obs["after"]["files"][0]["modified_time"]="2026-01-01T14:00:00Z";c.save("drive-batches/"+job,obs)
        with patch.object(w,"inspect",side_effect=AssertionError("source changed")):
            for op in ("route","inspect-sources","inspect-drive-sources"):
                with self.assertRaisesRegex(ValueError,"byte custody"):dispatch.dispatch(c.h,dict(req,op=op))
        self.assertEqual(len(list((root/"producer-packets").glob("*/packet.json"))),1)

    def test_aliased_path_before_probe(self):
        self.duplicate_inventory("s0.mp4")

    def test_independent_copy_before_probe(self):
        import shutil
        src = self.case.j/"sources"
        shutil.copyfile(src/"s0.mp4", src/"copy.mp4")
        self.assertFalse((src/"copy.mp4").samefile(src/"s0.mp4"))
        self.duplicate_inventory("copy.mp4")

    def duplicate_inventory(self, alias):
        c = self.case
        for old, source in zip(c.p["sources"], self.assets, strict=True):
            old.update(source, id=old["id"], allowed_uses=["review"])
        c.p["sources"][1].update(file=alias, sha256=self.assets[0]["sha256"])
        c.artifacts = {a["id"]:a["sha256"] for a in c.p["sources"]}
        c.create()
        c.docs["shoot"]["files"] = {a["id"]:a["file"] for a in c.p["sources"]}
        c.update_doc("shoot")
        c.pin()
        c.receipt(c.call("route"),"editor",w.digest(c.p),"author","test-editor","test-e")
        for op in ("inspect-sources","prepare"):
            with self.subTest(op=op), patch.object(w,"inspect",side_effect=AssertionError("unexpected probe")):
                with self.assertRaisesRegex(ValueError,"duplicate source"):
                    c.call(op)
                self.assertFalse((c.j/"producer-packets").exists())
                self.assertFalse((c.j/"renders").exists())
                self.assertFalse((c.h/"state/test/v1.json").exists())
