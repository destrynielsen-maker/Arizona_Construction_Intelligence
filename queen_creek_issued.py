"""Read the Town of Queen Creek Building Safety's signed-out issued report."""

from collections import Counter
from datetime import date, datetime
from html.parser import HTMLParser
from http.cookiejar import CookieJar
from io import BytesIO
import re
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, Request, build_opener
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

from maricopa_weekly import clean, issue_date, sheet_rows, worksheet


ROOT = "https://aca-prod.accela.com/QC/Report/"
QUERY = "module=Permits&reportID=31206&reportType=LINK_REPORT_LIST"
FORM_URL = f"{ROOT}ReportParameter.aspx?{QUERY}"
REPORT_URL = f"{ROOT}ShowReport.aspx?{QUERY}"
MAX_HTML = 250_000
MAX_REPORT = 2_000_000
SHEET_NAME = "BuildingSafetyPermitsIssued_V2"
TITLE = re.compile(
    r"Building Safety Permits Issued (\d{1,2}/\d{1,2}/\d{4}) through (\d{1,2}/\d{1,2}/\d{4})"
)
HEADERS = {
    "A": "RECORD STATUS", "C": "RECORD ID", "D": "RECORD TYPE", "E": "ISSUED DATE",
    "F": "JOB VALUE", "G": "CONST TYPE CODE", "H": "DESCRIPTION", "I": "ADDR FULL LINE",
    "J": "COUNTY", "M": "SUBDIVISION",
}
NUMBER = re.compile(r"B\d{2}-\d+")
PHASE_OR_REWORK = re.compile(
    r"\b(?:slab|foundation|grading|demolition|demo|fence|electrical)\W+only\b|"
    r"^(?:revision|renewal|detached (?:(?:guest house|casita|adu)|garage)|"
    r"tenant improvement|remodel|addition|pool|fence only)\b",
    re.IGNORECASE,
)
MULTIFAMILY = re.compile(r"\b(?:building\s+\d+|duplex|triplex|fourplex|apartments?|townhomes?)\b", re.I)
COMMERCIAL = {
    "324": re.compile(r"\b(?:new|ground[- ]up)\b.*\bbank\b|\bbank building\b", re.I),
    "330": re.compile(r"\b(?:new|ground[- ]up)\b.*\brestaurant\b", re.I),
}


class ReportForm(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hidden = {}
        self.controls = set()

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        name = attrs.get("name")
        if tag == "input" and name:
            self.controls.add(name)
            if attrs.get("type") == "hidden":
                self.hidden[name] = attrs.get("value", "")


def read_response(opener, url, limit, data=None):
    request = Request(url, data=data, headers={"Referer": FORM_URL})
    with opener.open(request, timeout=20) as response:
        if response.geturl() != url:
            raise ValueError("Queen Creek report left its public endpoint")
        payload = response.read(limit + 1)
    if len(payload) > limit:
        raise ValueError("Queen Creek report exceeds its download limit")
    return payload


def fetch_report(start, end):
    opener = build_opener(HTTPCookieProcessor(CookieJar()))
    form = ReportForm()
    form.feed(read_response(opener, FORM_URL, MAX_HTML).decode("utf-8"))
    if not {"ACA_CS_FIELD", "__VIEWSTATE"}.issubset(form.hidden) or not {
        "Date_36118", "Date_36119"
    }.issubset(form.controls):
        raise ValueError("Queen Creek's public issue report form changed")
    parameters = {
        **form.hidden,
        "__EVENTTARGET": "btnSave",
        "__EVENTARGUMENT": "",
        "Date_36118": start.strftime("%m/%d/%Y"),
        "Date_36119": end.strftime("%m/%d/%Y"),
    }
    result = read_response(opener, FORM_URL, MAX_HTML, urlencode(parameters).encode())
    if b"ShowReport.aspx" not in result:
        raise ValueError("Queen Creek did not generate a public issue report")
    return read_response(opener, REPORT_URL, MAX_REPORT)


def classification(row):
    scope = clean(row["H"]).lstrip("^* ").strip()
    if not scope or PHASE_OR_REWORK.search(scope):
        return None
    code = row["G"]
    kind = row["D"]
    if code == "101" and kind in {"Residential", "Standard Plan Permit"}:
        return "SINGLE_FAMILY"
    if code in {"104", "105"} and kind in {"Residential", "Standard Plan Permit"} and MULTIFAMILY.search(scope):
        return "MULTIFAMILY"
    if kind == "Commercial" and code in COMMERCIAL and COMMERCIAL[code].search(scope):
        return "COMMERCIAL"
    return None


def report_summary(rows):
    if len(rows) < 4 or rows[1].get("A") != "CONST TYPE CODE" or rows[1].get("B") != "COUNT":
        raise ValueError("Queen Creek workbook is missing the construction code summary")
    subtotal_by_code = {}
    for index, row in enumerate(rows[2:], 2):
        code = row.get("A", "")
        count = row.get("B", "")
        if not count.isdigit():
            break
        if code == "TOTAL":
            if sum(subtotal_by_code.values()) != int(count):
                raise ValueError("Queen Creek workbook summary does not reconcile to its report total")
            return Counter(subtotal_by_code), index
        if not code.isdigit() or code in subtotal_by_code:
            break
        subtotal_by_code[code] = int(count)
    raise ValueError("Queen Creek workbook is missing a valid report total")


def parse_report(payload, start, end):
    try:
        with ZipFile(BytesIO(payload)) as workbook:
            sheet, strings, epoch = worksheet(workbook, sheet_name=SHEET_NAME)
        rows = [cells for _, cells in sheet_rows(sheet, strings)]
    except (BadZipFile, ElementTree.ParseError, IndexError, StopIteration) as failure:
        raise ValueError("Invalid Queen Creek issued-permit workbook") from failure

    title = TITLE.fullmatch(clean(rows[0].get("C", ""))) if rows else None
    if not title or tuple(datetime.strptime(day, "%m/%d/%Y").date() for day in title.groups()) != (start, end):
        raise ValueError("Queen Creek report does not cover the requested issue dates")
    expected_counts, total_line = report_summary(rows)
    details = [row for row in rows[total_line + 1:] if any(row.values())]
    if not details or any(details[0].get(key) != value for key, value in HEADERS.items()):
        raise ValueError("Queen Creek report no longer identifies permit IDs and issue dates")

    seen = set()
    counts = Counter()
    qualified = []
    for raw in details[1:]:
        number = raw.get("C", "")
        if not number or number in seen:
            raise ValueError("Missing or duplicate official permit number in Queen Creek workbook")
        seen.add(number)
        counts[raw["G"]] += 1
        issued = issue_date(raw["E"], epoch)
        if not start <= issued <= end:
            raise ValueError("Official issue date outside the Queen Creek workbook period")
        kind = classification(raw)
        if kind is None or raw["A"] not in {"Issued", "Finaled", "Completed", "Closed"}:
            continue
        address = clean(raw["I"])
        county = raw["J"].title()
        if not NUMBER.fullmatch(number) or not address or county not in {"Maricopa", "Pinal"}:
            raise ValueError("Queen Creek record lacks a verified jobsite or official permit ID")
        qualified.append({
            "permit_number": number,
            "issue_date": issued.isoformat(),
            "classification": kind,
            "address": address,
            "county": county,
            "permit_type": raw["D"],
            "source_status": raw["A"],
            "description": clean(raw["H"]).lstrip("^* ").strip(),
            "project_name": clean(raw.get("M", "")),
            "valuation": raw.get("F", ""),
            "units": "1" if kind == "SINGLE_FAMILY" else "",
        })
    if counts != expected_counts:
        raise ValueError("Queen Creek detail rows do not reconcile to the construction code counts")
    return qualified, len(seen)


def read_issued_register(start, end):
    rows, _ = parse_report(fetch_report(start, end), start, end)
    return [(row, FORM_URL) for row in rows]
