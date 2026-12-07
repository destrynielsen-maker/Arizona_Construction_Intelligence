from datetime import date, datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

import collect


class MultiIssuerTests(unittest.TestCase):
    @patch("collect.read_arcgis")
    def test_phoenix_scopes_keep_each_layers_official_issue_day(self, read):
        config_path = Path(__file__).resolve().parents[1] / "source.json"
        phoenix = collect.load_json(config_path, {})
        residential = phoenix["layers"][1]
        read.side_effect = [
            [({
                "PER_NUM": "26011337", "PER_ISSUE_DATE": 1796194800000,
                "STREET_FULL_NAME": None, "PERMIT_NAME": "Commercial building",
                "PER_TYPE_DESC": "New Commercial", "PERMIT_STAT": "Issued",
            }, phoenix["source_url"])],
            [({
                "PERMIT_NUMBER": "CTR-102612083-S", "PERMIT_ISSUE_DATE": 1796169600000,
                "ADDRESS": None, "PERMIT_NAME": "Standard residence",
                "SCOPE": "Single Family Residence", "PERMIT_TYPE": "New Standard Home",
                "STATUS": "Issued",
            }, residential["source_url"])],
        ]

        issue_day = date(2026, 12, 2)
        rows = collect.pull(phoenix, issue_day, issue_day, collect.source_timezone(phoenix))
        home = rows["AZ:PHOENIX:CTR-102612083-S"]
        self.assertEqual(home["issue_date"], "2026-12-02")
        self.assertEqual(home["classification"], "SINGLE_FAMILY")
        self.assertTrue(home["source_url"].startswith(residential["source_url"]))
        self.assertEqual(rows["AZ:PHOENIX:26011337"]["issue_date"], "2026-12-02")

    @patch("collect.pull_layer")
    def test_tucson_scopes_reconcile_controls_and_reject_shared_ids(self, layer):
        config_path = Path(__file__).resolve().parents[1] / "source.json"
        sources = collect.load_json(config_path, {})["additional_sources"]
        tucson = next(source for source in sources if source["issuer"] == "Tucson")
        commercial, residential = tucson["layers"]
        first = {"AZ:TUCSON:TC-COM-0326-00301": {
            "permit_id": "TC-COM-0326-00301", "issue_date": "2026-11-24",
        }}
        second = {"AZ:TUCSON:TC-RES-1026-06076": {
            "permit_id": "TC-RES-1026-06076", "issue_date": "2026-11-24",
        }}
        start, end = date(2026, 11, 23), date(2026, 11, 27)
        layer.side_effect = [first, second]
        received = collect.pull(tucson, start, end, timezone.utc)
        self.assertEqual(received, first | second)
        self.assertEqual(
            [call.args[0]["source_url"] for call in layer.call_args_list],
            [commercial["source_url"], residential["source_url"]],
        )
        layer.side_effect = [first, second | first]
        with self.assertRaisesRegex(RuntimeError, "Duplicate official permit identity"):
            collect.pull(tucson, start, end, timezone.utc)
        layer.side_effect = [first, {}]
        with self.assertRaisesRegex(RuntimeError, "source control"):
            collect.pull(tucson, start, end, timezone.utc)

    def test_two_sources_keep_legacy_history_and_isolate_failure(self):
        first = {
            "state": "MT", "issuer": "First", "adapter": "csv", "id_field": "ID",
            "source_url": "https://first.example/report", "attribution": "City of First",
            "scope": "First issued records",
        }
        second = {
            **first, "issuer": "Second", "source_url": "https://second.example/report",
            "attribution": "City of Second", "scope": "Second issued records",
        }

        def permit(source, issued):
            return collect.normalize(source, source["source_url"], {"ID": "P-1"}, issued)

        def run(root, config, day, get_rows, acceptance=False):
            timestamp = datetime(2026, 12, day, 17, tzinfo=timezone.utc)
            with patch("collect.pull", side_effect=get_rows):
                return collect.run(
                    config, root / "data", root / "public", date(2026, 12, day),
                    acceptance=acceptance, timestamp=timestamp,
                )

        first_row = permit(first, date(2026, 12, 1))
        second_row = permit(second, date(2026, 12, 2))

        def healthy(config, *_):
            row = first_row if config["issuer"] == first["issuer"] else second_row
            return {row["key"]: row}

        with TemporaryDirectory() as directory:
            root = Path(directory)
            legacy = run(root, first, 1, healthy)
            self.assertEqual(legacy["issuer"], first["issuer"])
            config = {**first, "additional_sources": [second]}
            success = run(root, config, 2, healthy)["sources"]
            self.assertEqual([row["issuer"] for row in success], ["First", "Second"])
            self.assertEqual([row["retained_count"] for row in success], [1, 1])
            self.assertEqual([row["latest_official_record_date"] for row in success], ["2026-12-01", "2026-12-02"])

            def failure(source, *args):
                if source["issuer"] == "Second":
                    raise RuntimeError("source timeout")
                return healthy(source, *args)

            outcome = run(root, config, 3, failure)["sources"]
            self.assertEqual([record["status"] for record in outcome], ["successful", "failed"])
            self.assertEqual(outcome[1]["last_successful_refresh"], success[1]["last_successful_refresh"])
            self.assertEqual(outcome[1]["coverage_end"], "2026-12-02")
            public = root / "public"
            export = collect.load_json(public / "data" / "permits.json", {})["permits"]
            self.assertEqual(len(export), 2)
            self.assertEqual({row["key"] for row in export}, {"MT:FIRST:P-1", "MT:SECOND:P-1"})
            histories = {row["issuer"]: row for row in export}
            self.assertEqual(histories["First"]["first_observed_at"], legacy["last_attempt_at"])
            self.assertEqual(histories["Second"]["last_observed_at"], success[1]["last_attempt_at"])
            self.assertEqual([row["revisions"] for row in export], [[], []])
            feed = ET.parse(public / "feeds" / "new-construction.xml")
            self.assertEqual({node.text for node in feed.findall("./channel/item/guid")},
                             {"MT:FIRST:P-1", "MT:SECOND:P-1"})
            with self.assertRaisesRegex(RuntimeError, "Official collection failed for Second"):
                run(root, config, 4, failure, acceptance=True)
            self.assertEqual(collect.load_json(public / "data" / "permits.json", {})["permits"], export)
