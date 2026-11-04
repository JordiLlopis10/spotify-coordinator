# Spotify Coordinator

For studying with videos on Windows. It watches the Windows media sessions (SMTC):

- **Spotify and the video.** When a video starts in the browser, it pauses Spotify. When the
  video has been paused for a moment, it shows a floating **▶ Resume Spotify** button (with the
  song underneath). Clicking it brings the music back; the **✕** dismisses it; if the video plays
  again, the button goes away and Spotify pauses by itself.
- **Study assistant** (optional, since v2.0). It detects your classes (The Big School, Moodle,
  Canvas, Udemy, Coursera, Zoom, Teams…), asks for the subject and counts the time. During
  sessions it can block distracting programs and websites and remind you to take breaks. It
  keeps goals, streaks, 27 achievements and a statistics dashboard.

**How to use everything, step by step: [GUIDE.md](GUIDE.md).** · *En español:
[README.md](README.md), [GUIA.md](GUIA.md).*

## Installation (Windows 10/11, Python 3.9–3.13)

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
```

The settings window uses Edge WebView2, which comes with Windows 10/11 (if it were missing, a
classic window with the basic options opens instead).

## Starting

```powershell
run.bat            # with a console and logs (add --debug for more detail)
run_silent.bat     # no console (pythonw); logs in spotify_coordinator.log
```

Desktop shortcut (“Spotify Coordinator”, with the app icon):

```powershell
.\.venv\Scripts\python install_startup.py --desktop            # create
.\.venv\Scripts\python install_startup.py --desktop --remove   # remove
```

Start with Windows (shortcut in the Startup folder):

```powershell
.\.venv\Scripts\python install_startup.py            # turn on
.\.venv\Scripts\python install_startup.py --remove   # turn off
```

Only one copy can run at a time: if you open the shortcut while the app is already running, it
tells you it's in the tray. To close it: tray icon → **Exit**.

## Usage at a glance

- **Tray icon**: green = watching or studying, grey = assistant on with no session, yellow = Do
  not disturb or a break waiting, red = error (retries by itself every 10 s). Menu: Do not
  disturb, start and end study sessions, “Today” and “Streak”, Settings…, Statistics… and Exit.
- **Do not disturb**: no button for a while (until the video ends, 15/30/60 min, another length
  or until a time). From the tray, by right-clicking the button or with a shortcut. It survives
  restarting the app.
- **Games**: while a game or another full-screen program is in front, no window appears on top
  of it; notices wait until you finish (browsers don't count).
- **Language**: Spanish or English across the whole app (tray, notifications, windows and
  dashboard). By default, the Windows language; change it in Settings → General → Language,
  without restarting.
- **Settings**: Ctrl+Alt+S or tray → Settings…, styled like the dashboard. Sections: General,
  Study, Blocking, Wellbeing, Goals, Timing, Animation, Apps, Statistics, Advanced and Privacy.
  Errors are flagged as you type and changes apply without restarting (the app re-reads
  `config.json` every second; editing it by hand works too).
- **Statistics**: tray → Statistics… opens the dashboard (7, 30 or 90 days; Study and Spotify
  tabs; subject filter; every chart with tooltips and a table view).

Everything about the study assistant (sessions, subjects, blocking with the Windows permission
and how to remove it, breaks, goals, achievements, dashboard, privacy and troubleshooting) is in
the **[user guide](GUIDE.md)**.

## Configuration (`config.json`)

### Spotify, button and app

| Key | Default | Meaning |
|---|---|---|
| `wait_seconds` | 1 (in config.json) | seconds of pause before showing the button |
| `debounce_seconds` | 1 | shorter state changes are ignored |
| `button_timeout_seconds` | 60 | the button closes by itself without interaction (hovering restarts it) |
| `poll_seconds` | 1 | backup polling (events do the real work) |
| `video_apps` | chrome, msedge, firefox | apps that count as “video” (name or full app id) |
| `spotify_app` | spotify | name of the Spotify app |
| `button_text` | ▶ Reanudar Spotify | button text (one line, up to 60 characters); the default one is shown translated |
| `ui.button_position` | bottom_left | `bottom_left`, `bottom_right`, `top_left`, `top_right` |
| `ui.theme` | dark | `dark` or `light`: settings window, dialogs and dashboard |
| `ui.language` | auto | `auto` (the Windows language), `es` or `en`: the whole app |
| `ui.animation.type` | fade_slide | `none`, `fade`, `slide`, `fade_slide` |
| `ui.animation.duration_ms` | 300 | from 100 to 2000 |
| `ui.animation.enabled` | true | false = appears and disappears without animation |
| `statistics.enabled` | true | false = nothing new is recorded |
| `statistics.retention_days` | 90 | days events are kept |
| `statistics.auto_cleanup` | true | delete the oldest events automatically |
| `system_tray` | true | tray icon |
| `show_notifications` | true | tray notifications |
| `log_level` | INFO | `DEBUG`, `INFO`, `WARNING`, `ERROR` (`--debug` takes priority) |
| `hotkeys.config` | ctrl+alt+s | open the settings (empty = no shortcut) |
| `hotkeys.dnd` | (empty) | turn Do not disturb on/off, e.g. `ctrl+alt+d` |
| `hotkeys.dnd_mode` | session | shortcut mode: `session`, `timed_15`, `timed_30`, `timed_60` |

### Study assistant (v2.0)

| Key | Default | Meaning |
|---|---|---|
| `study.enabled` | false | the whole assistant (off = the classic app) |
| `study.subjects` | {} | subjects with their topics: `{"Maths": ["Derivatives"]}` (up to 60 characters each) |
| `study.custom_platforms` | [] | words from your campus title, if it isn't detected on its own |
| `study.auto_start` | true | ask for the subject and start when a class is detected |
| `study.prompt_timeout_seconds` | 30 | 5 to 300; with no answer, the session is “Uncategorized” |
| `study.auto_end_minutes` | 15 | 1 to 240; an automatic session with no class for this long ends |
| `blocking.enabled` | false | block distractions during sessions |
| `blocking.apps` | [] | programs to close: `["discord.exe"]` |
| `blocking.check_seconds` | 2 | 1 to 30; how often open programs are checked |
| `blocking.block_websites` | false | block websites (needs the permission, see the guide) |
| `blocking.websites` | [] | domains: `["youtube.com", "*.reddit.com"]` |
| `wellness.enabled` | true | break reminders during sessions |
| `wellness.eye_enabled` / `eye_minutes` / `eye_snooze_minutes` | true / 20 / 5 | eyes (every 5-60 min) |
| `wellness.posture_enabled` / `posture_minutes` / `posture_snooze_minutes` | true / 45 / 10 | posture (every 15-120 min) |
| `wellness.hydration_enabled` / `hydration_minutes` / `hydration_snooze_minutes` | true / 60 / 15 | water (every 30-180 min); snooze, 1 to 60 min |
| `goals.daily_minutes` | 0 | daily goal in minutes (0 = no goal; up to 1440) |
| `goals.weekly_subject_minutes` | {} | weekly goal per subject: `{"Maths": 300}` |
| `goals.streak_minimum_minutes` | 30 | 1 to 600; minimum for a day to count towards the streak |

A `config.json` from an older version still works: anything missing takes its default value and
the file isn't rewritten until you save from the window. A key with an invalid value uses its
default (explained in the log). If the whole file is damaged (not JSON), it is copied to
`config.json.bak`, a new default one is created and you're told the line and column of the error.

The media sessions found are listed in the log at start-up. Apps are matched by name, not by a
fragment: `msedge` recognizes Edge but not `msedgewebview2.exe` (used by Widgets, Outlook...).
Firefox installed with the regular installer shows up with a code (e.g. `308046B0AF4A39CB`)
that is read from the registry, so `firefox` is enough. For another app, copy its name (`vlc`)
or the app id exactly as it appears in the log into `video_apps`.

If another program already uses a shortcut, the tray tells you and you can change it in
Settings → Advanced.

## Privacy

- Everything is stored in the app folder and the app never connects to the internet:
  `config.json`, `dnd_state.json`, `events.json`, `stats.db`, `study_state.json` (the running
  session), `spotify_coordinator.log` and `estadisticas.html` (the dashboard: it carries the
  data and the charts inside, it downloads and sends nothing).
- For Spotify and the video, the app stores the time of each event, which video app it was
  (`chrome`), how long you took to decide and the Do not disturb mode. For study sessions, the
  subject, topic, platform, start and end, focus, distractions and breaks. For each distraction,
  only the program (`discord.exe`) or the domain (`reddit.com`).
- Video or tab titles, full addresses and the song are never stored (the song is shown on the
  button but never stored or logged).
- Settings → Privacy: export the sessions to CSV, delete the study data (Spotify data stays) and
  export or import your profile. To delete everything: close the app and delete `events.json`,
  `stats.db` and `study_state.json`.
- The texts in `config.json` are validated: app ids, names and the button text must be a single
  line (a line break could write fake lines into the log); if not, the default is used.
- Website blocking uses a scheduled task with permissions that can only write the list of
  websites into the hosts file. It is installed and removed from Settings → Blocking; the
  details are in the [guide](GUIDE.md#the-permission-to-block-websites).

## Notes

- With several tabs playing, the “current” session reported by Windows is used.
- If no Spotify session is open, the button isn't shown.
- If video and Spotify are both playing at start-up, Spotify is paused.
- Measured usage: idle, about 0.01% CPU and ~60 MB of memory; with a session and blocking
  running, about 0.05%. Each program check takes ~10 ms and the 90-day dashboard is generated
  in under half a second.

## Tests

```powershell
.\.venv\Scripts\python -m pytest -q                       # all
.\.venv\Scripts\python -m pytest -q -m "not visual and not e2e"   # quick: no screenshots, no full app
.\.venv\Scripts\python -m pytest -q --cov                 # with a coverage report
```

Some tests briefly open real windows (the button at the top right, the settings window, a tray
icon), press rarely used shortcuts (Ctrl+Alt+Shift+F22/F23/F24) and close a copy of `ping.exe`
to test blocking: better not to touch the mouse or keyboard while they run. `visual` compares
screenshots and opens pages in headless Chrome, and `e2e` runs the whole app with simulated media
controls. The tests never touch the system hosts file or the permission task (they use a
temporary hosts file and a test task). The reference screenshots are in `tests/visual/`
(`UPDATE_VISUAL=1` regenerates them if you change the button's look on purpose). The tests
expect the Spanish texts: “Automatic” language is always Spanish while they run.
