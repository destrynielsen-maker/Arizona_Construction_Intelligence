from datetime import date
from email.message import Message
from io import BytesIO
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

import collect


CONFIG_PATH = Path(__file__).resolve().parents[1] / "source.json"
SOURCE = next(source for source in collect.load_json(CONFIG_PATH, {})["additional_sources"]
              if source["issuer"] == "Scottsdale")
DAY = date(2026, 12, 4)
HEADER = b"Permit,IssueDate,PermitType,Census,Units,Address,Subdivision,Valuation,Builder\n"
ACTIVE = b"324479,12/4/2026 12:00:00 AM,SFR-SINGLE FAMILY ATTACHED,102,1,100 MAIN ST,Example,150000,Example Homes - 4801234567\n"
PENDING = b"324469,12/4/2026 12:00:00 AM,SFR-CUSTOM IN SUBDIVISION,101,1,200 MAIN ST,Example,150000,Example Homes\n"
ACCESSORY = b"324427,12/4/2026 12:00:00 AM,SFR-DETACH STRUCTURE,101,1,300 MAIN ST,Example,10000,Example Homes\n"
BLANK_TYPE = b"324466,12/4/2026 12:00:00 AM,,101,1,,,0,\n"


def response(payload, content_type="text/csv"):
    stream = BytesIO(payload)
    stream.headers = Message()
    stream.headers["Content-Type"] = content_type
    return stream


def detail(permit, status, permit_type, address, issued="12/4/2026"):
    values = {
        "Permit Number": permit, "Status": status, "Issued": issued, "Permit Type": permit_type,
        "Address": address,
    }
    html = "".join(f'<div class="label">{label}</div><div class="value"><b>{value}</b></div>'
                   for label, value in values.items())
    return response(html.encode(), "text/html")


class ScottsdaleIssuedTests(unittest.TestCase):
    @patch("collect.request")
    def test_cross_checks_issue_and_filters_pending_or_accessory_rows(self, request):
        request.side_effect = (
            response(HEADER + ACTIVE + PENDING + ACCESSORY + BLANK_TYPE),
            detail("324479", "ACTIVE", "SFR-SINGLE FAMILY ATTACHED", "100 MAIN ST"),
            detail("324469", "PENDING", "SFR-CUSTOM IN SUBDIVISION", "200 MAIN ST"),
        )
        rows = collect.pull(SOURCE, DAY, DAY, collect.source_timezone(SOURCE))
        row = rows["AZ:SCOTTSDALE:324479"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(row["issue_date"], "2026-12-04")
        self.assertEqual(row["source_status"], "ACTIVE")
        self.assertEqual(row["contractor"], "Example Homes")
        self.assertTrue(row["source_url"].endswith("/Details/324479"))
        self.assertEqual(request.call_count, 3)

    @patch("collect.request")
    def test_mismatched_detail_aborts_collection(self, request):
        request.side_effect = (
            response(HEADER + ACTIVE),
            detail("324479", "ACTIVE", "SFR-SINGLE FAMILY ATTACHED", "100 MAIN ST", "12/3/2026"),
        )
        with self.assertRaisesRegex(RuntimeError, "report and detail disagree"):
            collect.pull(SOURCE, DAY, DAY, collect.source_timezone(SOURCE))

    def test_empty_csv_is_distinct_from_denial_and_duplicate_rows(self):
        timezone = collect.source_timezone(SOURCE)
        with patch("collect.request", Mock(return_value=response(HEADER))):
            self.assertEqual(collect.pull(SOURCE, DAY, DAY, timezone), {})
        with patch("collect.request", Mock(return_value=response(b"Forbidden", "text/html"))):
            with self.assertRaisesRegex(RuntimeError, "did not return a CSV"):
                collect.pull(SOURCE, DAY, DAY, timezone)
        with patch("collect.request", Mock(return_value=response(HEADER + ACTIVE + ACTIVE))):
            with self.assertRaisesRegex(RuntimeError, "duplicate permit"):
                collect.pull(SOURCE, DAY, DAY, timezone)
