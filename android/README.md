# EPI-NET PHI (Track B demo, Android)

This folder holds two apps: `app/`, the PHI demo described here, and [`dengue/`](dengue/README.md), the public app.

> **Demo on mock data only.** Every screen carries a banner and a watermark that cannot be closed.

The phone app for Public Health Inspectors (PHIs). It shows the PHI's tasks and records inspections. Recording works **without a network**: the record is saved on the phone and sent later.

Kotlin, Jetpack Compose, Room with SQLCipher, WorkManager, OkHttp. Minimum Android 8.0 (API 26).

## How the offline part works

1. **Save** writes the inspection to an encrypted outbox table, with a uuid made at that moment.
2. **WorkManager** sends the outbox to `POST /api/v1/inspections/sync` as soon as a network is there. It does this even after the app was closed or the phone restarted, and retries with growing waits after a failure.
3. A record leaves the outbox only when the server names its uuid, either as received or as refused with a reason. If the connection drops at any point, it is sent again later with the **same uuid**, and the server keeps one row per uuid. So nothing is lost and nothing is stored twice.

| File | What it does |
|---|---|
| `data/Vault.kt` | AES-256-GCM key in the Android Keystore; seals the database key and the token |
| `data/Database.kt` | Room tables `tasks` and `outbox`, encrypted with SQLCipher |
| `data/Session.kt` | Who is signed in; the token (60 minutes) is kept sealed, passwords never |
| `net/Api.kt` | Sign-in, task list, sync |
| `sync/Syncer.kt` | The sending rules (plain Kotlin, tested on the laptop) |
| `sync/SyncWorker.kt` | Runs `Syncer` in the background when a network is there |
| `map/MapDownload.kt` | Downloads the offline map once, resumes, checks SHA-256 and free space |
| `map/MapStyle.kt` | The map's look (MapLibre style) and the task points |
| `ui/` | Sign-in, task list with outbox counts, inspection form, map, watermark |

## Run it

1. Start the demo API: `cd api && docker compose --env-file .env up -d` (see [api/README.md](../api/README.md)).
2. Connect a phone by USB with USB debugging on, or start the emulator. Then run:

   ```sh
   adb reverse tcp:8000 tcp:8000
   ```

   This lets the phone reach the laptop's API at `http://127.0.0.1:8000` over the cable. The API is never opened to the Wi-Fi.
3. Open `android/` in Android Studio and press Run, or use `./gradlew :app:installDebug`.
4. Sign in with the demo gate user and password, and a mock PHI account (`phi.<district>.<n>a` or `b`, with the demo user password from `api/.env`).
5. For the map, first run `uv run --env-file .env epinet-api basemap` in `api/`. Then open **Map** at the bottom and press **Download map**.

## The offline map

The whole island, zoom 0-14 (streets, buildings, place names), in one 70 MB `.pmtiles` file. MapLibre reads it straight from the phone (`pmtiles://file://...`), and the font for names is inside the app (`assets/glyphs`), so the map needs no network at all. Closer than zoom 14, MapLibre enlarges the zoom-14 tiles. The PHI's tasks are points: red urgent, blue routine, green recorded on this phone, grey done. Tapping one opens its form. The + and − buttons zoom with one finger. The key to the colours sits under the map, so it never covers a task or the map's credits.

Licences: map data © OpenStreetMap contributors (ODbL), via Protomaps; Noto Sans font, SIL Open Font License (`assets/glyphs/OFL.txt`).

Plain HTTP is allowed only to `127.0.0.1` and `10.0.2.2` (the emulator's name for the laptop); see `res/xml/network_security_config.xml`.

## Test

```sh
./gradlew :app:testDebugUnitTest :app:assembleDebug :app:lintDebug
```

`MapTest` checks the map download: resuming, a server without Range, a damaged file, too little space, an ended sign-in, and the style. `SyncerTest` sends 100 runs of 40 records to a fake server that drops the connection before and after storing, and answers 503. It checks that every record reaches the server exactly once. CI runs it on every pull request.

To check by hand: turn on airplane mode, save an inspection ("To send" shows 1), close the app, turn airplane mode off. The record arrives without opening the app.

### Tested on a real phone (26 December 2026)

Samsung Galaxy Note 10+ (SM-N975U, Android 12, arm64), debug build over USB with `adb reverse`:

| Check | Result |
|---|---|
| Sign in, load tasks | Works |
| Download the map | 70 MB in under a second over USB; SHA-256 on the phone matches the server's |
| Map in airplane mode | Streets, buildings and village names drawn from the file |
| Tap a task, save offline | The point turns green |
| Airplane mode off, app in the background | The inspection reached the server 8 s after it was saved |
| Dark mode | Was broken: light text on a white page. Fixed by a themed background, fixed colours (no wallpaper colours) and a dark start-up window. Checked in both modes. |

A broken download could not be made by hand: over USB the file arrives too fast to cut. `MapTest` covers resuming.

### New look, tested on the same phone (31 December 2026)

| Check | Result |
|---|---|
| Sign in, tasks, form, map in light mode; tasks, form and map in dark mode | Work |
| Save an inspection in airplane mode, then switch it off | "To send" showed 1, then the record was sent by itself |
| Sinhala and Tamil | Readable; two Tamil labels broke in the middle of a word and were shortened |
| Map | The key covered the lowest part of the map and its credits; moved below the map |

## Look

Teal and white, the same family as the yellow public app but easy to tell apart. Colours, letters and corners are in `ui/theme/`, shared parts in `ui/Parts.kt`. A task has the same colour in the list and on the map, and the words always say the state too. Large minus and plus buttons count containers with one thumb. The icon is drawn by `web/brand/icon.py`: change it there.

The font is Yaldevi (SIL Open Font License, `app/src/main/assets/Yaldevi-OFL.txt`); Tamil uses the phone's own font.

## Languages

English, Sinhala and Tamil. The app follows the phone's language until the PHI picks one with the buttons on the sign-in and task screens (Android 12 and older have no per-app language setting). All text is in `res/values*/strings.xml`; lint fails the build if Sinhala or Tamil misses a string. Words follow the public site, using Sri Lankan Tamil (நுளம்பு, வைத்தியசாலை).

- The Sinhala and Tamil text is a draft. Each screen says so until a speaker has checked it.
- The diagonal "DEMO / MOCK DATA" mark stays in English, so anyone can see it is a demo.
- Place names on the map stay in English: they come from OpenStreetMap, and MapLibre cannot draw joined Sinhala or Tamil letters on a map.
- Text from the server (mock MOH area names, refusal reasons) is in English.

Checked on the Note 10+: sign-in, tasks (with Tamil month names and singular/plural forms), the map and the inspection form's error messages in both languages. Long words made two layouts overlap; the buttons now wrap to a second line.

## Not built yet

Photos, the PHI's own location on the map.
