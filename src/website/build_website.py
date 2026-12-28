import argparse
import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
import os
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict
from io import BytesIO

from jinja2 import Environment
import requests
from PIL import Image, ImageDraw

sys.path.append('../')
from system_utils import mkpath, PATH
from structures import ApiEntry
from Region import REGIONS
from api import write_json
from website.statuspage_generator import generate_status_page
from image_stats import calculate_average_image_size

WEBSITE_SOURCES_ROOT = mkpath(PATH.WEBSITE, 'src')
WEBSITE_SYS_ROOT = mkpath(PATH.WEBSITE, 'root')
WEBSITE_ASSETS_PATH = mkpath(PATH.WEBSITE_ROOT, 'assets')

LATEST_IMAGE_SVG_TEMPLATE = mkpath(PATH.WEBSITE, 'latest.template.svg')

WEBSITE_INITIAL_IMAGE_PATH = mkpath(WEBSITE_ASSETS_PATH, 'initial-image.jpg')

INITIAL_IMAGE_WIDTH = 1920
INITIAL_IMAGE_HEIGHT = 1080

README_IMAGE_WEBP_PATH = mkpath(PATH.WEBSITE_ROOT, 'latest.webp')
README_IMAGE_SVG_PATH = mkpath(PATH.WEBSITE_ROOT, 'latest.svg')
README_IMAGE_RADIUS = 30  # Based on height=1080


def gen_api_endpoints(region_to_api: dict[str, list[ApiEntry]]):
    root = PATH.WEBSITE_ROOT

    all_json_data = {
        region_id: [asdict(entry) for entry in api]
        for region_id, api in region_to_api.items()
    }

    # /all.json
    os.makedirs(root, exist_ok=True)
    write_json(all_json_data, [mkpath(root, 'all.json')])
    write_json(all_json_data, [mkpath(root, 'all.min.json')], minify=True)

    for region_id, api in region_to_api.items():
        country, lang = region_id.split('-')
        region_data = all_json_data[region_id]
        os.makedirs(mkpath(root, country, lang), exist_ok=True)

        # By country: /{country}-{lang}.json and /{country}/{lang}.json
        write_json(region_data, [
            mkpath(root, f'{region_id}.json'),
            mkpath(root, country, f'{lang}.json'),
        ])
        write_json(region_data, [
            mkpath(root, f'{region_id}.min.json'),
            mkpath(root, country, f'{lang}.min.json'),
        ], minify=True)

        # By year
        years = sorted(set(entry.date.year for entry in api))
        for year in years:
            year_data = [
                entry_json
                for entry, entry_json in zip(api, region_data)
                if entry.date.year == year
            ]
            write_json(year_data, [
                mkpath(root, f'{region_id}.{year}.json'),
                mkpath(root, country, f'{lang}.{year}.json'),
                mkpath(root, country, lang, f'{year}.json'),
            ])
            write_json(year_data, [
                mkpath(root, f'{region_id}.{year}.min.json'),
                mkpath(root, country, f'{lang}.{year}.min.json'),
                mkpath(root, country, lang, f'{year}.min.json'),
            ], minify=True)

        # By month
        months = sorted(set((entry.date.year, entry.date.month) for entry in api))
        for year, month in months:
            month_data = [
                entry_json
                for entry, entry_json in zip(api, region_data)
                if entry.date.year == year and entry.date.month == month
            ]
            month_str = f'{month:02d}'
            write_json(month_data, [
                mkpath(root, f'{region_id}.{year}.{month_str}.json'),
                mkpath(root, country, f'{lang}.{year}.{month_str}.json'),
                mkpath(root, country, lang, f'{year}.{month_str}.json'),
            ])
            write_json(month_data, [
                mkpath(root, f'{region_id}.{year}.{month_str}.min.json'),
                mkpath(root, country, f'{lang}.{year}.{month_str}.min.json'),
                mkpath(root, country, lang, f'{year}.{month_str}.min.json'),
            ], minify=True)


def gen_github_initial_image(image_content: bytes):
    # Generate WebP with rounded corners
    with Image.open(BytesIO(image_content)) as img:
        img = img.convert('RGBA')
        width, height = img.size
        radius = round(height * README_IMAGE_RADIUS / INITIAL_IMAGE_HEIGHT)

        mask = Image.new('L', img.size, 0)
        draw = ImageDraw.Draw(mask)
        draw.rounded_rectangle((0, 0) + img.size, radius=radius, fill=255)
        img.putalpha(mask)

        cwebp = shutil.which('cwebp')
        if cwebp is not None:
            with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as tmp:
                tmp_png = tmp.name
            try:
                img.save(tmp_png, 'png', compress_level=1)
                subprocess.run(
                    [cwebp, '-quiet', '-q', '80', '-m', '6', '-mt', tmp_png, '-o', README_IMAGE_WEBP_PATH],
                    check=True,
                )
            finally:
                if os.path.exists(tmp_png):
                    os.remove(tmp_png)
        else:
            img.save(README_IMAGE_WEBP_PATH, 'webp', quality=80, method=6)

    # Generate SVG with rounded corners
    with open(LATEST_IMAGE_SVG_TEMPLATE, 'r') as file:
        svg_template = file.read()

    base64_image = base64.b64encode(image_content).decode('utf-8')
    image_data_uri = f'data:image/jpeg;base64,{base64_image}'

    svg_content = (svg_template
                   .replace('{width}', str(width))
                   .replace('{height}', str(height))
                   .replace('{radius}', str(radius))
                   .replace('{image_url}', image_data_uri))

    with open(README_IMAGE_SVG_PATH, 'w') as file:
        file.write(svg_content)


def gen_website_initial_image(image_content: bytes):
    os.makedirs(WEBSITE_ASSETS_PATH, exist_ok=True)

    with Image.open(BytesIO(image_content)) as img:
        img = img.convert('RGB')

        original_width, original_height = img.size

        width_ratio = INITIAL_IMAGE_WIDTH / original_width
        height_ratio = INITIAL_IMAGE_HEIGHT / original_height

        if width_ratio >= height_ratio:
            new_width = INITIAL_IMAGE_WIDTH
            new_height = round(original_height * width_ratio)
        else:
            new_height = INITIAL_IMAGE_HEIGHT
            new_width = round(original_width * height_ratio)

        img = img.resize((new_width, new_height), Image.Resampling.LANCZOS)

        img.save(WEBSITE_INITIAL_IMAGE_PATH, 'jpeg', quality=60, optimize=True)


def update_home_page(initial_image_data: ApiEntry):
    index_html_path = mkpath(PATH.WEBSITE_ROOT, 'index.html')
    with open(index_html_path, 'r', encoding='utf-8') as file:
        html = file.read()

    template = Environment(autoescape=False).from_string(html)
    rendered_html = template.render(
        initial_title=initial_image_data.title or '',
        initial_image_url=initial_image_data.url or '',
        initial_description=initial_image_data.description or '',
    )

    with open(index_html_path, 'w', encoding='utf-8') as file:
        file.write(rendered_html)


def update_download_page():
    download_html_path = mkpath(PATH.WEBSITE_ROOT, 'download', 'index.html')
    if not os.path.isfile(download_html_path):
        return

    avg_size_bytes = round(calculate_average_image_size())

    with open(download_html_path, 'r', encoding='utf-8') as file:
        html = file.read()

    template = Environment(autoescape=False).from_string(html)
    rendered_html = template.render(
        avg_image_size_bytes=avg_size_bytes,
    )

    with open(download_html_path, 'w', encoding='utf-8') as file:
        file.write(rendered_html)


def add_headers():
    shutil.copyfile(
        mkpath(PATH.WEBSITE, '_headers'),
        mkpath(WEBSITE_SYS_ROOT, '_headers')
    )


def build_website(*, dev: bool = False):
    if not os.path.isdir(PATH.WEBSITE_ROOT):
        sys.stderr.write(f'Error: Build directory "{PATH.WEBSITE_ROOT}" not found.\n')
        sys.stderr.write('Please build the website before this script.\n')
        sys.exit(1)

    region_to_api = {
        f'{region.api_country}-{region.api_lang}': region.read_api()
        for region in REGIONS
    }

    initial_image_data = region_to_api['ROW-en'][-1]
    assert initial_image_data.url is not None
    image_content = requests.get(initial_image_data.url).content

    tasks: list[tuple[str, object]] = [('Status page', lambda: generate_status_page(region_to_api))]
    if not dev:
        webp_encoder = 'cwebp' if shutil.which('cwebp') is not None else 'Pillow'
        tasks.append((f'GitHub initial image ({webp_encoder})', lambda: gen_github_initial_image(image_content)))
        tasks.append(('API endpoints', lambda: gen_api_endpoints(region_to_api)))

    tasks.append(('Download page', update_download_page))

    if not dev:
        tasks.append(('Website initial image', lambda: gen_website_initial_image(image_content)))

    tasks.append(('Home page', lambda: update_home_page(initial_image_data)))
    tasks.append(('Headers', add_headers))

    max_workers = min(len(tasks), os.cpu_count() or 4)
    print(f'Running {len(tasks)} tasks in parallel (workers={max_workers}):')
    for name, _ in tasks:
        print(f'  - {name}')

    def run_task(name: str, func) -> tuple[str, float]:
        start = time.perf_counter()
        func()
        return name, time.perf_counter() - start

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = [executor.submit(run_task, name, func) for name, func in tasks]
        for future in as_completed(futures):
            name, elapsed = future.result()
            print(f'Done: {name} in {elapsed:.1f}s')


def _parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument('--dev', action='store_true', help='Fast dev build (skip webp/svg and non-year JSON endpoints).')
    return p.parse_args(argv)


if __name__ == '__main__':
    args = _parse_args(sys.argv[1:])
    build_website(dev=args.dev)
