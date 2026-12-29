## Running

Use `src/run.py` from the repository root:

```sh
python src/run.py build   # Rebuild website and update README.md
python src/run.py check   # Run syntax checks and tests
python src/run.py bing    # Update the Archive (uploads to Cloudflare R2!)
```

Optional: install `cwebp` (`winget install Google.Libwebp` on Windows, `sudo apt-get install webp` on Ubuntu) to speed up WebP generation during `build`; otherwise Pillow is used.

## Code Quality

```sh
ruff check && pyrefly check && pytest
```

## Bing update times (UTC)

All 3 official endpoints update simultaneously at `:01`–`:02` seconds past the listed UTC minute (winter time; DST regions shift by `-1h` in summer).

Example assuming the update happens on **Dec 24** (UTC):

| Regions | Local TZ | Publish (UTC) | Local time | `HPImageArchive.aspx` (`fullstartdate`, UTC) | `hp/api/model` (`Ssd`, local) | `hp/api/v1/imagegallery` (`isoDate`, prev image) |
|---|---|---|---|---|---|---|
| `en-GB` | UTC+0 | `00:00` | Dec 24 `00:00` | `202612240000` (Dec 24) | `20261224` (Dec 24) | `20261223` (Dec 23) |
| `pt-BR` | UTC−3 | `03:00` | Dec 24 `00:00` | `202612240300` (Dec 24) | `20261224` (Dec 24) | `20261223` (Dec 23) |
| `en-CA`, `fr-CA` | UTC−5 | `05:00` | Dec 24 `00:00` | `202612240500` (Dec 24) | `20261224` (Dec 24) | `20261223` (Dec 23) |
| `en-US`, `ROW` | UTC−8 | `08:00` | Dec 24 `00:00` | `202612240800` (Dec 24) | `20261224` (Dec 24) | `20261223` (Dec 23) |
| `ja-JP` | UTC+9 | `15:00` | Dec 25 `00:00` | `202612241500` (Dec 24) | `20261225` (Dec 25) | `20261224` (Dec 24) |
| `zh-CN` | UTC+8 | `16:00` | Dec 25 `00:00` | `202612241600` (Dec 24) | `20261225` (Dec 25) | `20261224` (Dec 24) |
| `en-IN` | UTC+5:30 | `18:30` | Dec 25 `00:00` | `202612241830` (Dec 24) | `20261225` (Dec 25) | `20261224` (Dec 24) |
| `de-DE`, `fr-FR`, `it-IT`, `es-ES` | UTC+1 | `23:00` | Dec 25 `00:00` | `202612242300` (Dec 24) | `20261225` (Dec 25) | `20261224` (Dec 24) |

> `HPImageArchive.aspx` and `hp/api/model` always return the **same newest image** — they just format its date in UTC vs. local time. `hp/api/v1/imagegallery` always returns the **previous day's image** (`-1` day vs. `hp/api/model`). In `src/bing.py`, `parse_date()` adds `+1 day` when `fullstartdate` hour `>= 15` so both match the local date.

Cron schedule (`+5 min` after each publish slot, UTC):

```cron
5 0,3,5,8,15,16,23 * * *
35 18 * * *
```

## Cloudflare tokens

Tokens and IDs should be placed into the <code><a href="configs">configs</a>/cloudflare_token.json</code> file:

```json
{
  "CLOUDFLARE_ACCOUNT_ID": "<----->",
  "CLOUDFLARE_R2_ACCESS_KEY_ID": "<----->",
  "CLOUDFLARE_R2_API_TOKEN": "<----->"
}
```

Alternatively, you can set environment variables `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_R2_ACCESS_KEY_ID` and
`CLOUDFLARE_R2_API_TOKEN`.

## Development information

(in no particular order)

> Microsoft does not embed any watermarks in Bing pictures except for the 1920x1200 format when it is available (not systematic)

### TODO

Roughly in order of ~~ease of implementation~~ importance:

- Ability to download full acrhive from Cloudflare R2 as `.zip` (e.g. for backup)

- [ ] !!! Setup up alerts (e.g. failed workflow) for integrity errors (super urgent)
- [ ] ~~!! Fix `en` not working for Canada (urgent)~~ ???
- [ ] Fix `CA/en` second day not having `title`
- [x] Proper everyday image retrieval from three sources
- [x] Uploading images to external storage (chose ~~Google Cloud Storage~~ Cloudflare R2 for now)
- [x] Removing metadata nonsense — images should be preserved in their original form
- [x] Upload all images to storage
- [x] Replace spaces by `\t` in API to reduce space
- [ ] Fix metadata for all images (currently done: ?/?)
- [x] Finally remove all images from this repo and reduce the size of repo (+ number of commits in repo)
- [x] Remove the `path` key
- [x] Generate API only for website and not store it in Git repo (+ minified)
- [x] Write a comprehensive README
- [x] Enable other countries
- [x] Rewrite website
- [ ] Website: hold current image when hovering over title
- [x] Website: Maybe show the latest image as the first one + preload it sooner than JS script would do it
- [ ] Website: fade-in not just body but all elements (??? body is better?)
- [x] ~~Add protection for GCloud (because 5s per image \~= 500'000 images per month if somebody decides to leave the
  page open for so long xd)~~ Switched to Cloudflare R2
- [ ] On the previous note: still add a fail-safe functionality to disable the slideshow after N hours (24?)
- [ ] Deal with integrity errors (see [TODO](#todo) below)
- [ ] Update (and upload to storage) videos, if needed
- [ ] Find a way to retrieve videos from Bing (identify that today's image is a video, etc.)
- [ ] Cache `wrangler` (website deployment)


- **Missing images (!)** (`src/check_status.py` shows 4 images)
  UPD: probably those are videos, need to check
- Add more images from 2009
- Videos update

<!-- -  `2016-06-05` copyright: `© Heinz Wohner/Getty Images` vs `© Richard Du Toit/Minden Pictures` -->

- Multiple months are missing one image on the last day
- Month `2016-02` has two duplicate images and is missing one image
