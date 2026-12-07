"""Synthetic checks; no network or actual professor pages."""

import json
import unittest
from pathlib import Path

from crawling.discover import (
    Intent,
    MockProvider,
    MockScorer,
    discover,
    official_school,
)

ROOT = Path(__file__).parent


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT / "sample_input.json").read_text(encoding="utf-8"))
        self.intent = Intent.from_json(self.data)
        self.provider = MockProvider(ROOT / "mock_web.json")
        self.scorer = MockScorer(ROOT / "mock_web.json")

    def test_eight_schools_and_ninth_candidate_after_expansion(self):
        report = discover(self.intent, self.provider, self.provider, self.scorer)
        self.assertEqual(len(report.completed_first_pass), 16)
        self.assertEqual(len(report.candidates), 9)
        self.assertEqual(report.stop_reason, "target_candidates_reached")
        self.assertTrue(any("iris-fong" in c.profile_url for c in report.candidates))
        self.assertEqual(report.pages["CUHK"], 2)  # directory -> personal page
        self.assertEqual(sum(self.scorer.calls.values()), len(report.evaluated))
        self.assertEqual(self.scorer.calls[("CUHK", "Bob Lee")], 1)
        self.assertFalse(any(c.name in {"Bob Lee", "Kira Ng"} for c in report.candidates))  # 75 is excluded
        self.assertGreater(report.candidates[0].match_score, 75)
        self.assertEqual(report.candidates[0].name, "Jeff Ma")
        self.assertNotIn("expand_2", report.queries)  # stop after the expanded batch reaches nine

    def test_budget_cut_is_not_called_complete(self):
        report = discover(self.intent, self.provider, self.provider, self.scorer, max_queries=8)
        self.assertEqual(report.stop_reason, "budget_exhausted_incomplete")
        self.assertEqual(len(report.completed_first_pass), 8)

    def test_search_relevance_is_not_the_match_threshold(self):
        report = discover(self.intent, self.provider, self.provider, self.scorer)
        # Search relevance ranks/discovers; admission uses only the separate match score.
        self.assertTrue(all(c.match_score is not None and c.match_score > 75 for c in report.candidates))
        self.assertTrue(all(c.relevance_score >= 0 for c in report.evaluated))

    def test_official_domain_spoofing_and_exclusions(self):
        self.assertIsNone(official_school("https://hku.hk.evil.example/faculty"))
        self.assertIsNone(official_school("http://www.hku.hk/faculty"))
        self.assertEqual(official_school("https://cs.hku.hk/profile"), "HKU")
        page = "<h1>Test Person</h1><p>Professor</p><h2>Research Interests</h2><p>Biomedical imaging and portfolio allocation.</p>"
        from crawling.discover import inspect_page
        candidate, _, status = inspect_page("https://www.hku.hk/synthetic-fixture/test", page, self.intent)
        self.assertIsNone(candidate)
        self.assertEqual(status, "excluded_topic")

    def test_only_confirmed_experience_can_enter_and_experience_only_needs_terms(self):
        self.data["questions"] = []
        with self.assertRaisesRegex(ValueError, "experience_search_terms"):
            Intent.from_json(self.data)
        self.data["experience_search_terms"] = "portfolio risk metrics"
        intent = Intent.from_json(self.data)
        self.assertIn("portfolio risk metrics", intent.query("HKU", "initial_a"))
        self.data["selected_experiences"][0]["confirmed"] = False
        with self.assertRaisesRegex(ValueError, "confirmed"):
            Intent.from_json(self.data)


if __name__ == "__main__":
    unittest.main()
