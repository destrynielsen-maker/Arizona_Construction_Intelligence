"""Read the County's two latest public weekly issued-permit workbooks."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from html.parser import HTMLParser
from io import BytesIO
from pathlib import PurePosixPath
import re
from urllib.parse import parse_qs, urljoin, urlsplit
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile


INDEX_PATH = "/Archive.aspx"
ARCHIVE_ID = "128"
HOSTS = {"maricopa.gov", "www.maricopa.gov"}
MAX_DOWNLOAD = 2_000_000
MAX_XML = 4_000_000
SHEET_NAME = "PND Issued Permits Weekly"
HEADERS = {
    "A": "Permit Type", "B": "Work Class", "C": "Permit Number",
    "D": "Permit Issue Date", "E": "Permit Description", "F": "Permit Valuation",
    "I": "No Units", "J": "Job Address", "M": "Job City", "Q": "Contractor Name",
}
LABEL = re.compile(r"Weekly Permit Activity Report ([A-Za-z]+ [0-9]{1,2}, [0-9]{4})", re.I)
TITLE = re.compile(r"PND Issued Permits Weekly (\d{1,2}/\d{1,2}/\d{4})\s*[-–]\s*(\d{1,2}/\d{1,2}/\d{4})")
NUMBER = re.compile(r"(?:BLDR|B)[0-9]{7,11}")
SINGLE_FAMILY = re.compile(r"\b(?:SFR|SFD|single[- ]family\s+(?:residence|dwelling|home))\b", re.I)
EXCLUDED_WORK = re.compile(
    r"\b(?:addition|remodel|revision|converted|conversion|ADU|accessory dwelling|"
    r"foundation only|permit renewal|final only)\b", re.I,
)


def clean(text):
    return " ".join(text.split())


class ArchiveLinks(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.active = None
        self.reports = {}

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            link = dict(attrs).get("href")
            self.active = (link, []) if link else None

    def handle_data(self, text):
        if self.active:
            self.active[1].append(text)

    def handle_endtag(self, tag):
        if tag != "a" or not self.active:
            return
        link, parts = self.active
        self.active = None
        label = LABEL.fullmatch(clean("".join(parts)))
        if label:
            published = datetime.strptime(label[1], "%B %d, %Y").date()
            self.reports.setdefault(published, set()).add(link)


def official_url(url, report=False):
    location = urlsplit(url)
    params = parse_qs(location.query)
    if location.scheme != "https" or location.netloc.lower() not in HOSTS:
        raise ValueError("Maricopa County workbook link left the official site")
    if report:
        accepted = (
            location.path.lower() == INDEX_PATH.lower()
            and len(params.get("ADID", [])) == 1 and params["ADID"][0].isdigit()
        ) or re.fullmatch(r"/ArchiveCenter/ViewFile/Item/\d+", location.path, re.I)
    else:
        accepted = location.path.lower() == INDEX_PATH.lower() and params.get("AMID") == [ARCHIVE_ID]
    if not accepted:
        raise ValueError("Unexpected Maricopa County archive path")
    return url


def download(fetch, url, report=False):
    with fetch(official_url(url, report)) as response:
        final_url = official_url(response.geturl(), report)
        payload = response.read(MAX_DOWNLOAD + 1)
    if len(payload) > MAX_DOWNLOAD:
        raise ValueError("Maricopa County public source exceeds its size limit")
    return payload, final_url


def xml_member(workbook, name):
    if workbook.getinfo(name).file_size > MAX_XML:
        raise ValueError(f"Maricopa County workbook part exceeds its size limit: {name}")
    return ET.fromstring(workbook.read(name))


def worksheet(workbook, *, sheet_name=SHEET_NAME):
    metadata = xml_member(workbook, "xl/workbook.xml")
    matches = [item for item in metadata.findall(".//{*}sheet") if item.get("name") == sheet_name]
    if len(matches) != 1:
        raise ValueError(f"Issued-permit worksheet {sheet_name!r} was not found exactly once")
    sheet_id = next(value for key, value in matches[0].attrib.items() if key.endswith("}id"))
    relations = xml_member(workbook, "xl/_rels/workbook.xml.rels")
    target = next(item.get("Target", "") for item in relations if item.get("Id") == sheet_id)
    path = PurePosixPath(target.lstrip("/")) if target.startswith("/") else PurePosixPath("xl", target)
    if not re.fullmatch(r"xl/worksheets/[^/]+\.xml", path.as_posix()):
        raise ValueError(f"Issued-permit worksheet path for {sheet_name!r} is invalid")
    shared_strings = []
    if "xl/sharedStrings.xml" in workbook.namelist():
        shared_strings = [
            "".join(text.text or "" for text in item.iterfind(".//{*}t"))
            for item in xml_member(workbook, "xl/sharedStrings.xml")
        ]
    epoch_settings = metadata.find("{*}workbookPr")
    uses_1904_epoch = epoch_settings is not None and epoch_settings.get("date1904") in ("1", "true")
    epoch = date(1904, 1, 1) if uses_1904_epoch else date(1899, 12, 30)
    return xml_member(workbook, path.as_posix()), shared_strings, epoch


def cell_value(cell, shared_strings):
    kind = cell.get("t")
    if kind == "inlineStr":
        return "".join(text.text or "" for text in cell.iterfind(".//{*}t"))
    value = cell.findtext("{*}v", "")
    if kind == "s" and value:
        return shared_strings[int(value)]
    return value


def sheet_rows(sheet, shared_strings):
    for row in sheet.iterfind(".//{*}row"):
        number = row.get("r", "")
        if not number.isdigit():
            raise ValueError("Maricopa County worksheet row has no numeric index")
        yield int(number), {
            re.sub(r"[0-9]+$", "", cell.get("r", "")): cell_value(cell, shared_strings).strip()
            for cell in row.iterfind("{*}c")
        }


def issue_date(value, epoch):
    if re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]+)?", value):
        return epoch + timedelta(days=int(Decimal(value)))
    if "/" in value:
        return datetime.strptime(value, "%m/%d/%Y").date()
    return date.fromisoformat(value)


def qualified(row):
    description = row.get("E", "")
    return (
        row.get("A") == "Building (Residential)" and row.get("B") in ("New Construction", "Production")
        and bool(SINGLE_FAMILY.search(description)) and not EXCLUDED_WORK.search(description)
        and row.get("I", "") in ("", "1", "1.0")
    )


def parse_report(payload, publication_date):
    try:
        with ZipFile(BytesIO(payload)) as workbook:
            sheet, strings, epoch = worksheet(workbook)
        rows = dict(sheet_rows(sheet, strings))
    except (BadZipFile, ET.ParseError, IndexError, StopIteration) as failure:
        raise ValueError("Invalid Maricopa County weekly permit workbook") from failure

    title = TITLE.fullmatch(clean(rows.get(1, {}).get("A", "")))
    if not title or any(clean(rows.get(2, {}).get(key, "")) != value for key, value in HEADERS.items()):
        raise ValueError("County workbook no longer identifies issued permit IDs and dates")
    start, end = (datetime.strptime(value, "%m/%d/%Y").date() for value in title.groups())
    if (end - start).days != 6 or end >= publication_date or (publication_date - end).days > 3:
        raise ValueError("County workbook issue period does not match its archive release date")

    records = []
    seen = set()
    for line, row in rows.items():
        if line < 3 or not any(row.values()):
            continue
        number = row.get("C", "")
        if not number or number in seen:
            raise ValueError("Missing or duplicate official permit number in County workbook")
        stamp = issue_date(row.get("D", ""), epoch)
        if not start <= stamp <= end:
            raise ValueError("Official issue date outside the County workbook period")
        seen.add(number)
        if not qualified(row):
            continue
        if not NUMBER.fullmatch(number) or not clean(row.get("J", "")):
            raise ValueError("Qualified County row lacks a valid permit ID or job address")
        records.append({
            "permit_number": number, "issue_date": stamp.isoformat(), "address": clean(row["J"]),
            "description": clean(row["E"]), "permit_type": row["B"] + " single-family residence",
            "source_status": "Issued", "valuation": row.get("F", ""),
            "units": row.get("I", ""), "city": clean(row.get("M", "")),
            "contractor": clean(row.get("Q", "")),
        })
    if not seen:
        raise ValueError("County workbook contains no dated permit records to verify")
    return records, start, end


def read_weekly_reports(index, fetch, start, end):
    content, _ = download(fetch, index)
    parser = ArchiveLinks()
    parser.feed(content.decode("utf-8-sig"))
    parser.close()
    releases = sorted(day for day in parser.reports if day <= end)[-2:]
    if len(releases) != 2:
        raise ValueError("Two current County workbook releases were not available")
    output = []
    covered_start = None
    covered_end = None
    for released in releases:
        links = parser.reports[released]
        if len(links) != 1:
            raise ValueError("County archive has competing workbook links for a selected release date")
        url = urljoin(index, next(iter(links)))
        payload, report_url = download(fetch, url, report=True)
        rows, first, last = parse_report(payload, released)
        if covered_end and first != covered_end + timedelta(days=1):
            raise ValueError("The two latest County issue periods are not consecutive")
        covered_start = covered_start or first
        covered_end = last
        output.extend((row, report_url) for row in rows)
    coverage = (max(start, covered_start), min(end, covered_end))
    if coverage[0] > coverage[1]:
        raise ValueError("The County issue periods do not cover the requested window")
    return output, coverage
