"""Read-only acceptance of the fixed Gilbert release snapshot using the Town GIS."""

import csv
from datetime import date
import json
from pathlib import Path
from shutil import copy2
from tempfile import TemporaryDirectory
from unittest.mock import patch
from xml.etree import ElementTree

import collect


ROOT = Path(__file__).resolve().parents[1]
AS_OF = date(2026, 12, 8)
WINDOWS = (
    ('2026-10-25', '2026-10-31', 4),
    ('2026-11-01', '2026-11-16', 15),
    ('2026-11-17', '2026-12-08', 4),
)
CONTROLS = {
    'RESD-2026-00630': ('2026-11-16', '4477 E TOLEDO ST', 'Standardized'),
    'RESD-2026-00505': ('2026-11-23', '2200 E MELROSE ST', 'Custom'),
}


def checked_window(source, first, last, expected_count):
    start = date.fromisoformat(first)
    end = date.fromisoformat(last)
    records = collect.pull(source, start, end, collect.source_timezone(source))
    collect.check_controls(source, records, start, end)
    assert len(records) == expected_count, (first, last, len(records), expected_count)
    return records


def verify_official_source(source):
    bounded = {}
    for first, last, expected_count in WINDOWS:
        records = checked_window(source, first, last, expected_count)
        assert not (bounded.keys() & records.keys()), 'The same permit appeared in disjoint issue windows'
        bounded.update(records)
    repeated = checked_window(source, WINDOWS[0][0], WINDOWS[-1][1], sum(window[2] for window in WINDOWS))
    assert repeated == bounded, 'Combined and separate issue windows differ'

    for number, (day, address, work_class) in CONTROLS.items():
        row = repeated[f'AZ:GILBERT:{number}']
        assert (row['issue_date'], row['address'], row['permit_type']) == (day, address, work_class)
        with collect.request(row['source_url']) as response:
            detail = json.load(response)['features']
        assert len(detail) == 1, number
        attributes = detail[0]['attributes']
        assert attributes['PermitNumber'] == number and attributes['AddressFull'] == address
        assert collect.official_date(
            attributes['IssuedDate'], source, collect.source_timezone(source)
        ).isoformat() == day
    return repeated


def verify_replay(source, expected):
    with TemporaryDirectory() as sandbox:
        retained = Path(sandbox) / 'data'
        public = Path(sandbox) / 'public'
        retained.mkdir()
        for name in ('permits.json', 'source-health.json'):
            copy2(ROOT / 'data' / name, retained / name)
        previous = {row['key']: row for row in collect.load_json(retained / 'permits.json', {})['permits']}
        with patch('collect.pull', return_value=expected):
            collect.run(source, retained, public, as_of=AS_OF)
            health = collect.run(source, retained, public, as_of=AS_OF)
        assert health['retained_count'] == len(expected)
        assert health['latest_official_record_date'] == '2026-11-23' and health['freshness'] == 'stale'
        published = collect.load_json(public / 'data' / 'permits.json', {})['permits']
        by_key = {row['key']: row for row in published}
        assert len(published) == len(by_key) == len(previous.keys() | expected.keys())
        assert {key: by_key[key] for key in previous.keys() - expected.keys()} == {
            key: previous[key] for key in previous.keys() - expected.keys()
        }
        assert all(not by_key[key]['revisions'] for key in expected.keys() - previous.keys())

        feeds = {name: (public / 'feeds' / f'{name}.xml').read_bytes() for name in collect.FEEDS}
        for name, classification in collect.FEEDS.items():
            guids = [node.text for node in ElementTree.fromstring(feeds[name]).findall('./channel/item/guid')]
            eligible = [row for row in published if classification is None or row['classification'] == classification]
            assert guids == [row['key'] for row in eligible[:200]]
        with (public / 'data' / 'permits.csv').open(encoding='utf-8', newline='') as stream:
            assert {row['key']: row['issue_date'] for row in csv.DictReader(stream)} == {
                row['key']: row['issue_date'] for row in published
            }

        with patch('collect.pull', side_effect=OSError('isolated Gilbert test timeout')):
            failure = collect.run(source, retained, public, as_of=AS_OF)
        assert failure['status'] == 'failed' and failure['retained_count'] == len(expected)
        assert failure['last_successful_refresh'] == health['last_successful_refresh']
        assert collect.load_json(public / 'data' / 'permits.json', {})['permits'] == published
        assert feeds == {name: (public / 'feeds' / f'{name}.xml').read_bytes() for name in collect.FEEDS}
    return len(previous)


def main():
    sources = collect.configured_sources(collect.load_json(ROOT / 'source.json', {}))
    gilbert = next(source for source in sources if source['issuer'] == 'Gilbert')
    records = verify_official_source(gilbert)
    retained = verify_replay(gilbert, records)
    print(json.dumps({
        'windows': WINDOWS,
        'records': {key: row['issue_date'] for key, row in sorted(records.items())},
        'retained_before_replay': retained,
        'controls': CONTROLS,
        'failure_kept_records_and_rss': True,
    }, indent=2))


if __name__ == '__main__':
    main()
