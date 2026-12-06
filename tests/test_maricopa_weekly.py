from datetime import date
from io import BytesIO
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from maricopa_weekly import HEADERS, parse_report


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
