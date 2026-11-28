import os
import sys
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from score import score_all  # noqa: E402

REF = datetime(2026, 11, 28, tzinfo=timezone.utc)
THRESHOLDS = {"stale_push_days": 365, "dead_no_release_days": 180,
              "core": 75, "stable": 55, "emerging": 35, "imported_by_core": 1000}
WEIGHTS = {"imported_by": 30, "stars": 10, "contributors": 15, "activity": 15,
           "releases": 10, "issues": 10, "vulnerabilities": 10}
APP_WEIGHTS = {"imported_by": 0, "stars": 30, "contributors": 20, "activity": 20,
               "releases": 15, "issues": 15, "vulnerabilities": 0}


def item(module="example.com/x", **gh):
    base = {
        "stars": 10000, "forks": 1000, "open_issues": 10, "contributors": 300,
        "commits_52w": 500, "weeks_with_commits": 50, "archived": False,
        "license": "MIT", "created_at": (REF - timedelta(days=3650)).isoformat(),
        "pushed_at": (REF - timedelta(days=3)).isoformat(),
        "latest_release": "v1.0.0",
        "latest_release_at": (REF - timedelta(days=30)).isoformat(),
        "error": None,
    }
    base.update(gh)
    return {"module": module, "repo": "owner/repo", "category": "http",
            "github": base,
            "usage": {"imported_by": 50000, "usage_path": module},
            "proxy": {}, "osv": {"osv_count": 0}}


class TestScore(unittest.TestCase):
    def test_healthy_is_core(self):
        [r] = score_all([item()], THRESHOLDS, WEIGHTS, ref=REF)
        self.assertEqual(r["tier"], "core")
        self.assertGreaterEqual(r["score"], 75)

    def test_archived_is_discarded(self):
        [r] = score_all([item(archived=True)], THRESHOLDS, WEIGHTS, ref=REF)
        self.assertEqual(r["tier"], "descartado")
        self.assertIn("archivado", r["reasons"])
        self.assertIsNone(r["score"])

    def test_stale_low_usage_is_discarded(self):
        stale = (REF - timedelta(days=800)).isoformat()
        it = item(pushed_at=stale, latest_release=None)
        it["usage"]["imported_by"] = 10
        [r] = score_all([it], THRESHOLDS, WEIGHTS, ref=REF)
        self.assertEqual(r["tier"], "descartado")
        self.assertTrue(any("sin push" in x for x in r["reasons"]))

    def test_high_usage_stale_is_not_discarded(self):
        stale = (REF - timedelta(days=900)).isoformat()
        [r] = score_all([item(pushed_at=stale)], THRESHOLDS, WEIGHTS, ref=REF)
        self.assertNotEqual(r["tier"], "descartado")
        self.assertTrue(r["raw_flags"]["maintenance_low"])

    def test_missing_license_is_discarded(self):
        [r] = score_all([item(license=None)], THRESHOLDS, WEIGHTS, ref=REF)
        self.assertEqual(r["tier"], "descartado")
        self.assertIn("sin licencia", r["reasons"])

    def test_low_usage_does_not_reach_core(self):
        low = item(stars=50, contributors=2, commits_52w=2, open_issues=40)
        low["usage"]["imported_by"] = 3
        [r] = score_all([low], THRESHOLDS, WEIGHTS, ref=REF)
        self.assertNotEqual(r["tier"], "core")

    def test_app_uses_app_weights(self):
        it = item()
        it["kind"] = "app"
        it["usage"]["imported_by"] = None
        [r] = score_all([it], THRESHOLDS, WEIGHTS, ref=REF, weights_app=APP_WEIGHTS)
        self.assertEqual(r["kind"], "app")
        self.assertEqual(r["score_parts"]["imported_by"], 0)
        self.assertGreaterEqual(r["score"], 75)

    def test_discarded_keeps_metrics(self):
        [r] = score_all([item(archived=True)], THRESHOLDS, WEIGHTS, ref=REF)
        self.assertEqual(r["metrics"]["stars"], 10000)


if __name__ == "__main__":
    unittest.main()
