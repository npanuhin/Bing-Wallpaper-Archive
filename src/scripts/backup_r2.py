import datetime
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cloudflare import CloudflareR2, R2_CONFIG

BACKUPS_ROOT = Path(__file__).resolve().parent / 'backups'
MAX_WORKERS = 16
MAX_RETRIES = 5


def iter_object_pages(r2: CloudflareR2, bucket_name: str, prefix: str = ''):
    continuation_token = None

    while True:
        params = {'Bucket': bucket_name, 'Prefix': prefix}
        if continuation_token:
            params['ContinuationToken'] = continuation_token

        response = r2.client.list_objects_v2(**params)
        page = response.get('Contents', [])
        if page:
            yield page

        if not response.get('IsTruncated'):
            break
        continuation_token = response['NextContinuationToken']


def download_one(r2: CloudflareR2, bucket_name: str, backup_dir: Path, obj: dict) -> tuple[str, str, int]:
    key = obj['Key']
    size = int(obj['Size'])

    if key.endswith('/'):
        (backup_dir / key).mkdir(parents=True, exist_ok=True)
        return ('skipped', key, 0)

    target = backup_dir / key
    if target.is_file() and target.stat().st_size == size:
        return ('skipped', key, size)

    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_target = target.with_name(target.name + '.part')

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            r2.client.download_file(bucket_name, key, str(tmp_target))
            tmp_target.replace(target)
            return ('downloaded', key, size)
        except Exception:
            if tmp_target.exists():
                tmp_target.unlink(missing_ok=True)
            if attempt == MAX_RETRIES:
                raise
            time.sleep(min(2 ** attempt, 16))
    raise RuntimeError(f'Failed to download {key} after {MAX_RETRIES} attempts')


def main():
    bucket_name = R2_CONFIG['bucket_name']
    r2 = CloudflareR2()

    timestamp = datetime.datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
    backup_dir = BACKUPS_ROOT / timestamp
    backup_dir.mkdir(parents=True, exist_ok=True)
    print(f'Streaming backup from R2 bucket {bucket_name!r} to {backup_dir}...')

    downloaded = 0
    skipped = 0
    failed: list[tuple[str, Exception]] = []
    completed = 0
    listed = 0
    listing_done = False

    def drain_done(pending: dict):
        nonlocal completed, downloaded, skipped
        done = [f for f in pending if f.done()]
        for future in done:
            key = pending.pop(future)
            completed += 1
            try:
                status, _, _ = future.result()
                if status == 'downloaded':
                    downloaded += 1
                else:
                    skipped += 1
            except Exception as exc:
                failed.append((key, exc))
                print(f'ERROR downloading {key}: {exc}')

            if completed % 250 == 0:
                pct = (completed / listed * 100) if listed else 0.0
                suffix = '' if listing_done else ' [listing...]'
                print(
                    f'Progress: {completed}/{listed} ({pct:.1f}%){suffix}'
                    f' (downloaded={downloaded}, skipped={skipped}, failed={len(failed)})'
                )

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        pending = {}
        for page in iter_object_pages(r2, bucket_name):
            listed += len(page)
            for obj in page:
                pending[executor.submit(download_one, r2, bucket_name, backup_dir, obj)] = obj['Key']
            drain_done(pending)

        listing_done = True
        for future in as_completed(list(pending)):
            key = pending.pop(future)
            completed += 1
            try:
                status, _, _ = future.result()
                if status == 'downloaded':
                    downloaded += 1
                else:
                    skipped += 1
            except Exception as exc:
                failed.append((key, exc))
                print(f'ERROR downloading {key}: {exc}')

            if completed % 250 == 0 or completed == listed:
                pct = (completed / listed * 100) if listed else 100.0
                print(
                    f'Progress: {completed}/{listed} ({pct:.1f}%)'
                    f' (downloaded={downloaded}, skipped={skipped}, failed={len(failed)})'
                )

    print(f'\nDone! Total={listed}, downloaded={downloaded}, skipped={skipped}, failed={len(failed)}')
    if failed:
        sys.exit(1)


if __name__ == '__main__':
    main()
