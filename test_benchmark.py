"""Explicitly simulated observations. Do not use as a real review."""
import unittest


def findings():
    return {key:dict(at_ms=i*150, decision="pass", reason=reason) for i,(key,reason) in enumerate({
        "emotion":"The first silhouette raises a specific question.",
        "story":"The second shot makes the comparison clear.",
        "rhythm":"A beat remains after the outline resolves.",
        "voice":"No quote or invented endorsement appears.",
        "b_roll":"The close view explains the edge.",
        "captions":"The short label clears the subject.",
        "branding":"The study contains only geometric artwork.",
        "mix":"No audible jump at the second cut.",
        "cta":"The final question asks for observation only.",
        "rights":"The diagnostic study uses generated shapes."
    }.items())}


class Benchmark(unittest.TestCase):
    def test_blind_pair_against_same_inputs_and_correction(self):
        from benchmark import compare
        rows=[dict(job=str(i), cleared=True, blind=True, source_sha256=str(i)*64,
                   brief_sha256="a"*64, correction_sha256="b"*64,
                   manual_minutes=20, assisted_minutes=13, wait_minutes=9,
                   preference="tie", critical_defects=0, matched=True,
                   manual_sha256=str(i+3)*64, assisted_sha256=str(i+6)*64)
              for i in range(3)]
        self.assertEqual(compare(rows)["median_saving_pct"],35)
        self.assertTrue(compare(rows)["candidate"])
        rows[1]["critical_defects"]=1
        self.assertFalse(compare(rows)["candidate"])
        rows[1]["matched"]=False
        with self.assertRaises(ValueError): compare(rows)
        with self.assertRaises(ValueError): compare(rows[:1])

    def test_technical_pass_never_covers_a_failing_mix(self):
        from benchmark import creative
        report=findings()
        report["mix"]["decision"]="revise"
        with self.assertRaises(ValueError): creative(report,2200)

    def test_missing_denominator_and_paid_mismatch_held(self):
        from benchmark import comparable
        base=dict(post="post-a", render_sha256="a"*64, account="test-a", format="short",
                  seconds=15, distribution="organic", age_days=7, metric="saves",
                  value=2, views=20, retention=None)
        b=dict(base,post="post-b",render_sha256="b"*64,value=0)
        self.assertEqual(comparable(base,b),(.1,0))
        for change in (dict(views=None),dict(views=0),dict(distribution="paid"),dict(age_days=30),
                       dict(seconds=60),dict(render_sha256=None),dict(metric="retention")):
            with self.assertRaises(ValueError):comparable(base,dict(b,**change))
