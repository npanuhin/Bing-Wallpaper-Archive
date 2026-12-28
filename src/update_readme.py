import math
import os
import re

from Region import ROW
from system_utils import mkpath, PATH
from image_stats import calculate_average_image_size


def update_html_attribute(text, tag_id, attr, value):
    pattern = rf'(id="{tag_id}" [^>]*?{attr}=").*?(")'
    return re.sub(pattern, rf'\1{value}\2', text)


def update_html_text(text, tag_id, value):
    pattern = rf'(<(?P<tag>[^\s>]+)[^>]*id="{tag_id}"[^>]*>).*?(</(?P=tag)>)'
    return re.sub(pattern, rf'\1{value}\3', text, flags=re.DOTALL)


def format_size_value(size_mb: float) -> str:
    if size_mb > 10:
        digits = 0
    elif size_mb > 1:
        digits = 1
    else:
        digits = 2

    factor = 10 ** digits
    v = math.ceil(size_mb * factor) / factor

    s = f'{v:.{digits}f}'
    if digits > 0:
        s = s.rstrip('0').rstrip('.')
    return s


def format_endpoint_size(size_bytes, can_increase=False):
    size_mb = size_bytes / (1000 * 1000)
    val = format_size_value(size_mb)

    digits_count = sum(c.isdigit() for c in val)
    has_dot = '.' in val

    res = '~' + val
    if not has_dot:
        res = '\xa0' + res

    missing_digits = max(0, 3 - digits_count)
    if missing_digits > 0:
        res = ('\u2002' * missing_digits) + res

    res += '\xa0MB\xa0'
    res += '↑' if can_increase else '\xa0'

    return res


ENDPOINT_PATTERNS = {
    'all': re.compile(r'all\.json'),
    'country': re.compile(r'(?:[A-Z]{2}-[a-z]{2}|[A-Z]{2}/[a-z]{2})\.json'),
    'year': re.compile(r'(?:[A-Z]{2}-[a-z]{2}|[A-Z]{2}/[a-z]{2})\.\d{4}\.json'),
    'month': re.compile(r'(?:[A-Z]{2}-[a-z]{2}|[A-Z]{2}/[a-z]{2})\.\d{4}\.\d{2}\.json'),
}


def get_endpoint_avg_sizes() -> dict[str, float]:
    if not os.path.isdir(PATH.WEBSITE_ROOT):
        raise FileNotFoundError(f'Website root directory not found: {PATH.WEBSITE_ROOT}')

    totals = {name: 0 for name in ENDPOINT_PATTERNS}
    counts = {name: 0 for name in ENDPOINT_PATTERNS}

    for root, _, files in os.walk(PATH.WEBSITE_ROOT):
        for f in files:
            if '.min.' in f:
                continue
            full_path = mkpath(root, f)
            rel_path = os.path.relpath(full_path, PATH.WEBSITE_ROOT).replace('\\', '/')
            size: int | None = None
            for name, pattern in ENDPOINT_PATTERNS.items():
                if pattern.fullmatch(rel_path) or pattern.fullmatch(f):
                    if size is None:
                        size = os.path.getsize(full_path)
                    totals[name] += size
                    counts[name] += 1

    return {
        name: totals[name] / counts[name] if counts[name] else 0.0
        for name in ENDPOINT_PATTERNS
    }


def format_endpoint_size_cell(size_bytes: float, can_increase: bool = False) -> str:
    return f'\n        {format_endpoint_size(size_bytes, can_increase)}\n      '


def update_readme():
    LATEST_IMAGE = ROW.read_api()[-1]
    print(f'Last ROW image: {LATEST_IMAGE.date}')

    with open('../README.md', 'r', encoding='utf-8') as file:
        readme = file.read()

    # Update last image info
    readme = update_html_attribute(readme, 'last_image_link', 'href', LATEST_IMAGE.url)
    readme = update_html_attribute(readme, 'last_image', 'title', LATEST_IMAGE.title)
    readme = update_html_attribute(readme, 'last_image', 'alt', LATEST_IMAGE.title)

    # badge_date = LATEST_IMAGE.date.strftime('%Y-%m-%d')
    # badge_formatted_date = badge_date.replace("-", "--")
    # badge_url = f"https://img.shields.io/badge/Last_image-{badge_formatted_date}-informational?style=flat"
    #
    # readme = update_html_attribute(readme, 'last_image_badge', 'alt', f"Last image: {badge_date}")
    # readme = update_html_attribute(readme, 'last_image_badge', 'src', badge_url)

    # Update sizes
    sizes = get_endpoint_avg_sizes()
    readme = update_html_text(readme, 'endpoint_everything_size',
                              format_endpoint_size_cell(sizes['all'], can_increase=True))
    readme = update_html_text(readme, 'endpoint_country_size',
                              format_endpoint_size_cell(sizes['country'], can_increase=True))
    readme = update_html_text(readme, 'endpoint_year_size',
                              format_endpoint_size_cell(sizes['year'], can_increase=False))
    readme = update_html_text(readme, 'endpoint_month_size',
                              format_endpoint_size_cell(sizes['month'], can_increase=False))

    # Update image size (approximate)
    size_image = calculate_average_image_size()
    print(f'Average recent file size: {format_endpoint_size(size_image)}')

    readme = update_html_text(readme, 'endpoint_image_size',
                              f'<b>{format_endpoint_size(size_image, can_increase=False)}</b>')

    with open('../README.md', 'w', encoding='utf-8') as file:
        file.write(readme)

    print('README updated')


if __name__ == '__main__':
    update_readme()
