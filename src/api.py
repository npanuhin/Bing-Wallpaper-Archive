import datetime
import json
import os
import re
from dataclasses import asdict

from structures import ApiEntry, DATE_FORMAT

_LOCATION_ARRAY_RE = re.compile(
    r'^(\t+"location": )\[\s*(-?\d+(?:\.\d+)?),\s*(-?\d+(?:\.\d+)?)\s*\]',
    re.MULTILINE,
)


def write_json(data, paths: list[str], minify: bool = False):
    text = json.dumps(
        data,
        ensure_ascii=False,
        indent=None if minify else '\t',
        separators=(',', ':') if minify else None,
        default=lambda item: item.isoformat() if isinstance(item, (datetime.date, datetime.datetime)) else item,
    )
    if not minify:
        text = _LOCATION_ARRAY_RE.sub(r'\1[\2, \3]', text)
    content = text.encode('utf-8')

    for path in paths:
        with open(path, 'wb') as file:
            file.write(content)


def read_api(api_path: str) -> list[ApiEntry]:
    if not os.path.isfile(api_path):
        return []

    with open(api_path, 'r', encoding='utf-8') as file:
        return [
            ApiEntry(
                **parsed_json | {
                    'date': datetime.datetime.strptime(parsed_json['date'], DATE_FORMAT).date(),
                    'location': tuple(parsed_json['location']) if parsed_json.get('location') is not None else None,
                }
            )
            for parsed_json in json.load(file)
        ]


def write_api(api: list[ApiEntry], output_path: str, minify: bool = False):
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    write_json(
        [asdict(entry) for entry in api],
        [output_path],
        minify=minify
    )
