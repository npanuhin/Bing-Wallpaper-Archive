from concurrent.futures import ThreadPoolExecutor
import urllib.request

import pytest

BASE_URL = 'https://bing.npanuhin.me'

LIVE_ENDPOINTS = [
    # All endpoints
    '/all.json',
    '/all.min.json',

    # Entire region - canonical and rewritten (dashed)
    '/US/en.json',
    '/US/en.min.json',
    '/US-en.json',
    '/US-en.min.json',
    '/ROW/en.json',
    '/ROW-en.json',

    # Region by year - dotted and nested and rewritten
    '/US/en.2024.json',
    '/US/en.2024.min.json',
    '/US/en/2024.json',
    '/US/en/2024.min.json',
    '/US-en.2024.json',
    '/US-en.2024.min.json',

    # Region by month - dotted and nested and rewritten
    '/US/en.2024.01.json',
    '/US/en.2024.01.min.json',
    '/US/en/2024.01.json',
    '/US/en/2024.01.min.json',
    '/US-en.2024.01.json',
    '/US-en.2024.01.min.json',

    # Images / Media rewrites
    '/US/en/2024-01-01.jpg',
    '/US-en/2024-01-01.jpg',
    '/US-en-2024-01-01.jpg',

    # Website static pages
    '/',
    '/status',
]


def _fetch_endpoint(path: str) -> tuple[str, int, str, Exception | None]:
    url = f'{BASE_URL}{path}'
    req = urllib.request.Request(
        url,
        headers={'User-Agent': 'Mozilla/5.0 (Bing-Wallpaper-Archive Live Test)'}
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as res:
            return path, res.status, res.headers.get('Content-Type', ''), None
    except Exception as exc:
        return path, 0, '', exc


@pytest.fixture(scope='module')
def live_responses() -> dict[str, tuple[int, str, Exception | None]]:
    with ThreadPoolExecutor(max_workers=len(LIVE_ENDPOINTS)) as executor:
        return {
            path: (status, content_type, err)
            for path, status, content_type, err in executor.map(_fetch_endpoint, LIVE_ENDPOINTS)
        }


@pytest.mark.live
@pytest.mark.parametrize('path', LIVE_ENDPOINTS)
def test_live_endpoint(path: str, live_responses: dict[str, tuple[int, str, Exception | None]]):
    url = f'{BASE_URL}{path}'
    status, content_type, err = live_responses[path]
    assert err is None, f'Request failed for {url}: {err}'
    assert status == 200, f'Expected 200 for {url}, got {status}'
    if path.endswith('.json'):
        assert 'application/json' in content_type or 'text/json' in content_type
    elif path.endswith('.jpg'):
        assert 'image/jpeg' in content_type
