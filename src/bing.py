import argparse
import dataclasses
import datetime
import os
import sys
import urllib.parse
from shutil import rmtree
from collections.abc import Iterable
from typing import Any

from ApiPostprocessor import postprocessor
from Region import REGIONS, Region
from anticorrupt import fetch_valid_image
from bing_utils import extract_base_url, get_uhd_url
from cloudflare import CloudflareR2
from structures import ApiEntry, DATE_FORMAT
from system_utils import mkpath, posixpath, warn, fetch_json
from telegram import TelegramNotifier

storage = CloudflareR2()
notifier = TelegramNotifier()


def parse_date(date_string: str) -> datetime.date | None:
    date_string = date_string.strip()

    if '_' in date_string:
        datetime_format = '%Y%m%d_%H%M'
        has_time = True
    elif len(date_string) == 12:
        datetime_format = '%Y%m%d%H%M'
        has_time = True
    elif len(date_string) == 8:
        datetime_format = '%Y%m%d'
        has_time = False
    else:
        warn(f'parse_date: unexpected date format: {date_string!r}')
        return None

    try:
        parsed = datetime.datetime.strptime(date_string, datetime_format)
        print(f'[Date parsing] parsed {date_string!r} with {datetime_format!r} -> {parsed}')
    except ValueError:
        warn(f'parse_date: cannot parse date string: {date_string!r}')
        return None

    if has_time and parsed.hour >= 15:
        # TODO: explain in docs
        # TODO: Check if this is correct with '%Y%m%d'
        parsed = parsed + datetime.timedelta(days=1)

    return parsed.date()


def add_entry(api_by_date: dict[datetime.date, ApiEntry], new_entry: ApiEntry) -> bool:
    """
    :return: True if the `api_by_date` was modified, False otherwise
    """

    date = new_entry.date

    if date not in api_by_date:
        api_by_date[date] = new_entry
        return True

    old_entry = api_by_date[date]

    if old_entry.bing_url != new_entry.bing_url:
        warn(f'Force-rewriting api for {date} due to Bing URL change:\n'
             f'"{old_entry.bing_url}" -> "{new_entry.bing_url}"')
        api_by_date[date] = new_entry
        return True

    updates: dict[str, Any] = {}

    for field in dataclasses.fields(ApiEntry):
        key = field.name
        if key == 'date':
            continue

        new_value = getattr(new_entry, key)
        if new_value is None:
            continue

        old_value = getattr(old_entry, key)
        if old_value is None:
            updates[key] = new_value
            continue

        if old_value == new_value:
            continue

        match key:
            case 'description':
                if old_value.startswith(new_value):
                    continue

            case 'title' | 'caption':  # TODO
                new_value = new_value.replace('’', "'")

        if old_value != new_value:
            # TODO: No alert if new_value.startswith(old_value)
            warn(f'Rewriting key `{key}` for {date}:\n{old_value}\nvs\n{new_value}')
            updates[key] = new_value

    if updates:
        api_by_date[date] = dataclasses.replace(old_entry, **updates)

    return bool(updates)


def upload_image(region: Region, date: datetime.date, bing_url: str) -> str:
    filename = date.strftime(DATE_FORMAT) + '.jpg'
    temp_image_path = mkpath('_temp', filename)

    content = fetch_valid_image(bing_url)
    with open(temp_image_path, 'wb') as file:
        file.write(content)

    new_url = storage.upload_file(
        temp_image_path,
        posixpath(mkpath(region.api_country.upper(), region.api_lang.lower(), filename)),
        skip_exists=False
    )
    return new_url


def update_from_hp_image_archive(region: Region, bing_url_mapping: dict[str, str]) -> Iterable[ApiEntry]:
    # https://www.bing.com/HPImageArchive.aspx?format=js&idx=0&n=100&mkt=en-US&setlang=en&cc=US
    print('Getting caption, image and image url from bing.com/HPImageArchive.aspx...')
    # TODO: extract title and copyright

    data = fetch_json(
        'https://www.bing.com/HPImageArchive.aspx',
        params={'mkt': region, 'setlang': region.lang, 'cc': region.country, 'format': 'js', 'idx': 0, 'n': 100}
    )['images']

    for image_data in data:
        date = parse_date(image_data['fullstartdate'].strip())
        if date is None:
            warn(f'Cannot parse date:\n{image_data}')
            continue

        caption = image_data['title'].strip()
        bing_url = get_uhd_url(region, image_data['urlbase'].strip())

        if bing_url not in bing_url_mapping:
            bing_url_mapping[bing_url] = upload_image(region, date, bing_url)

        yield ApiEntry(
            date=date,
            caption=caption,
            bing_url=bing_url,
            url=bing_url_mapping[bing_url]
        )


def parse_maplink_location(maplink_url: str | None) -> tuple[float, float] | None:
    if not maplink_url:
        return None
    try:
        parsed = urllib.parse.urlparse(maplink_url)
        pp = urllib.parse.parse_qs(parsed.query).get('pp', [None])[0]
        if not pp:
            return None
        coords_part = pp.split(';', 1)[0]
        lat_str, lon_str = coords_part.split(',', 1)
        return (float(lat_str), float(lon_str))
    except (ValueError, IndexError):
        warn(f'parse_maplink_location: cannot parse MapLink URL: {maplink_url!r}')
        return None


def update_from_hp_api_model(region: Region, bing_url_mapping: dict[str, str]) -> Iterable[ApiEntry]:
    # https://www.bing.com/hp/api/model?mkt=en-US&setlang=en&cc=US
    print('Getting title, caption, copyright, description and image url from bing.com/hp/api/model...')

    data = fetch_json(
        'https://www.bing.com/hp/api/model',
        params={'mkt': region, 'setlang': region.lang, 'cc': region.country}
    )['MediaContents']

    for image_data in data:
        date = parse_date(image_data['Ssd'].strip())
        if date is None:
            warn(f'Cannot parse date:\n{image_data}')
            continue

        title = image_data['ImageContent']['Title'].strip()
        caption = image_data['ImageContent']['Headline'].strip()
        copyright = image_data['ImageContent']['Copyright'].strip()
        base_url = extract_base_url(image_data['ImageContent']['Image']['Url'].strip())
        bing_url = get_uhd_url(region, base_url)

        description = image_data['ImageContent']['Description'].strip()
        description = description.replace('  ', ' ')  # Fix for double spaces
        maplink_url = (image_data['ImageContent'].get('MapLink') or {}).get('Url')
        location = parse_maplink_location(maplink_url)

        if bing_url not in bing_url_mapping:
            bing_url_mapping[bing_url] = upload_image(region, date, bing_url)

        yield ApiEntry(
            date=date,
            title=title,
            caption=caption,
            copyright=copyright,
            description=description,
            location=location,
            bing_url=bing_url,
            url=bing_url_mapping[bing_url]
        )


def update_from_hp_image_gallery(region: Region, bing_url_mapping: dict[str, str]) -> Iterable[ApiEntry]:
    # https://www.bing.com/hp/api/v1/imagegallery?format=json&mkt=en-US&setlang=en&cc=US
    print('Getting title, subtitle, copyright, description and image url from bing.com/hp/api/v1/imagegallery...')
    data = fetch_json(
        'https://www.bing.com/hp/api/v1/imagegallery',
        params={'mkt': region, 'setlang': region.lang, 'cc': region.country, 'format': 'json'}
    )['data']['images']

    for image_data in data:
        date = parse_date(image_data['isoDate'].strip())
        if date is None:
            warn(f'Cannot parse date:\n{image_data}')
            continue

        title = image_data['title'].strip()
        subtitle = image_data['caption'].strip()
        copyright = image_data['copyright'].strip()

        description = image_data['description'].strip()
        i = 2
        while image_data.get(f'descriptionPara{i}') is not None:
            description += '\n' + image_data[f'descriptionPara{i}'].strip()
            i += 1
        description = description.strip().replace('  ', ' ')  # Fix for double spaces

        base_url = extract_base_url(image_data['imageUrls']['landscape']['ultraHighDef'].strip())
        bing_url = get_uhd_url(region, base_url)

        if bing_url not in bing_url_mapping:
            bing_url_mapping[bing_url] = upload_image(region, date, bing_url)

        yield ApiEntry(
            date=date,
            title=title,
            subtitle=subtitle,
            copyright=copyright,
            description=description,
            bing_url=bing_url,
            url=bing_url_mapping[bing_url]
        )


def update(region: Region):
    print(f'Updating {repr(region)}...')

    os.makedirs('_temp', exist_ok=True)

    api_by_date = {item.date: item for item in region.read_api()}
    # bing_url_mapping = {item.bing_url: item.url for item in api_by_date.values() if item.bing_url and item.url}
    bing_url_mapping = {}  # Force uploading (rewriting) all available images

    for update_func in (
        update_from_hp_image_archive,
        update_from_hp_api_model,
        update_from_hp_image_gallery
    ):
        for entry in update_func(region, bing_url_mapping):
            add_entry(api_by_date, entry)

    if os.path.isdir('_temp'):
        rmtree('_temp')

    region.write_api(
        postprocessor.process_api(list(api_by_date.values()))
    )
    print()


def _resolve_regions(regions_arg: str | None) -> list[Region]:
    if not regions_arg:
        return list(REGIONS)

    wanted = {r.strip() for r in regions_arg.split(',') if r.strip()}
    selected = [
        r for r in REGIONS
        if str(r) in wanted or f'{r.api_country}-{r.api_lang}' in wanted
    ]
    matched = {str(r) for r in selected} | {f'{r.api_country}-{r.api_lang}' for r in selected}
    unknown = sorted(wanted - matched)
    if unknown:
        raise ValueError(f'Unknown region(s): {", ".join(unknown)}')
    return selected


def update_all(regions: list[Region] | None = None):
    target_regions = regions if regions is not None else list(REGIONS)

    errors: list[str] = []
    for region in target_regions:
        try:
            update(region)
        except Exception as exc:
            errors.append(f'{region}: {exc}')

    if errors:
        message = 'Bing Wallpaper Archive update failed:\n' + '\n'.join(f'- {e}' for e in errors)
        print(message, file=sys.stderr)
        notifier.send(message)
        sys.exit(1)


# ---------------------------------------------------- Development -----------------------------------------------------

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--regions', help='Comma-separated list of regions to update (default: all)')
    args = parser.parse_args()
    update_all(_resolve_regions(args.regions))
