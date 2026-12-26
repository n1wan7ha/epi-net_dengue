# EPI-NET PHI (Track B demo, Android)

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
| `ui/` | Sign-in, task list with outbox counts, inspection form, watermark |

## Run it

1. Start the demo API: `cd api && docker compose --env-file .env up -d` (see [api/README.md](../api/README.md)).
2. Connect a phone by USB with USB debugging on, or start the emulator. Then run:

   ```sh
   adb reverse tcp:8000 tcp:8000
   ```

   This lets the phone reach the laptop's API at `http://127.0.0.1:8000` over the cable. The API is never opened to the Wi-Fi.
3. Open `android/` in Android Studio and press Run, or use `./gradlew :app:installDebug`.
4. Sign in with the demo gate user and password, and a mock PHI account (`phi.<district>.<n>a` or `b`, with the demo user password from `api/.env`).

Plain HTTP is allowed only to `127.0.0.1` and `10.0.2.2` (the emulator's name for the laptop); see `res/xml/network_security_config.xml`.

## Test

```sh
./gradlew :app:testDebugUnitTest :app:assembleDebug :app:lintDebug
```

`SyncerTest` sends 100 runs of 40 records to a fake server that drops the connection before and after storing, and answers 503. It checks that every record reaches the server exactly once. CI runs it on every pull request.

To check by hand: turn on airplane mode, save an inspection ("Waiting to send: 1"), close the app, turn airplane mode off. The record arrives without opening the app.

## Not built yet

Offline map tiles (MapLibre, 150 MB limit), Sinhala and Tamil text, photos.
