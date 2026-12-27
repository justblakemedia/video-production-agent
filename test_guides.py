"""Exercise the pinned packets and the mapping used by the pass gate."""
import unittest
import benchmark
import host_route as route


class Guides(unittest.TestCase):
    def guide(self, key):
        spec = route.texts([key])[key]
        return (route.ROOT/spec["path"]).read_text().casefold()

    def test_editor_timing_and_supported_edits(self):
        text = self.guide("editing")
        for phrase in ("in medias res", "1–2", "3–4", "hook-retain-reward", "progress",
                       "pattern interrupt", "j-cut", "l-cut", "0.15–0.35", "cut on action", "outro"):
            self.assertIn(phrase, text)

    def test_review_contract_covers_both_rubrics(self):
        text = self.guide("qa")
        self.assertEqual(len(benchmark.TRACE_MAP), 7)
        self.assertEqual({k for keys in benchmark.TRACE_MAP.values() for k in keys},
                         set(benchmark.DIMENSIONS))
        for key, names in benchmark.TRACE_MAP.items():
            self.assertIn("| "+key+" | "+", ".join(names)+" |", text)
        for phrase in ("delay", "confusion", "irrelevance", "disinterest",
                       "muted first frame", "sag", "brand kit"):
            self.assertIn(phrase, text)

    def test_research_evidence_tags(self):
        text = self.guide("research")
        for phrase in ("hook format", "visual framing", "topic angle", "pacing", "payoff",
                       "outlier", "attribut", "retention", "lift"):
            self.assertIn(phrase, text)
