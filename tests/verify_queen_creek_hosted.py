"""Replay the Town's two public issue windows and publication retention in isolation."""

from collections import Counter
import csv
from datetime import date, datetime, timezone
import json
from pathlib import Path
from shutil import copy2
from tempfile import TemporaryDirectory
from unittest.mock import patch
from xml.etree import ElementTree

import collect
import queen_creek_issued as queen_creek


ROOT = Path(__file__).resolve().parents[1]
WINDOWS = (
    (date(2026, 11, 1), date(2026, 11, 30), 164, 33),
    (date(2026, 12, 1), date(2026, 12, 10), 96, 16),
)
CONTROLS = {
    "B26-1576": ("2026-11-19", "COMMERCIAL", "Maricopa", "20741 E WALNUT RD"),
    "B26-2733": ("2026-12-10", "SINGLE_FAMILY", "Maricopa", "21302 E STACEY RD"),
    "B26-2852": ("2026-12-10", "MULTIFAMILY", "Pinal", "864 E SAN MARINO DR"),
}


def official_records(source, start, end, raw_count, issued_count):
    rows, raw = queen_creek.parse_report(queen_creek.fetch_report(start, end), start, end)
    assert raw == raw_count, (start, end, raw, raw_count)
    records = collect.normalize_rows(
        source, ((row, queen_creek.FORM_URL) for row in rows), start, end, collect.source_timezone(source)
    )
    assert len(records) == issued_count, (start, end, len(records), issued_count)
    collect.check_controls(source, records, start, end)
    return records


def verify_source(source):
    scoped = {}
    for start, end, raw_count, issued_count in WINDOWS:
        records = official_records(source, start, end, raw_count, issued_count)
        assert not (scoped.keys() & records.keys())
        scoped.update(records)
    combined = official_records(source, WINDOWS[0][0], WINDOWS[-1][1], 260, 49)
    assert scoped == combined, "Disjoint public issue windows do not match the repeated combined window"
    assert Counter(row["classification"] for row in combined.values()) == {
        "SINGLE_FAMILY": 42, "MULTIFAMILY": 4, "COMMERCIAL": 3,
    }
    for number, (day, classification, county, address_prefix) in CONTROLS.items():
        permit = combined[f"AZ:QUEEN CREEK:{number}"]
        assert (permit["issue_date"], permit["classification"], permit["county"]) == (day, classification, county)
        assert permit["address"].startswith(address_prefix)
    return combined


def read_feeds(folder):
    return {
        name: [tuple(item.findtext(field) for field in ("guid", "pubDate", "link"))
               for item in ElementTree.parse(folder / "feeds" / f"{name}.xml").findall("./channel/item")]
        for name in collect.FEEDS
    }


def verify_publication(source, records):
    with TemporaryDirectory() as sandbox:
        data = Path(sandbox) / "data"
        public = Path(sandbox) / "public"
        data.mkdir()
        for name in ("permits.json", "source-health.json"):
            copy2(ROOT / "data" / name, data / name)
        original = {row["key"]: row for row in collect.load_json(data / "permits.json", {})["permits"]}
        with patch.object(collect, "pull", return_value={}):
            collect.run(source, data, public, as_of=WINDOWS[-1][1])
        prior_feeds = read_feeds(public)
        observed = datetime(2026, 12, 11, 18, tzinfo=timezone.utc)
        with patch.object(collect, "pull", return_value=records):
            health = collect.run(source, data, public, as_of=WINDOWS[-1][1], timestamp=observed)
            collect.run(source, data, public, as_of=WINDOWS[-1][1], timestamp=observed)
        published = collect.load_json(public / "data" / "permits.json", {})["permits"]
        by_key = {row["key"]: row for row in published}
        assert len(published) == len(by_key) == len(original.keys() | records.keys())
        assert all(by_key[key] == original[key] for key in original.keys() - records.keys())
        with (public / "data" / "permits.csv").open(encoding="utf-8", newline="") as stream:
            assert {row["key"]: (row["issue_date"], row["county"]) for row in csv.DictReader(stream)} == {
                row["key"]: (row["issue_date"], row["county"] or "") for row in published
            }

        current_feeds = read_feeds(public)
        for name, classification in collect.FEEDS.items():
            eligible = [row["key"] for row in published if classification is None or row["classification"] == classification][:200]
            assert [guid for guid, _, _ in current_feeds[name]] == eligible
            old = {guid: (day, link) for guid, day, link in prior_feeds[name]}
            assert all(old[guid] == (day, link) for guid, day, link in current_feeds[name] if guid in old)

        with patch.object(queen_creek, "fetch_report", side_effect=OSError("isolated Queen Creek timeout")):
            failure = collect.run(source, data, public, as_of=WINDOWS[-1][1])
        assert failure["status"] == "failed" and failure["retained_count"] == health["retained_count"]
        assert failure["last_successful_refresh"] == health["last_successful_refresh"]
        assert failure["coverage_start"] == health["coverage_start"]
        assert failure["coverage_end"] == health["coverage_end"]
        assert collect.load_json(public / "data" / "permits.json", {})["permits"] == published
        assert read_feeds(public) == current_feeds
    return len(original)


def main():
    config = collect.load_json(ROOT / "source.json", {})
    source = next(row for row in collect.configured_sources(config) if row["issuer"] == "Queen Creek")
    records = verify_source(source)
    retained = verify_publication(source, records)
    print(json.dumps({
        "verified_report_total": 260,
        "retained_before_replay": retained,
        "permits": {key: row["issue_date"] for key, row in sorted(records.items())},
        "official_controls": CONTROLS,
        "failure_kept_records_and_rss": True,
    }, indent=2))


if __name__ == "__main__":
    main()
