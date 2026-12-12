"""Verify the reviewed Pima County residential planning agenda intake."""

from datetime import date, datetime
from html import escape
import re
from urllib.parse import urlsplit


ISSUER = "Pima County"
INDEX = "https://www.pima.gov/planning-zoning-commission-agendas-minutes-information"
EXPORT = "pima-county-planning"
FIELDS = ("key", "case_key", "record_kind", "issuer", "case_id", "agenda_date", "milestone",
          "project_name", "proposed_dwelling_units", "official_agenda_url", "official_staff_report_url")
ASSET_ID = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"


def verified_pdf(value, asset_host, asset_path):
    url = urlsplit(value)
    if (url.scheme != "https" or url.netloc != asset_host
            or not re.fullmatch(asset_path + ASSET_ID, url.path)
            or not re.fullmatch(r"page=[1-9]\d*", url.fragment)):
        raise ValueError("A linked County PDF evidence page is required")


def verified_snapshot(intake):
    reviewed = datetime.fromisoformat(intake["reviewed_at"])
    if reviewed.tzinfo is None or intake["issuer"] != ISSUER:
        raise ValueError("A dated review and the official County issuer are required")
    reports = {}
    observations = {}
    for report in intake["reports"]:
        agenda = date.fromisoformat(report["agenda_date"])
        if agenda > reviewed.date():
            raise ValueError("Reviewed agenda comes after the intake review")
        if not re.fullmatch(r"[0-9a-f]{64}", report["sha256"]):
            raise ValueError("County PDF SHA-256 is required")
        url = report["agenda_url"]
        verified_pdf(url, "content.civicplus.com", r"/api/assets/az-pimacounty/")
        if agenda in reports and reports[agenda] != report:
            raise ValueError(f"Conflicting reviewed agenda editions for {agenda}")
        reports[agenda] = report
        case_ids = set()
        for case in report["cases"]:
            case_id = case["case_id"]
            units = case["proposed_dwelling_units"]
            if (not re.fullmatch(r"P\d{2}(?:SP|RZ|CU)\d{5}", case_id) or case_id in case_ids
                    or type(units) is not int or units < 1 or not case["project_name"].strip()):
                raise ValueError(f"Invalid or duplicate County residential planning case: {case_id}")
            case_ids.add(case_id)
            staff_url = case["official_staff_report_url"]
            verified_pdf(staff_url, "www.pima.gov", r"/asset/")
            case_key = f"AZ:PIMA COUNTY:PLANNING:{case_id}"
            key = f"{case_key}:{agenda.isoformat()}"
            observations[key] = dict(
                key=key, case_key=case_key, record_kind="planning", issuer=ISSUER, case_id=case_id,
                agenda_date=agenda.isoformat(), milestone="Hearing listed", project_name=case["project_name"],
                proposed_dwelling_units=units, official_agenda_url=url, official_staff_report_url=staff_url,
            )
    if not reports:
        raise ValueError("At least one reviewed County agenda is required")
    rows = sorted(observations.values(), key=lambda row: (row["agenda_date"], row["key"]), reverse=True)
    return dict(
        schema_version=1, issuer=ISSUER, record_kind="planning", source_url=INDEX, reviewed_at=reviewed.isoformat(),
        source_health=dict(status="manual", latest_agenda_date=max(reports).isoformat(),
                           case_count=len({row["case_key"] for row in rows}), observation_count=len(rows)),
        reviewed_agenda_dates=[day.isoformat() for day in sorted(reports)], observations=rows,
    )


def render_reader(snapshot):
    rows = []
    for row in snapshot["observations"]:
        rows.append("<tr>" + "".join(
            f'<td data-label="{label}">{escape(str(row[field]))}</td>'
            for field, label in (("case_id", "Case"), ("agenda_date", "Agenda date"), ("project_name", "Proposal"),
                                 ("proposed_dwelling_units", "Proposed dwellings"))
        ) + '<td><a href="' + escape(row["official_agenda_url"]) + '">Official agenda</a> · <a href="'
                    + escape(row["official_staff_report_url"]) + '">Official staff report</a></td></tr>')
    return (
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>Pima County residential planning hearings</title>'
        '<style>body{max-width:68rem;margin:1rem auto;padding:0 1rem;font:1rem/1.5 system-ui;color-scheme:light dark}'
        'table{width:100%;border-collapse:collapse;overflow-wrap:anywhere}th,td{text-align:left;padding:.5rem;border-bottom:1px solid GrayText}'
        '@media(max-width:40rem){table,tbody,tr,td{display:block}'
        'thead{position:absolute;clip-path:inset(50%);width:1px;height:1px;overflow:hidden}'
        'td{border:0;padding:.16rem 0}td[data-label]::before{content:attr(data-label) " · ";font-weight:bold}'
        'tr{border-top:1px solid GrayText;padding:.5rem 0}}</style>'
        '<h1>Pima County residential planning hearings</h1>'
        '<p>Reviewed County agendas list site-specific housing proposals. Dates are agenda dates and dwelling counts are proposed.</p>'
        f'<p>Reviewed {escape(", ".join(snapshot["reviewed_agenda_dates"]))}.</p>'
        f'<p><a href="{EXPORT}.csv">CSV</a> · <a href="{EXPORT}.json">JSON and source health</a> · '
        f'<a href="{INDEX}">County agenda index</a></p>'
        '<table><thead><tr><th>Case</th><th>Agenda date</th><th>Proposal</th><th>Proposed dwellings</th><th>Evidence</th>'
        '</tr></thead><tbody>' + "".join(rows) + '</tbody></table></html>\n'
    )
