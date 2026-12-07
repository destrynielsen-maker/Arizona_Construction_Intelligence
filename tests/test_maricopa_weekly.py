from datetime import date
from io import BytesIO
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from maricopa_weekly import HEADERS, parse_report, read_weekly_reports


def workbook_rows(*rows):
    sheet = ET.Element("worksheet")
    contents = ET.SubElement(sheet, "sheetData")
    for number, facts in enumerate(rows, 1):
        row = ET.SubElement(contents, "row", r=str(number))
        for column, value in facts.items():
            cell = ET.SubElement(row, "c", {"r": column + str(number), "t": "inlineStr"})
            text = ET.SubElement(ET.SubElement(cell, "is"), "t")
            text.text = value

    data = BytesIO()
    with ZipFile(data, "w") as workbook:
        workbook.writestr("xl/workbook.xml", """
            <workbook xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
              <sheets><sheet name="PND Issued Permits Weekly" r:id="rId1" /></sheets>
            </workbook>
        """)
        workbook.writestr("xl/_rels/workbook.xml.rels",
                          '<Relationships><Relationship Id="rId1" Target="worksheets/sheet1.xml" /></Relationships>')
        workbook.writestr("xl/worksheets/sheet1.xml", ET.tostring(sheet))
    return data.getvalue()


class MaricopaWeeklyTests(unittest.TestCase):
    published = date(2026, 11, 30)
    title = {"A": "PND Issued Permits Weekly 11/23/2026 - 11/29/2026"}
    first = {
        "A": "Building (Residential)", "B": "Production", "C": "BLDR2606718",
        "D": "46349.75", "E": "SINGLE FAMILY RESIDENCE // PLAN 5078",
        "J": "Example jobsite", "I": "1",
    }

    def test_civil_issue_date_and_primary_work_scope(self):
        accessory = {**self.first, "C": "BLDR2606719", "E": "SFR WITH ATTACHED ADU"}
        standard_plan = {**self.first, "A": "Standard Plan", "C": "BLDR2606720"}
        payload = workbook_rows(self.title, HEADERS, self.first, accessory, standard_plan)
        rows, start, end = parse_report(payload, self.published)
        self.assertEqual((start, end), (date(2026, 11, 23), date(2026, 11, 29)))
        self.assertEqual([(row["permit_number"], row["issue_date"]) for row in rows],
                         [("BLDR2606718", "2026-11-23")])

    def test_rejects_received_date_header_and_duplicate_permit(self):
        header = {**HEADERS, "D": "Permit Application Date"}
        with self.assertRaisesRegex(ValueError, "issued permit IDs and dates"):
            parse_report(workbook_rows(self.title, header, self.first), self.published)
        with self.assertRaisesRegex(ValueError, "duplicate official permit number"):
            parse_report(workbook_rows(self.title, HEADERS, self.first, self.first), self.published)

    def test_report_title_allows_an_unpadded_day(self):
        title = {"A": "PND Issued Permits Weekly 11/30/2026 - 12/6/2026"}
        row = {**self.first, "D": "12/4/2026"}
        records, start, end = parse_report(workbook_rows(title, HEADERS, row), date(2026, 12, 7))
        self.assertEqual((start, end), (date(2026, 11, 30), date(2026, 12, 6)))
        self.assertEqual(records[0]["issue_date"], "2026-12-04")

    def test_historical_archive_duplicates_do_not_mask_latest_issues(self):
        labels = {
            "November 30, 2026": ("6567",),
            "November 23, 2026": ("6566",),
            "September 25, 2023": ("5702", "5703"),
        }
        records = {
            "6566": workbook_rows(
                {"A": "PND Issued Permits Weekly 11/16/2026 - 11/22/2026"},
                HEADERS, {**self.first, "C": "BLDR2607904", "D": "11/16/2026"},
            ),
            "6567": workbook_rows(self.title, HEADERS, self.first),
        }

        def fetch(url):
            if url.endswith("AMID=128"):
                response = BytesIO("".join(
                    f'<a href="/Archive.aspx?ADID={item}">Weekly Permit Activity Report {day}</a>'
                    for day, ids in labels.items() for item in ids
                ).encode("utf-8"))
            else:
                response = BytesIO(records[url.split("ADID=")[1]])
            response.geturl = lambda: url
            return response

        index = "https://www.maricopa.gov/Archive.aspx?AMID=128"
        start, end = date(2026, 11, 7), date(2026, 12, 6)
        rows, coverage = read_weekly_reports(index, fetch, start, end)
        self.assertEqual([row["permit_number"] for row, _ in rows], ["BLDR2607904", "BLDR2606718"])
        self.assertEqual(coverage, (date(2026, 11, 16), date(2026, 11, 29)))
        labels["November 30, 2026"] = ("6567", "7000")
        with self.assertRaisesRegex(ValueError, "competing workbook links for a selected release"):
            read_weekly_reports(index, fetch, start, end)
