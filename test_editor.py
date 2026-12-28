import copy, json, os, subprocess, sys, tempfile, unittest
from pathlib import Path
import cut_engine as w
import fixture

class Acceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(); cls.root=Path(cls.tmp.name)/"sources";cls.plan=fixture.make(cls.root)
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def setUp(self):self.p=copy.deepcopy(self.plan)
    def invalid(self):
        with self.assertRaises((ValueError,KeyError,FileNotFoundError)):w.validate(self.p,self.root)
    def sel(self,actor="fixture-reviewer"):
        return dict(actor=actor,concept=self.p["concepts"][0]["id"],decision="select-for-private-draft",source_reference="test",plan_sha256=w.digest(self.p))
    def test_three_concepts(self): self.assertEqual(len(w.validate(self.p,self.root)),3)

    def test_source_outside_inspection_bounds_is_rejected(self):
        from unittest.mock import patch
        base = w.inspect(self.root / self.p["sources"][0]["file"])
        cases = (
            dict(width=8193),
            dict(height=8193),
            dict(width=0),
            dict(duration=1200.01),
            dict(duration=0.1),
            dict(duration=float("inf")),
        )
        for change in cases:
            facts = dict(base, **change)
            with patch.object(w, "inspect", return_value=facts):
                with self.assertRaisesRegex(ValueError, "source outside inspection bounds"):
                    w.media(self.p, self.root)
        self.assertEqual(len(w.media(self.p, self.root)), len(self.p["sources"]))

    def test_wrong_client(self):self.p["sources"][0]["client"]="other";self.invalid()
    def test_missing_rights(self):self.p["sources"][0]["private_edit"]=False;self.invalid()
    def test_paid_scope(self):self.p["usage"]="paid";self.invalid()
    def test_traversal(self):self.p["sources"][0]["file"]="../outside.mp4";self.invalid()
    def test_hash_mismatch(self):self.p["sources"][0]["sha256"]="wrong";self.invalid()
    def test_duplicate(self):self.p["concepts"][1]=self.p["concepts"][0];self.invalid()
    def test_overrun(self):self.p["concepts"][0]["cuts"][0]["out"]=20;self.invalid()
    def test_captions(self):self.p["concepts"][0]["cuts"][0]["speech"]=True;self.invalid()
    def test_caption_timing(self):self.p["concepts"][0]["cuts"][0]["captions"]=[{"text":"Hi","in":1,"out":6}];self.invalid()
    def test_overlay_width(self):self.p["concepts"][0]["cuts"][0]["overlay"]="x"*45;self.invalid()
    def test_performance_claim(self):self.p["concepts"][0]["evidence_status"]="measured";self.invalid()
    def test_stale_selection(self):
        s=self.sel();self.p["revision"]="another";self.assertRaises(ValueError,w.accept,self.p,s)
    def test_fixture_flag_cannot_authorize_normal_render(self):
        self.assertRaises(ValueError,w.accept,self.p,self.sel())
    def test_real_choice_required(self):
        self.p.pop("fixture");self.assertRaises(ValueError,w.accept,self.p,self.sel())
    def test_proof_not_approval(self):
        s=self.sel("internal-reviewer");s["decision"]="internal-technical-proof";self.assertRaises(ValueError,w.accept,self.p,s)
    def test_silent_caption_render(self):
        b=self.p["concepts"][0]["cuts"][0];b.update(sound="silent",speech=True,captions=[{"text":"Speech timing fixture","in":0,"out":1.2}]);s=self.sel();out=Path(self.tmp.name)/"out"
        result=w.render(self.p,s,self.root,out,fixture_mode=True);rec=w.read(result/"receipt.json")
        self.assertTrue(rec["last_decoded_frame"]>0);self.assertFalse(rec["publication_authorized"])
        self.assertEqual(result,w.render(self.p,s,self.root,out,fixture_mode=True))
        self.assertEqual(json.loads(subprocess.check_output([sys.executable,str(Path(w.__file__)),"dashboard-status",str(out)])),{"schema":1,"drafts_awaiting_review":1})
        (result/"contact.jpg").write_bytes(b"bad");self.assertRaisesRegex(ValueError,"drift",w.render,self.p,s,self.root,out,fixture_mode=True)
    def test_replay_refuses_incomplete_or_replaced_receipt(self):
        s=self.sel();out=Path(self.tmp.name)/"tamper";dest=w.render(self.p,s,self.root,out,fixture_mode=True);receipt=dest/"receipt.json";original=w.read(receipt)
        def reject(modify):
            r=copy.deepcopy(original);modify(r);w.save(receipt,r)
            with self.assertRaises(ValueError):w.render(self.p,s,self.root,out,fixture_mode=True)
            w.save(receipt,original)
        for name,fn in [
            ("empty inventory",lambda r:r.update(artifacts={})),
            ("omitted output claim",lambda r:r["artifacts"].pop("edit-list.json")),
            ("extra output",lambda r:r["artifacts"].update({"elsewhere":"bad"})),
            ("job id",lambda r:r.update(id="wrong")),
            ("proof presented as selected",lambda r:r.update(state="internal_technical_proof_not_selected_by_owner")),
            ("publishing",lambda r:r.update(publication_authorized=True)),
            ("missing publication marker",lambda r:r.pop("publication_authorized")),
            ("media digest",lambda r:r["media"].update(sha256="bad")),
            ("source id",lambda r:r["source_sha256"].clear())
        ]:
            with self.subTest(case=name):reject(fn)
        original_edl=(dest/"edit-list.json").read_bytes();w.save(dest/"edit-list.json",{"altered":True})
        reject(lambda r:r["artifacts"].update({"edit-list.json":w.sha(dest/"edit-list.json")}))
        (dest/"edit-list.json").write_bytes(original_edl)
        (dest/"plan.json").unlink()
        reject(lambda r:r["artifacts"].pop("plan.json"))
if __name__=="__main__":unittest.main()