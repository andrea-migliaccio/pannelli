# pannelli

Monitor a **ZCS Azzurro** photovoltaic system (hybrid inverter + battery), store every reading in
**SQLite**, and see a live **energy-flow widget** in **Telegram**. It also alerts you when the house
consumption reads 0 W for several consecutive readings.

![widget](docs/widget-example.png)

## Features

- Polls the ZCS Azzurro cloud API (`realtimeData`) every 5 minutes (the inverter does not sample faster).
- Stores all readings in SQLite (runs fine as a Docker container with the DB on a volume).
- Telegram bot using **long polling**: the server only makes outbound connections, so it works behind
  NAT with no public address.
- On-demand widget: `/status` sends an image with the four flows (solar, grid import/export, house,
  battery charge/discharge, with arrows showing direction and thickness proportional to power), the
  battery %, and today's totals (consumed, produced, imported, exported). A **🔄 Refresh** button redraws
  it in place — no notification spam.
- Alarm: house consumption = 0 W for N consecutive readings (typically a tripped breaker, so the inverter
  can't read the meter and can't feed the house or the grid). One alert, then one "recovered" message.
- Notice if the ZCS API is unreachable for a long time.

> Telegram has no real widgets. The "widget" is a message with a generated image and a refresh button.

## Requirements

- A ZCS Azzurro account with API access: ask ZCS for your **clientCode** (see the *API specification*
  document you receive from ZCS; requests go to `https://third.zcsazzurroportal.com:19003/` with the fixed header
  `Authorization: Zcs eHWAeEq0aYO0` (as printed in the spec) plus a header `client: <clientCode>`).
- Your inverter **serial number** (the `thingKey`): in the ZCS Azzurro app, *Devices → your device*; it's
  shown under the device name (e.g. `ZH1234567ABC00000000`).
- A Telegram account.
- Docker, or Python ≥ 3.10.

## Telegram setup

You need a **bot token** (the bot's identity) and your **chat id** (so only you can use it).

1. **Create the bot.** In Telegram search for **@BotFather** (the official one, with the blue check),
   press *Start* and send `/newbot`. Choose a display name and a username ending in `bot`
   (e.g. `my_solar_bot`). BotFather replies with a token like `123456789:AAH...` — this is
   `TELEGRAM_TOKEN`. Treat it as a password: anyone with it controls your bot. If it leaks, send
   `/revoke` to BotFather.
2. **Open your bot and press *Start*** (search for its username). A bot cannot write to you until you
   have started a conversation with it.
3. **Find your chat id**, either:
   - message **@userinfobot**: it replies with your numeric `Id`; or
   - send any message to your bot, then open
     `https://api.telegram.org/bot<TOKEN>/getUpdates` in a browser and read `"chat":{"id": ...}`
     (this only works while the app is *not* running, because the running app consumes the updates); or
   - start pannelli with a placeholder `ALLOWED_CHAT_IDS=0`, send `/start` to your bot and it answers
     with your chat id.
4. Put them in `.env`:
   ```
   TELEGRAM_TOKEN=123456789:AAH...
   ALLOWED_CHAT_IDS=987654321
   ```
   Only chats listed in `ALLOWED_CHAT_IDS` can use the bot or receive alarms; everyone else is ignored.
5. *(Optional)* **Family group**: create a group, add the bot, then get the group id (a negative number,
   e.g. `-1001234567890`) by sending a message in the group and reading `getUpdates` as above. Add it to
   `ALLOWED_CHAT_IDS` (comma-separated). In groups, use `/status@my_solar_bot`.
6. *(Optional)* Nicer bot profile: `/setuserpic`, `/setdescription` with BotFather. The command menu
   (`/status`, `/help`) is registered automatically by pannelli at startup.

> Telegram only needs **outbound** HTTPS from your server (long polling): no port forwarding, no domain,
> no certificate.

## Configuration

Environment variables (or `config.yaml`, see `config.example.yaml`; env vars take precedence).

| Variable | Required | Default | Description |
|---|---|---|---|
| `CLIENT_CODE` | yes | | ZCS API client code |
| `THING_KEY` | yes | | Inverter serial number |
| `TELEGRAM_TOKEN` | yes | | Bot token from BotFather |
| `ALLOWED_CHAT_IDS` | yes | | Comma-separated chat ids |
| `POLL_INTERVAL` | no | `300` | Seconds between polls. Values below 300 are raised to 300 |
| `ZERO_CONSUMPTION_READINGS` | no | `3` | Alarm after N consecutive 0 W readings (N × 5 min) |
| `ALARM_REMINDER_MINUTES` | no | `0` | Repeat the alarm every X minutes while it persists (0 = never) |
| `TIMEZONE` | no | `Europe/Rome` | For displayed times |
| `RETENTION_DAYS` | no | `0` | Delete readings older than this (0 = keep all) |
| `DB_PATH` | no | `/data/pannelli.db` | SQLite file |
| `AUTHORIZATION` | no | value from the ZCS spec | Fixed `Authorization` header, override only if ZCS changes it |
| `LOG_LEVEL` | no | `INFO` | |

## Run with Docker

```bash
cp .env.example .env     # fill in the values
docker compose up -d     # pulls ghcr.io/andrea-migliaccio/pannelli:latest (amd64/arm64)
docker compose logs -f
```

To build locally instead, uncomment `build: .` in `docker-compose.yml` and run `docker compose up -d --build`.
Images are published to GitHub Container Registry by `.github/workflows/docker.yml` on every push to `main`
(`latest`) and on version tags (`v1.2.3`).

The database lives in `./data` (mounted at `/data`), so it survives restarts and rebuilds. The container
fixes the permissions of the mounted folder at startup, then runs as an unprivileged user.
Back it up by copying `data/pannelli.db` (use `sqlite3 data/pannelli.db ".backup backup.db"` while running).

## Run locally

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e .
cp .env.example .env      # edit it: CLIENT_CODE, THING_KEY, TELEGRAM_TOKEN, ALLOWED_CHAT_IDS
set -a && . ./.env && set +a
export DB_PATH=./data/pannelli.db   # the default /data/... is meant for the container
python -m pannelli
```

Then send `/status` to your bot. The first widget is empty ("No data yet") until the first poll
completes, which happens right at startup.

Check your credentials without Telegram: `python -m pannelli.zcs` prints one realtime sample
(needs `CLIENT_CODE` and `THING_KEY`, plus the other required vars set to any value).

## Using it

- `/status` – send the widget; press **🔄 Refresh** to update it in place (reads the latest stored sample,
  no extra API call).
- `/help`.

## Database

`readings` (one row per distinct inverter `lastUpdate`: powers in W, daily energies in kWh, battery SoC %)
and `alarm_events`.

## Development

```bash
pip install -e ".[dev]" && pytest
```

## Troubleshooting

- *"Missing required configuration"*: a required variable is empty.
- *Bot silent*: your chat id isn't in `ALLOWED_CHAT_IDS`.
- *"device not present in realtimeData response"*: wrong `THING_KEY`.
- Widget shows old data: the inverter (or the ZCS cloud) hasn't updated; the image shows the age.

## License

MIT. Bundled font: DejaVu Sans (free license, see https://dejavu-fonts.github.io/License.html).
Not affiliated with ZCS / Zucchetti Centro Sistemi.
