# systemd trigger

Triggers `workflow_dispatch` for `archive_update.yml` 1 minute after each region's publish time in UTC, independent of the server's local timezone and DST transitions.

## Server setup

1. Copy files to the server (into `/root/systemd_trigger/`):

```sh
ssh root@SERVER "mkdir -p /root/systemd_trigger"
scp src/telegram.py src/scripts/systemd_trigger/trigger.py root@SERVER:/root/systemd_trigger/
scp src/scripts/systemd_trigger/bing-trigger.service src/scripts/systemd_trigger/bing-trigger.timer root@SERVER:/etc/systemd/system/
```

2. Create `/root/systemd_trigger/github_token` with a fine-grained GitHub PAT (`Actions: Read and write` permission for this repository):

```sh
nano /root/systemd_trigger/github_token
chmod 600 /root/systemd_trigger/github_token
```

3. *(Optional)* To receive Telegram alerts on trigger failures, create `/root/systemd_trigger/telegram_token.json`:

```json
{
  "TELEGRAM_BOT_TOKEN": "<bot token>",
  "TELEGRAM_CHAT_ID": "<chat id>"
}
```

```sh
chmod 600 /root/systemd_trigger/telegram_token.json
```

4. Enable and start the timer:

```sh
systemctl daemon-reload
systemctl enable --now bing-trigger.timer
```

## Verification

```sh
systemctl list-timers bing-trigger.timer
tail -n 20 /root/systemd_trigger/trigger.log
```

Manual run for a specific region:

```sh
/usr/bin/python3 /root/systemd_trigger/trigger.py en-US
```
