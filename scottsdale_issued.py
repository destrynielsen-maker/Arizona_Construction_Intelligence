"""Read the City of Scottsdale's signed-out legacy issued-permit export."""

import csv
from datetime import datetime
from html import unescape
import io
import re
from urllib.parse import urlencode


REPORT_DATE_FORMAT = "%m/%d/%Y %I:%M:%S %p"
DETAIL_FIELDS = {"Permit Number", "Status", "Issued", "Permit Type", "Address"}
PERMIT_FIELDS = {"Permit", "IssueDate", "PermitType", "Address", "Subdivision", "Census", "Units", "Valuation", "Builder"}
HOME_TYPES = {
    ("SFR-CUSTOM IN SUBDIVISION", "101"),
    ("SFR-STANDARD", "101"),
    ("SFR-SINGLE FAMILY ATTACHED", "102"),
}
CONFIRMED_STATUSES = {"ACTIVE", "FINAL", "FINALED"}
DETAIL_FIELD = re.compile(
    r">\s*(Permit Number|Status|Issued|Permit Type|Address)\s*</div>\s*"
    r"<div[^>]*>\s*<b>([^<]*)</b>",
    re.IGNORECASE,
)
PHONE_SUFFIX = re.compile(r"\s*(?:-\s*)?\(?\d{3}\)?[ .-]*\d{3}[ .-]*\d{4}$")


def read_report(url, request, start, end):
    form = urlencode({"permitTypeID": "0", "startDate": start, "endDate": end}).encode()
    with request(url, data=form) as response:
        if response.headers.get_content_type() != "text/csv":
            raise RuntimeError("Scottsdale did not return a CSV permit report")
        payload = response.read().decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(payload, newline=""), strict=True)
    columns = reader.fieldnames or []
    if len(set(columns)) != len(columns) or not PERMIT_FIELDS <= set(columns):
        raise RuntimeError("Scottsdale issued CSV is missing unique required columns")
    report = {}
    for row in reader:
        if None in row or None in row.values():
            raise RuntimeError("Scottsdale issued CSV has an incomplete or overlong row")
        record = {field: row[field].strip() for field in PERMIT_FIELDS}
        permit = record["Permit"]
        issued = datetime.strptime(record["IssueDate"], REPORT_DATE_FORMAT).date()
        if not re.fullmatch(r"[0-9]+", permit) or not start <= issued <= end or permit in report:
            raise RuntimeError("Scottsdale issued CSV has an invalid, out-of-window or duplicate permit")
        record["IssueDate"] = issued.isoformat()
        report[permit] = record
    return report


def read_detail(url, request):
    with request(url) as response:
        html = response.read().decode("utf-8-sig")
    pairs = DETAIL_FIELD.findall(html)
    detail = {label.title(): " ".join(unescape(value).split()) for label, value in pairs}
    if len(pairs) != len(DETAIL_FIELDS) or detail.keys() != DETAIL_FIELDS:
        raise RuntimeError(f"Scottsdale did not return a complete public permit detail: {url}")
    return detail


def read_issued_homes(config, request, start, end):
    report = read_report(config["report_download_url"], request, start, end)
    records = []
    for permit, row in report.items():
        if (row["PermitType"], row["Census"]) not in HOME_TYPES or row["Units"] != "1":
            continue
        if not row["Address"]:
            raise RuntimeError(f"Scottsdale home permit {permit} has no official jobsite")
        url = config["permit_detail_url"].format(permit=permit)
        detail = read_detail(url, request)
        issued = datetime.strptime(detail["Issued"], "%m/%d/%Y").date().isoformat()
        if (
            detail["Permit Number"] != permit
            or issued != row["IssueDate"]
            or detail["Permit Type"] != row["PermitType"]
            or detail["Address"] != " ".join(row["Address"].split())
        ):
            raise RuntimeError(f"Scottsdale report and detail disagree for permit {permit}")
        if detail["Status"] in CONFIRMED_STATUSES:
            row["Builder"] = PHONE_SUFFIX.sub("", row["Builder"]).strip()
            row["Status"] = detail["Status"]
            records.append((row, url))
    return records
