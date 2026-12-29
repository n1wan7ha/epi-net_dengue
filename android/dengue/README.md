# EPI-NET public app (Android)

The website's advice on a phone: the dengue level of your district, a weekly clean-up of the garden, and what to do about a fever. In Sinhala, Tamil and English. Real, public forecast data; no mock data.

Kotlin, Jetpack Compose, WorkManager. Minimum Android 8.0 (API 26).

| Screen | What it does |
|---|---|
| Home | This week's level for a chosen district, the weeks ahead, three things to do, other places (work, school), sharing |
| Clean-up | Tap the six things in the garden that hold water; starts again every Monday. Messages are set here |
| Fever | Danger signs, a button that opens the dialler with 1990, care at home, hospitals of the district. Works without internet |

There is also a home-screen widget with the level and the garden checklist to tap, and three messages: a weekly clean-up reminder, "the level went up", and (off until chosen) official rain and flood warnings.

## What it does not do

- It has no accounts and sends nothing about the person. It downloads the same two public files for everyone (`latest.json` and `alerts.json` from the `live-forecasts` branch) and compares places on the phone.
- It never says a place is safe. A forecast is for a whole district, not for one person.
- It is not an emergency alarm. Android decides when the check runs (about every 12 hours), so a message can be late.

Permissions: internet, notifications, and starting again after a restart (for the reminder).

## Where things are

| File | What it does |
|---|---|
| `Model.kt` | Reading the files, levels, when to send a message (plain Kotlin, tested on the laptop) |
| `Store.kt` | Choices and the last downloaded files, on the phone only |
| `Jobs.kt`, `Messages.kt` | The 12-hour check, the weekly reminder, the notifications |
| `LevelWidget.kt`, `WidgetArt.kt` | The home-screen widget: level, checklist, tip of the day |
| `ui/` | The three screens and the garden drawing |
| `tools/from_site.py` | Makes `res/values*/strings.xml` from the website's dictionaries, plus the app's own words in `tools/app_text.json` |

Do not edit `strings.xml` by hand: change the website's words or `app_text.json`, then run `python tools/from_site.py`. CI fails if the two differ. The hospital list is the website's own file, `web/public/data/hospitals.json`, packed into the app at build time.

The Sinhala and Tamil words are a draft, and the app says so until a speaker has checked them.

## Build and test

From `android/`:

```sh
./gradlew :dengue:testDebugUnitTest :dengue:assembleDebug :dengue:lintDebug
```

### Tested on a real phone (29 December 2026)

Samsung Galaxy Note 10+ (SM-N975U, Android 12), debug build:

| Check | Result |
|---|---|
| Three screens in three languages, light and dark | Work. Tamil headings were not bold and the clock was dark on the red screen; both fixed |
| Tamil at 1.5 times the text size | Readable; one row was squeezed and now wraps |
| Airplane mode, app started again | Shows the saved forecast and says so; the fever page and hospitals work |
| Call 1990 | Opens the dialler with the number; does not call by itself |
| Hospital, Share | Open the maps app and the list of sharing apps |
| Level went up (older levels written into the saved settings) | One message naming both places |
| Weekly reminder with the app closed | Arrived within a minute of the set time and set the next week's |

The widget was tested on the phone at 3 x 2: ticking, undoing, the same list in the app, the tip when all six are done, and opening Clean-up. At 4 columns it was seen in three heights: one row (bars only), two rows (six pictures in one line) and four rows (large pictures with their names).

Not tested: the rain message with a real warning, and the notification question of Android 13 and newer.

## Licences

Hospitals © OpenStreetMap contributors (ODbL). Yaldevi font, SIL Open Font License (`src/main/assets/Yaldevi-OFL.txt`).
