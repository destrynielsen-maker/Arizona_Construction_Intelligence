from datetime import date
from pathlib import Path
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import collect


class MesaSocrataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        all_sources = collect.load_json(Path(__file__).resolve().parents[1] / "source.json", {})
        mesa = next(source for source in all_sources["additional_sources"] if source["issuer"] == "Mesa")
        homes, commercial, apartments, attached = mesa["layers"]
        cls.apartments = {**mesa, **apartments, "layers": []}
        cls.attached = {**mesa, **attached, "layers": []}
        cls.mesa = {**mesa, **homes, "layers": []}
        cls.commercial = {**mesa, **commercial, "layers": []}
        cls.start = date(2026, 11, 23)
        cls.end = date(2026, 12, 5)
        cls.first = {
            "rowid": "first-source-id",
            "permit_number": "PMT26-20680",
            "issued_date": "2026-12-03T00:00:00.000",
            "type_of_work": "Single Family (Detached)",
            "status": "Issued",
            "number_of_dwellings": "1",
        }
        cls.second = {
            **cls.first,
            "rowid": "second-source-id",
            "permit_number": "PMT26-20101",
            "issued_date": "2026-11-25T00:00:00.000",
        }

    @patch("collect.socrata")
    def test_pages_sparse_fields_and_scoped_official_reference(self, api):
        config = {**self.mesa, "page_size": 1}
        api.side_effect = [[{"total": "2"}], [self.first], [self.second], [{"total": "2"}]]
        output = collect.pull(config, self.start, self.end, collect.source_timezone(config))
        collect.check_controls(config, output, self.start, self.end)
        self.assertEqual(list(output), ["AZ:MESA:PMT26-20680", "AZ:MESA:PMT26-20101"])
        record = output["AZ:MESA:PMT26-20680"]
        self.assertEqual(record["issue_date"], "2026-12-03")
        self.assertEqual(record["classification"], "SINGLE_FAMILY")
        self.assertEqual(record["units"], 1)
        self.assertIsNone(record["contractor"])
        calls = [call.kwargs for call in api.call_args_list]
        self.assertEqual([call["$offset"] for call in calls[1:3]], [0, 1])
        self.assertEqual(calls[1]["$order"], "rowid ASC")
        self.assertIn("issued_date < '2026-12-06T00:00:00'", calls[0]["$where"])
        self.assertIn("new_residential_permit = 'Y'", calls[0]["$where"])
        evidence = parse_qs(urlparse(record["source_url"]).query)
        self.assertEqual(evidence["permit_number"], ["PMT26-20680"])
        self.assertNotIn("applicant", evidence["$select"][0])

    @patch("collect.socrata")
    def test_duplicate_source_page_or_changing_count_is_rejected(self, api):
        config = {**self.mesa, "page_size": 1}
        api.side_effect = [[{"total": "2"}], [self.first], [self.first]]
        with self.assertRaisesRegex(RuntimeError, "row identifiers"):
            collect.read_socrata(config, self.start, self.end)
        api.side_effect = [[{"total": "1"}], [self.first], [{"total": "2"}]]
        with self.assertRaisesRegex(RuntimeError, "count changed"):
            collect.read_socrata(config, self.start, self.end)

    @patch("collect.socrata")
    def test_commercial_requires_full_primary_building(self, api):
        descriptions = {
            "PMT26-08579": "Development of new 25,619 SF office bldg. Scope includes interior fit out.",
            "PMT26-08156": "New shell warehouse building. Tenant improvement will be a future permit.",
            "PMT26-14315": "New parish office building with a courtyard and covered canopy.",
            "PMT26-09976": "Underground and foundation only. New office building.",
            "PMT26-13328": "New foundation and canopy for a separate modular office building.",
            "TEST-TI": "Interior tenant improvement in an existing office building.",
            "TEST-PARTIAL": "New office building. Scope limited to concrete footings.",
            "TEST-TEMP": "New temporary modular office building.",
            "TEST-UTILITY": "New warehouse building. This permit is limited to under-slab utility connections.",
            "TEST-FINISH": "New mixed-use office building. Tenant finish only for ground-floor unit.",
            "TEST-FITOUT": "New office building tenant fit-out only.",
            "TEST-PANELS": "New office building. This permit covers only installation of the exterior tilt panels.",
            "TEST-CANOPY": "New office building. This permit is for the canopy only.",
            "TEST-UNDERGROUND": "New office building underground only.",
            "TEST-FACADE": "New office building facade replacement only.",
        }
        records = [
            {
                "rowid": str(index),
                "permit_number": permit,
                "issued_date": "2026-12-03T00:00:00.000",
                "type_of_work": "Commercial/Industrial Projects",
                "description_of_work": description,
                "status": "Issued",
            }
            for index, (permit, description) in enumerate(descriptions.items())
        ]
        count = [{"total": str(len(records))}]
        api.side_effect = [count, records, count]
        result = collect.pull(self.commercial, self.start, self.end, collect.source_timezone(self.commercial))
        collect.check_controls(self.commercial, result, self.start, self.end)
        self.assertEqual(
            {row["permit_id"]: row["classification"] for row in result.values()},
            {permit: "COMMERCIAL" for permit in ("PMT26-08579", "PMT26-08156", "PMT26-14315")},
        )

    def test_mesa_structural_evidence_and_partial_work(self):
        apartment = ("New development of a 5-story, 36-unit, 64,594 gross SF (50,813 net SF), "
                     "type III-A construction, R-2 occupancy multifamily apartment building with site improvements.")
        hotel = ("New development of a 4-story, 103-unit, 54,770 SF, type V-A construction, "
                 "R-1, A-2, A-3, B and S-1 occupancy Candlewood suites hotel.")
        home = "New single-story custom home with 3063 SF livable and 1335 SF non-livable."
        for source, valid in ((self.apartments, apartment), (self.commercial, hotel), (self.attached, home)):
            descriptions = [
                valid, "", "Site submittal for 54 unit Townhomes.", "Rebuild from fire. " + valid,
                valid + " Scope limited to foundations.", valid + " Foundation only.",
                valid + " Work restricted to utilities.", valid + " Detached ADU."
            ]
            rows = [({"description_of_work": d}, "source") for d in descriptions]
            self.assertEqual(collect.filter_by_patterns(source, rows), [rows[0]])
        site = "https://data.mesaaz.gov/resource/dzpk-hxfb.json"
        raw = dict.fromkeys(collect.configured_fields(self.apartments))
        raw.update(permit_number="PMT26-11181", description_of_work=apartment)
        day = date(2026, 10, 19)
        row = collect.normalize(self.apartments, site, raw, day)
        self.assertEqual((row["classification"], row["units"]), ("MULTIFAMILY", 36))
        with self.assertRaisesRegex(RuntimeError, "Conflicting"):
            collect.normalize(self.apartments, site, {**raw, "number_of_dwellings": "54"}, day)
        with self.assertRaisesRegex(RuntimeError, "Ambiguous"):
            collect.normalize(self.apartments, site, {**raw, "description_of_work": apartment + " Other 18 units."}, day)
        raw.update(permit_number="PMT26-11246", description_of_work=hotel)
        hotel_row = collect.normalize(self.commercial, site, raw, day)
        self.assertEqual((hotel_row["classification"], hotel_row["units"]), ("COMMERCIAL", None))
