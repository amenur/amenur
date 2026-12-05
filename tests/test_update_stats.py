import json
import re
import tempfile
import unittest
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from scripts import update_stats as us


class TestRollbackDetection(unittest.TestCase):
    def setUp(self) -> None:
        cfg = json.loads((Path(__file__).resolve().parent.parent / "config.json").read_text(encoding="utf-8"))
        self.pr_rx = [re.compile(p, re.IGNORECASE) for p in cfg["rollback_pr_patterns"]]
        self.commit_rx = [re.compile(p, re.IGNORECASE) for p in cfg["rollback_commit_patterns"]]
        self.labels = {l.lower() for l in cfg["rollback_labels"]}

    def test_detects_revert_pr_title_branch_and_label(self) -> None:
        self.assertTrue(us.is_rollback_pr({"title": 'Revert "feat: add billing"', "headRefName": "main"}, self.pr_rx, self.labels))
        self.assertTrue(us.is_rollback_pr({"title": "fix: restore state", "headRefName": "rollback/v2"}, self.pr_rx, self.labels))
        self.assertTrue(
            us.is_rollback_pr(
                {"title": "fix: undo deploy", "headRefName": "hotfix", "labels": {"nodes": [{"name": "Rollback"}]}},
                self.pr_rx,
                self.labels,
            )
        )

    def test_ignores_db_rollback_false_positive(self) -> None:
        self.assertFalse(
            us.is_rollback_pr(
                {"title": "fix: ensure db.rollback() on exception", "headRefName": "fix/db-error"},
                self.pr_rx,
                self.labels,
            )
        )
        self.assertFalse(us.is_rollback_commit("fix: call session.rollback() when query fails", self.commit_rx))

    def test_detects_revert_commit_subject(self) -> None:
        self.assertTrue(us.is_rollback_commit('Revert "fix: route new asset launcher"', self.commit_rx))
        self.assertTrue(us.is_rollback_commit("Rollback production config", self.commit_rx))
        self.assertFalse(us.is_rollback_commit("feat(factory): add regression test check", self.commit_rx))


class TestSummaryAndSvg(unittest.TestCase):
    def test_summarize_excludes_repos_with_rollbacks_and_sorts(self) -> None:
        audited = [
            {"name": "beta", "is_private": False, "language": "Rust", "merged_prs": 8, "rollbacks": 0, "zero_rollback": True},
            {"name": "alpha", "is_private": True, "language": "Python", "merged_prs": 50, "rollbacks": 0, "zero_rollback": True},
            {"name": "dirty", "is_private": True, "language": "TS", "merged_prs": 20, "rollbacks": 1, "zero_rollback": False},
        ]
        summary = us.summarize_stats("amenur", audited)
        self.assertEqual(summary["totals"]["total_merged_prs"], 78)
        self.assertEqual(summary["totals"]["zero_rollback_merged_prs"], 58)
        self.assertEqual(summary["totals"]["clean_repos"], 2)
        self.assertEqual(summary["totals"]["repos_with_rollbacks"], 1)
        self.assertEqual([r["name"] for r in summary["zero_rollback_ranking"]], ["alpha", "beta"])

    def test_generated_svgs_are_valid_xml(self) -> None:
        stats = us.summarize_stats(
            "amenur",
            [
                {"name": "facturey", "is_private": True, "language": "Python", "merged_prs": 62, "rollbacks": 0, "zero_rollback": True},
                {"name": "AIL_Helper", "is_private": False, "language": "Rust", "merged_prs": 8, "rollbacks": 0, "zero_rollback": True},
            ],
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            us.write_outputs(root, stats, max_repos=7)
            badge = json.loads((root / "data" / "badge.json").read_text(encoding="utf-8"))
            self.assertEqual(badge["schemaVersion"], 1)
            self.assertIn("70", badge["message"])
            for theme in ("dark", "light"):
                hero_text = (root / "assets" / f"hero-{theme}.svg").read_text(encoding="utf-8")
                self.assertTrue(ET.fromstring(hero_text).tag.endswith("svg"))
                self.assertIn("70 merged PRs", hero_text)
                self.assertIn("Engineer · builder of things that work", hero_text)

                svg_text = (root / "assets" / f"zero-rollback-{theme}.svg").read_text(encoding="utf-8")
                tree = ET.fromstring(svg_text)
                self.assertTrue(tree.tag.endswith("svg"))
                self.assertIn("facturey", svg_text)
                self.assertIn("AIL_Helper", svg_text)

                act_text = (root / "assets" / f"activity-{theme}.svg").read_text(encoding="utf-8")
                self.assertTrue(ET.fromstring(act_text).tag.endswith("svg"))
                self.assertIn("Contributions", act_text)

    def test_activity_window_streak_and_peak(self) -> None:
        today = datetime(2026, 12, 4, tzinfo=timezone.utc)
        counts = Counter({"2026-12-02": 3, "2026-12-03": 12, "2026-12-04": 5, "2026-11-28": 20})
        act = us.build_activity_window(counts, today, days=30)
        self.assertEqual(act["total_commits"], 40)
        self.assertEqual(act["active_days"], 4)
        self.assertEqual(act["current_streak_days"], 3)
        self.assertEqual(act["peak_commits"], 20)
        self.assertEqual(act["peak_date"], "2026-11-28")


if __name__ == "__main__":
    unittest.main()
