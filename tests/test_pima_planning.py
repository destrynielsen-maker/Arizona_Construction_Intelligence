import json
from pathlib import Path
import unittest

import pima_planning


class PimaPlanningIntakeTests(unittest.TestCase):
    def setUp(self):
        source = Path(__file__).parents[1] / "data" / "pima-county-planning-intake.json"
        self.intake = json.loads(source.read_text(encoding="utf-8"))

    def test_official_planning_control_and_repeat(self):
        snapshot = pima_planning.verified_snapshot(self.intake)
        [case] = snapshot["observations"]
        self.assertEqual((case["case_id"], case["agenda_date"], case["record_kind"], case["milestone"]),
                         ("P26SP00002", "2026-12-09", "planning", "Hearing listed"))
        self.assertEqual(case["proposed_dwelling_units"], 17)
        self.assertEqual(len(snapshot["reviewed_agenda_dates"]), 3)
        self.assertEqual(snapshot["source_health"]["status"], "manual")
        self.intake["reports"] *= 2
        self.assertEqual(pima_planning.verified_snapshot(self.intake), snapshot)
        page = pima_planning.render_reader(snapshot)
        self.assertIn("P26SP00002", page)
        self.assertIn(case["official_staff_report_url"], page)

    def test_conflicting_same_date_and_unverified_source_are_rejected(self):
        clean = pima_planning.verified_snapshot(self.intake)
        current = self.intake["reports"][-1]
        changed = {**current, "cases": [{**current["cases"][0], "proposed_dwelling_units": 18}]}
        self.intake["reports"].append(changed)
        with self.assertRaisesRegex(ValueError, "Conflicting reviewed agenda"):
            pima_planning.verified_snapshot(self.intake)
        self.intake["reports"].pop()
        current["cases"][0]["official_staff_report_url"] = "https://example.com/report#page=9"
        with self.assertRaisesRegex(ValueError, "linked County PDF"):
            pima_planning.verified_snapshot(self.intake)
        self.assertEqual(clean["observations"][0]["proposed_dwelling_units"], 17)
