"""Read-only control replay of the Tempe and Mesa additions, with no production writes."""

from collections import Counter
import csv
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
from shutil import copy2
from tempfile import TemporaryDirectory
from unittest.mock import patch
from xml.etree import ElementTree as ET

import collect


ROOT = Path(__file__).resolve().parents[1]
AS_OF = date(2026, 12, 16)
CASES = {
    "Tempe": {
        "BP261185": ("2026-12-10", "1401 S 52ND ST", "COMMERCIAL"),
        "BP261186": ("2026-12-10", "1851 W 14TH ST", "COMMERCIAL"),
    },
    "Mesa": {
        "PMT26-11181": ("2026-10-19", "2630 W RIO SALADO PKWY", "MULTIFAMILY"),
        "PMT26-11246": ("2026-10-20", "2630 W RIO SALADO PKWY", "COMMERCIAL"),
        "PMT26-13237": ("2026-11-10", "5861 E MONTARA PL", "SINGLE_FAMILY"),
        "PMT26-07934": ("2026-11-04", "8163 E SEBRING AVE", "COMMERCIAL"),
        "PMT26-05704": ("2026-10-29", "3703 S POWER RD", "COMMERCIAL"),
        "PMT26-08168": ("2026-10-27", "10658 E RUBIDIUM AVE", "COMMERCIAL"),
        "PMT26-11817": ("2026-10-01", "9257 E SERENITY AVE", "COMMERCIAL"),
        "PMT24-09301": ("2026-09-21", "4919 E FALCON DR", "COMMERCIAL"),
    },
}


def verified(source):
    tz = collect.source_timezone(source)
    rows = {}
    for start, end in [(date(2026, 9, 18), date(2026, 11, 1)), (date(2026, 11, 2), AS_OF)]:
        window = collect.pull(source, start, end, tz)
        collect.check_controls(source, window, start, end)
        assert not window.keys() & rows.keys()
        rows.update(window)
    # Smaller pages exercise totals and offset handling independent of the daily page size.
    combined = collect.pull({**source, "page_size": 10}, date(2026, 9, 18), AS_OF, tz)
    assert combined == rows
    issuer = source["issuer"]
    for number, expected in CASES[issuer].items():
        case = rows[f"AZ:{issuer.upper()}:{number}"]
        assert (case["issue_date"], case["address"], case["classification"]) == expected, number
        assert case["source_status"] == "Issued" and case["city"] == issuer
        assert case["county"] == "Maricopa" and case["stage"] == "issued"
        assert number in case["source_url"]
    if issuer == "Mesa":
        apartment, hotel = rows["AZ:MESA:PMT26-11181"], rows["AZ:MESA:PMT26-11246"]
        assert apartment["units"] == 36 and hotel["units"] is None
        assert apartment["contractor"] == hotel["contractor"] == "BOYD DEVELOPMENT COMPANY LLC"
    print(issuer, len(rows), "scoped issues, split and combined windows match", flush=True)
    return rows


def test_replay(config, snapshots):
    def read(folder):
        return {r["key"]: r for r in collect.load_json(folder / "permits.json", {})["permits"]}

    with TemporaryDirectory() as temp:
        data, public = Path(temp) / "data", Path(temp) / "public"
        data.mkdir()
        for name in ("permits.json", "source-health.json"):
            copy2(ROOT / "data" / name, data / name)
        prior = read(data)
        now = datetime(2026, 12, 17, 5, tzinfo=timezone.utc)
        def replay(minutes):
            return collect.run(config, data, public, AS_OF, timestamp=now + timedelta(minutes=minutes))
        with patch.object(collect, "pull", side_effect=lambda source, *_: snapshots[source["issuer"]]):
            first = replay(0)
            current = read(data)
            assert all(s["status"] == "successful" for s in first["sources"])
            assert current.keys() == prior.keys() | set().union(*(s.keys() for s in snapshots.values()))
            for key, record in prior.items():
                assert current[key]["first_observed_at"] == record["first_observed_at"]
                assert current[key]["revisions"][:len(record["revisions"])] == record["revisions"]
            repeated = replay(1)
            last = read(data)
            assert current.keys() == last.keys()
            assert all(r["revisions"] == last[k]["revisions"] for k, r in current.items())
        with patch.object(collect, "pull", side_effect=TimeoutError("controlled test")):
            failure = replay(2)
        for failed, good in zip(failure["sources"], repeated["sources"], strict=True):
            assert failed["status"] == "failed" and failed["collected_count"] is None
            assert failed["last_successful_refresh"] == good["last_successful_refresh"]
        assert last == read(data) == read(public / "data")
        # A later source correction stays on the same ID and is observed once.
        key = "AZ:TEMPE:BP261185"
        revised = {**snapshots["Tempe"][key], "valuation": 10000.50}
        corrected = collect.merge_history(last, {key: revised}, "2026-12-17T05:30:00+00:00")
        repeated = collect.merge_history(corrected, {key: revised}, "2026-12-17T05:31:00+00:00")
        assert repeated.keys() == last.keys()
        assert repeated[key]["first_observed_at"] == last[key]["first_observed_at"]
        assert len(repeated[key]["revisions"]) == len(last[key]["revisions"]) + 1
        assert repeated[key]["revisions"][-1]["fields"]["valuation"]["previous_value"] == last[key]["valuation"]
        with (public / "data/permits.csv").open(encoding="utf-8", newline="") as stream:
            exported = list(csv.DictReader(stream))
        assert Counter(r["key"] for r in exported) == Counter(last.keys())
        for item in exported:
            source = last[item["key"]]
            for field in ("permit_id", "issue_date", "classification", "source_url"):
                assert item[field] == source[field]
        for name, category in collect.FEEDS.items():
            items = ET.parse(public / f"feeds/{name}.xml").findall("./channel/item")
            selected = [r for r in last.values() if not category or r["classification"] == category]
            assert [r.findtext("guid") for r in items] == [p["key"] for p in selected[:200]]
        print("Repeated and failed refreshes preserve existing history, IDs and exports.")


if __name__ == "__main__":
    sources = collect.load_json(ROOT / "source.json", {})["additional_sources"]
    by_issuer = {s["issuer"]: s for s in sources if s["issuer"] in CASES}
    test_replay({**by_issuer["Tempe"], "additional_sources": [by_issuer["Mesa"]]},
                {name: verified(by_issuer[name]) for name in CASES})
