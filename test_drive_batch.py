import copy
import hashlib
import unittest
from datetime import datetime, timezone, timedelta
import drive_batch as b

class DriveBatch(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,22,20,30,tzinfo=timezone.utc)
        self.binding=dict(schema=1,assignment_id="shoot-local",client="north",owner_project="studio-north",calendar_id="partner@example.test",event_uid="event1@example.test",occurrence_start="2026-12-16T10:30:00-05:00",raw_folder_id="folder_test",audience={"owner@example.test":"owner","editor@example.test":"writer"},brief_revision="brief1",brand_revision="brand1",rights_revision="rights1")
        self.event=dict(calendar_id=self.binding["calendar_id"],i_cal_uid=self.binding["event_uid"],start=self.binding["occurrence_start"],end="2026-12-16T11:30:00-05:00",status="confirmed",observed_at=(self.now-timedelta(seconds=30)).isoformat())
        self.folder=dict(id=self.binding["raw_folder_id"],mime_type="application/vnd.google-apps.folder",source_visibility_status="permission_metadata_available",permissions=[dict(type="user",emailAddress=k,role=v) for k,v in self.binding["audience"].items()],observed_at=(self.now-timedelta(seconds=30)).isoformat())
        self.rows=[dict(id=f"test_Drive_{i}",parent_ids=[self.binding["raw_folder_id"]],file_or_folder="file",mime_type="video/mp4",can_download=True,modified_time="2026-12-16T12:00:00-05:00",size="10",source_visibility_status="permission_metadata_available",permissions=copy.deepcopy(self.folder["permissions"])) for i in range(3)]
        self.bytes={r["id"]:dict(size=10,modified_time=r["modified_time"],sha256=hashlib.sha256(r["id"].encode()).hexdigest()) for r in self.rows}
        self.first=dict(complete=True,observed_at=(self.now-timedelta(minutes=2)).isoformat(),files=self.rows)
        self.last=dict(complete=True,observed_at=(self.now-timedelta(minutes=1)).isoformat(),files=copy.deepcopy(self.rows))
        self.assets={b.asset_id(k):v["sha256"] for k,v in self.bytes.items()}
        self.docs=dict(brief={"revision":"brief1"},brand={"revision":"brand1"},rights={"revision":"rights1","assets":{k:dict(sha256=v,private_edit=True,uses=["review"]) for k,v in self.assets.items()}},shoot={"assets":self.assets,"files":{k:k+".mp4" for k in self.assets}})
        self.seal=dict(trusted_host_event=True,actor="editor@example.test",assignment_id="shoot-local",shoot_completed=True,manifest_digest="",at=(self.now-timedelta(seconds=30)).isoformat())
        self.batch=dict(binding=self.binding,seal=self.seal)
        self.observation=dict(event=self.event,folder=self.folder,before=self.first,after=self.last,verified_bytes=self.bytes)
        self.docs["shoot"]["drive_batch"]=self.batch
        self.route=dict(client="north",owner_project="studio-north",intent="organic",work_id="")
        self.reseal()
    def reseal(self):
        m=b.snapshot(self.binding,self.event,self.folder,self.first,self.last,self.bytes,self.docs,now=self.now)
        sha=b.digest(m)
        self.seal["manifest_digest"]=sha
        self.route["work_id"]="desk-"+sha[:28]
    def check(self):return b.verify(self.route,self.docs,self.observation,now=self.now,required=True)
    def held(self,reason):
        with self.assertRaisesRegex(ValueError,reason):self.check()
    def test_id_and_manifest_order_stable(self):
        x=self.check();self.last["files"].reverse()
        self.assertEqual(x,self.check())
        self.assertFalse(x["publication_authorized"]);self.assertFalse(x["model_invoked"])
        self.assertFalse(x["provider_called"]);self.assertEqual(x["verified_sources"],3)
    def test_fresh_connector_observations_do_not_change_plan_identity(self):
        old=self.check()
        self.first["observed_at"]=(self.now-timedelta(seconds=40)).isoformat()
        self.last["observed_at"]=(self.now-timedelta(seconds=20)).isoformat()
        self.folder["observed_at"]=(self.now-timedelta(seconds=10)).isoformat();self.event["observed_at"]=self.folder["observed_at"]
        self.assertEqual(old,self.check())
        self.observation.clear();self.held("fresh owner connector observation")
    def test_changed_roles_with_identical_addresses(self):
        a,b=self.last["files"][0]["permissions"]
        a["role"],b["role"]=b["role"],a["role"]
        self.held("roles changed")

    def test_non_drive_allowed_only_without_requirement(self):
        self.docs["shoot"].pop("drive_batch")
        self.held("seal required")
        with self.assertRaisesRegex(ValueError,"seal required"):b.verify(self.route,self.docs,now=self.now)
        self.route["work_id"]="legacy-manual"
        self.assertIsNone(b.verify(self.route,self.docs,now=self.now))
        self.held("seal required")
    def test_cancelled_calendar_and_wrong_occurrence(self):
        self.event["status"]="cancelled";self.held("calendar incomplete")
        self.event["status"]="confirmed";self.event["original_start_time"]="2026-12-16T12:30:00-05:00";self.held("occurrence")
    def test_calendar_without_completed_seal(self):
        self.seal["shoot_completed"]=False;self.held("footage-ready")
        self.seal["shoot_completed"]=True;self.seal["at"]="2026-12-16T10:05:00-05:00";self.held("footage-ready")
    def test_folder_broad_or_unverified_access(self):
        self.folder["permissions"].append({"type":"anyone","role":"reader"});self.held("broader")
        self.folder["permissions"].pop();self.folder["source_visibility_status"]="access_not_verified";self.held("not verified")
    def test_individual_file_sharing_must_match_audience(self):
        first=self.last["files"][0]
        first["permissions"].append({"type":"anyone","role":"reader"});self.held("source has broader")
        first["permissions"].pop();first["source_visibility_status"]="access_not_verified";self.held("source audience not verified")
        first["source_visibility_status"]="permission_metadata_available";first["permissions"][0]["emailAddress"]="other@example.test";self.held("source has broader")
    def test_partial_page_and_stale_observations(self):
        self.last.update(complete=False,next_page_token="next");self.held("incomplete folder")
        self.last.pop("next_page_token");self.last["complete"]=True
        self.last["observed_at"]=(self.now-timedelta(minutes=40)).isoformat();self.held("stale connector")
    def test_current_folder_and_calendar_observed_after_files(self):
        self.folder["observed_at"]=(self.now-timedelta(minutes=10)).isoformat();self.held("folder observation")
        self.folder["observed_at"]=(self.now-timedelta(seconds=30)).isoformat();self.event["observed_at"]=(self.now-timedelta(minutes=10)).isoformat();self.held("calendar observation")
    def test_cross_folder_and_shortcut(self):
        self.last["files"][0]["parent_ids"]=["wrong"];self.held("direct supported")
        self.last["files"][0]["parent_ids"]=[self.binding["raw_folder_id"]]
        self.last["files"][0]["mime_type"]="application/vnd.google-apps.shortcut";self.held("direct supported")
    def test_new_file_or_drift_or_wrong_checksum(self):
        self.last["files"][0]["id"]="other_Drive_id";self.held("observed bytes")
        self.last["files"][0]["id"]=self.rows[0]["id"]
        self.last["files"][0]["modified_time"]="2026-12-16T13:00:00-05:00";self.held("byte custody")
        self.last["files"][0]["modified_time"]=self.rows[0]["modified_time"]
        self.last["files"][0]["sha256_checksum"]="0"*64;self.held("checksum")
    def test_scope_and_rights_withdrawal(self):
        k=next(iter(self.assets));self.docs["rights"]["assets"][k]["private_edit"]=False;self.held("rights")
        self.docs["rights"]["assets"][k]["private_edit"]=True;self.docs["rights"]["assets"][k]["uses"]=["paid"];self.held("rights")
        self.docs["rights"]["assets"][k]["uses"]=["review"];self.route["intent"]="paid";self.held("review-only")
    def test_file_approved_in_other_assignment(self):
        self.docs["shoot"]["assets"]=dict(self.assets);self.docs["shoot"]["assets"].pop(next(iter(self.assets)));self.held("not assigned")
    def test_same_revision_content_change_requires_new_seal(self):
        old=self.check();self.docs["brief"]["editor_summary"]="changed without nominal revision"
        self.held("footage-ready");self.reseal();self.assertNotEqual(old["job_id"],self.check()["job_id"])
    def test_current_brand_change_requires_reseal_and_new_job(self):
        old=self.check();self.docs["brand"]["revision"]="brand2";self.binding["brand_revision"]="brand2";self.held("footage-ready")
        self.reseal();self.assertNotEqual(old["job_id"],self.check()["job_id"])
    def test_untrusted_actor_and_wrong_job_id(self):
        self.seal["actor"]="stranger@example.test";self.held("footage-ready")
        self.seal["actor"]="editor@example.test";self.route["work_id"]="another";self.held("derived private work ID")
    def test_explicit_provider_shape_uses_safe_renderer_id(self):
        self.assertRegex(b.asset_id("ABCD_UMixed_-_123"),r"^d[0-9a-f]{32}$")
        self.assertEqual(b.asset_id("ABCD_UMixed_-_123"),b.asset_id("ABCD_UMixed_-_123"))
        self.assertNotEqual(b.asset_id("ABCD_UMixed_-_123"),b.asset_id("abcd_UMixed_-_123"))

    def test_duplicate_or_unsafe_local_name_cannot_be_sealed(self):
        names = self.docs["shoot"]["files"]
        first, second, *_ = names
        for name in (names[first], names[first].upper(), "../bad.mov"):
            names[second] = name
            with self.assertRaisesRegex(ValueError, "filename"):
                self.reseal()

    def test_duplicate_content_in_same_shoot_is_held(self):
        first,second,*_ = self.bytes
        self.bytes[second]["sha256"] = self.bytes[first]["sha256"]
        with self.assertRaisesRegex(ValueError, "duplicate source bytes"):
            self.reseal()
if __name__=="__main__":unittest.main()
