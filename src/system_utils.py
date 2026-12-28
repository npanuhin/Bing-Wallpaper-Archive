import builtins
import json
import os
import shutil
from pathlib import Path
from threading import Lock
from typing import Any, NoReturn

import requests


def mkpath(*paths: str):
    return os.path.normpath(os.path.join(*paths))


class PATH:
    SRC = mkpath(os.path.dirname(__file__))
    ROOT = mkpath(SRC, '../')
    API = mkpath(ROOT, 'api')
    CACHE = mkpath(SRC, 'cache')
    CONFIGS = mkpath(SRC, 'configs')

    WEBSITE = mkpath(SRC, 'website')
    WEBSITE_ROOT = mkpath(WEBSITE, 'root', '_website')


def posixpath(path: str) -> str:
    return Path(path).as_posix()


_PRINT_LOCK = Lock()
_builtin_print = builtins.print


def print_async(*args: Any, **kwargs: Any) -> None:
    with _PRINT_LOCK:
        _builtin_print(*args, **kwargs)


builtins.print = print_async


def warn(message: str):
    print(f'\n⚠ Warning ⚠\n{message}\n')


def error(message: str) -> NoReturn:
    print(f'\n✖ Error ✖\n{message}\n')
    raise RuntimeError(message)


DEFAULT_REQUEST_TIMEOUT = 30


def fetch_json(url: str, *args: Any, timeout: float = DEFAULT_REQUEST_TIMEOUT, **kwargs: Any) -> Any:
    r = requests.get(url, *args, timeout=timeout, **kwargs)
    try:
        return r.json()
    except Exception:
        error(f'Failed to fetch JSON from {r.url}')


# ----------------------------------------------------- Run cache ------------------------------------------------------

def clear_cache() -> None:
    if os.path.isdir(PATH.CACHE):
        shutil.rmtree(PATH.CACHE)


def _cache_path(name: str) -> str:
    return mkpath(PATH.CACHE, f'{name}.json')


def read_cache(name: str, key: str | None = None) -> Any:
    path = _cache_path(name)
    if not os.path.isfile(path):
        return None
    try:
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError):
        return None
    if key is None:
        return data
    if isinstance(data, dict):
        return data.get(key)
    return None


def write_cache(name: str, value: Any, key: str | None = None) -> None:
    os.makedirs(PATH.CACHE, exist_ok=True)
    path = _cache_path(name)
    if key is None:
        data = value
    else:
        data = {}
        if os.path.isfile(path):
            try:
                with open(path, 'r', encoding='utf-8') as f:
                    existing = json.load(f)
                if isinstance(existing, dict):
                    data = existing
            except (OSError, json.JSONDecodeError):
                data = {}
        data[key] = value
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
