# EPI-NET public app (Android)

The website's advice on a phone: the dengue level of your district, a weekly clean-up of the garden, and what to do about a fever. In Sinhala, Tamil and English. Real, public forecast data; no mock data.

Kotlin, Jetpack Compose, WorkManager. Minimum Android 8.0 (API 26).

| Screen | What it does |
|---|---|
| Home | This week's level for a chosen district, the weeks ahead, three things to do, other places (work, school), sharing |
| Clean-up | Tap the six things in the garden that hold water; starts again every Monday. Messages are set here |
| Fever | Danger signs, a button that opens the dialler with 1990, care at home, hospitals of the district. Works without internet |

There is also a home-screen widget with the level and the garden checklist to tap, and four messages: a weekly clean-up reminder, "the level went up", and two that are off until chosen: official rain and flood warnings, and "Dengue where I am".

## Dengue where I am

When the phone comes to another district, a message gives that district's level this week and what to do. A high or very high level makes a sound; low and moderate arrive silently and still say that there can be dengue there.

- Off until the person turns it on. The app explains why first, then Android asks.
- Approximate position only (`ACCESS_COARSE_LOCATION`), from the network, never the GPS chip. "All the time" is needed for messages while the app is closed; with "while using" it works when the app is open, and the app says so.
- The phone itself finds the district (`Area.kt`, with the website's border file). The position is then dropped: not saved, not logged, not sent. The district's code stays on the phone until the switch is turned off.
- One message for each arrival, at most one for the same district in 7 days, none for the home district. Near a border the person stays in the old district until about 2 km past it.
- Android decides when to tell the app about a move: at most every 15 minutes, and later when it saves battery.

Google Play asks for a separate declaration, with a video, for background location. Do this before any release there.

## What it does not do

- It has no accounts and sends nothing about the person. It downloads the same two public files for everyone (`latest.json` and `alerts.json` from the `live-forecasts` branch) and compares places on the phone.
- It never says a place is safe. A forecast is for a whole district, not for one person.
- It is not an emergency alarm. Android decides when the check runs (about every 12 hours), so a message can be late.

Permissions: internet, notifications, starting again after a restart (for the reminder), and approximate location only for "Dengue where I am".

## Where things are

| File | What it does |
|---|---|
| `Model.kt` | Reading the files, levels, when to send a message (plain Kotlin, tested on the laptop) |
| `Area.kt`, `Here.kt` | "Dengue where I am": from a position to a district, and when to send a message |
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

"Dengue where I am" on the same phone (31 December 2026):

| Check | Result |
|---|---|
| Turning it on | Explanation, Android's two questions, then on |
| Location switched off on the phone | Was silent; the app now says so and opens the right settings page |
| Arriving in a district with a very high level | Message with sound and advice |
| Arriving in a district with a low level (pretend position) | Silent message: "There can still be dengue here" |
| App closed, process ended | Message about 4 seconds after Android had a position |
| Same district again on the same day | No second message |
| Sinhala and Tamil | Settings and explanation readable |

On the emulator with Android 17 (API 37): the notification question, both location questions, and a message with the app closed (pretend position in Kandy) all work.

Not tested: a real journey, and the rain message with a real warning.

## Make a release

1. Raise `versionCode` and `versionName` in `build.gradle.kts`.
2. From `android/`: `./gradlew -Pepinet.signing=<path>/dengue.properties :dengue:assembleRelease`. The signing key is private: every version must be signed with the same one, or phones refuse the update.
3. Install that exact file on a phone or the emulator and try it: the release build is shrunk, so it can fail where the debug build works.
4. Make a GitHub release `app-v<version>` with the file named `EPI-NET-Dengue.apk` and its SHA-256.
5. Then change `web/src/data/app.json` and the link in the main README.

A phone with a debug build must uninstall it first, because the signature differs.

Certificate SHA-256: `6827d7107c7c53a5b786d87a54208c4b4f53c07283b928a3e43f91ff80958bd2`

## Licences

Hospitals © OpenStreetMap contributors (ODbL). Yaldevi font, SIL Open Font License (`src/main/assets/Yaldevi-OFL.txt`).
