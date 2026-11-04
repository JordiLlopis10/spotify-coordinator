# User guide

How to use Spotify Coordinator day to day: the Spotify button, the study assistant and
everything that comes with it (subjects, blocking, breaks, goals, achievements and statistics).
For installation and the `config.json` reference, see the [README](README.en.md).
*Versión en español: [GUIA.md](GUIA.md).*

- [The basics: Spotify and the video](#the-basics-spotify-and-the-video)
- [The tray icon](#the-tray-icon)
- [Study sessions](#study-sessions)
- [Subjects and topics](#subjects-and-topics)
- [Blocking distractions](#blocking-distractions)
- [Break reminders](#break-reminders)
- [Goals, streaks and achievements](#goals-streaks-and-achievements)
- [The dashboard](#the-dashboard)
- [Privacy and your data](#privacy-and-your-data)
- [Coming from v1](#coming-from-v1)
- [Games and full screen](#games-and-full-screen)
- [Language](#language)
- [Troubleshooting](#troubleshooting)

---

## The basics: Spotify and the video

Play music on Spotify and open a video in your browser (Chrome, Edge or Firefox):

1. **The video starts** → Spotify pauses by itself.
2. **You pause the video** → a second later the **▶ Resume Spotify** button appears, with the
   song underneath.
3. **You click the button** → the music comes back. The **✕** dismisses it without playing. If
   the video plays again, the button goes away by itself.

To keep the button away for a while, use **Do not disturb** (tray, right-click on the button or
the shortcut you choose): until the video ends, 15 min, 30 min, 1 hour, another length or until a
given time. Spotify still pauses as usual.

---

## The tray icon

It sits next to the clock (if you can't see it, click the **^** arrow). Its colour shows the
state:

| Colour | Without the study assistant | With the study assistant |
|---|---|---|
| 🟢 Green | Watching | Studying (a session is running) |
| ⚪ Grey | — | On, no session |
| 🟡 Yellow | Do not disturb | Do not disturb, or a break reminder waiting for an answer |
| 🔴 Red | Error (e.g. the Windows media controls don't respond) | Same |

The menu has: status, **Resume now** (turns off Do not disturb), **Do not disturb**, and with the
assistant on, **Start study session** / **End session (…)**, **Today: …** and **Streak: …**.
Then **Settings…** (or Ctrl+Alt+S), **Statistics…** (opens the dashboard) and **Exit**.

---

## Study sessions

The assistant is optional: turn it on in **Settings → Study → Study assistant**.

### Starting

- **Automatically, when a class is detected.** When a video plays on a learning platform, a
  box appears: *“Class detected on …: What are you going to study?”*. Choose the subject and,
  if you like, the topic, and click **Start**. If you don't answer within 30 s (adjustable), the
  session starts anyway as “Uncategorized”. **Not now** stops asking while you stay in that
  class (it asks again if the class disappears for 5 minutes).
- **By hand, from the tray.** **Start study session** → subject → topic. Useful for studying
  without a video (reading, exercises). Manual sessions don't end by themselves.

If you'd rather always start them by hand, turn off **Start when a class is detected**.

### What counts as a class

These are recognized automatically: **The Big School, Udemy, Coursera, edX, Khan Academy,
Domestika, Platzi, LinkedIn Learning, Moodle, Canvas, Blackboard, virtual campuses and
classrooms, and Google Meet**, plus desktop **Zoom** and **Teams** meetings (only the meeting
window, not Teams just being open).

The app looks at the title of the visible tab in each browser window and at the title of the
video playing. If your campus isn't detected, add a word from its title in **Study → Your campus
keywords** and check it with **Test detection** (with the class open). Upper/lower case and
accents don't matter.

### During the session

- The icon turns green and the menu shows **End session (subject · minutes)**.
- If blocking is on, the programs and websites on your list won't open (see
  [Blocking](#blocking-distractions)).
- The break reminders you have turned on appear.

### Ending

- **From the tray**: **End session (…)**.
- **By itself**: an automatic session ends after **15 minutes without a class** (adjustable in
  **End by itself after**). It counts up to the last moment the class was seen playing, not until
  it closes. Note: if you pause the video for more than 15 minutes to take notes, or switch to
  another tab, the automatic session ends. For long sessions without a video, start it by hand.

When it ends you get a summary: time, focus score, distractions blocked, breaks, how you're
doing with today's goal, and new achievements. **View statistics** opens the dashboard.

### Focus score (0-100)

Every session starts at **80** and:

- **−5** for each distraction blocked (a blocked program or website you tried to open);
- **+10** if it lasts 45 minutes or more;
- **+5** if you didn't leave any reminder unanswered;
- **+5** if there were no distractions at all.

### If the app closes unexpectedly

The running session is saved every minute in `study_state.json`. When you open the app again,
what you studied up to the last activity is saved (not counting the time it was closed) and you
are asked whether to **Continue** with the same subject (no answer in 60 s means no).

---

## Subjects and topics

In **Settings → Study → Subjects and topics**: add, rename and remove subjects, and the topics
inside each one (type and press Enter). If you type a new subject or topic in the “What are you
going to study?” box, it is added to the list automatically.

The box suggests the last subject and topic you used.

---

## Blocking distractions

In **Settings → Blocking**. **It only works during study sessions**: nothing is touched outside
them.

> The main switch **Block distractions** has to be on. If you add a program or a website while
> it is off, it turns on by itself and tells you; while it is off, the sections below are dimmed.

### Programs

Click **Choose program…**: you get the list of the programs on your PC (the ones in the Start
menu and the ones you have open, which come first), each with its icon, plus a search box. Tick
the ones you want to block. If one isn't there, type its name (`game.exe`) or use **Browse for an
.exe…**.

If you open one during a session, it is closed within a couple of seconds (**Check every**) and
you get a notification. System programs (Explorer, Windows services…) and the app itself are
never closed, even if they are on the list.

### Websites

1. Turn on **Block websites** and add the domains (`youtube.com`, `reddit.com`). `www.`, `m.`
   and `mobile.` are blocked too.
2. Click **Grant permission** (below). Windows asks once for your permission.

During the session those websites won't load in any browser. When the session ends (or when you
close the app) they are unblocked.

**A tab that was already open** may keep loading for a couple of minutes even if you reload it:
the browser reuses the connection it already had. Close it and open it again.

### The permission to block websites

Websites are blocked through the Windows **hosts** file, which only an administrator can
change. That's why, when you click **Grant permission**:

- a small script (`hosts_helper.ps1`) is copied to `C:\Program Files\SpotifyCoordinator\`, a
  folder only administrators can write to;
- the scheduled task **SpotifyCoordinator-Hosts** is created, which runs that script with
  permissions.

The app only passes it the list of websites. The script checks it again (domain names only) and
only writes between its markers `# Focus Study Assistant - Start` and `- End`. The rest of the
hosts file stays exactly the same, byte for byte.

**Removing the permission:** **Settings → Blocking → Remove permission** (Windows asks again).
It removes the blocked websites from the hosts file and deletes the task and the Program Files
folder.

If you ever uninstall the app without doing that, you can remove it by hand from PowerShell as
administrator:

```powershell
schtasks /Delete /TN SpotifyCoordinator-Hosts /F
Remove-Item -Recurse "C:\Program Files\SpotifyCoordinator"
```

and delete the lines between `# Focus Study Assistant - Start` and
`# Focus Study Assistant - End` from `C:\Windows\System32\drivers\etc\hosts`, if any are left.

---

## Break reminders

In **Settings → Wellbeing**. During sessions, in the corner opposite the button and without
stealing focus:

| Reminder | Default | What it says |
|---|---|---|
| 👁️ Eyes | every 20 min | 20-20-20 rule: look at something about 20 feet (6 m) away for 20 seconds |
| 🧍 Posture | every 45 min | Stand up, stretch your neck and shoulders and walk for a couple of minutes |
| 💧 Water | every 60 min | Drink a glass of water |

- **Done**: counts as a break taken, and the next one comes after the interval.
- **Snooze N min**: it comes back after those minutes (5, 10 or 15 by default).
- With no answer within 2 minutes, it goes away and counts as skipped.
- While **Do not disturb** is on they don't appear: they wait until you turn it off.
- They don't appear over a **game or another full-screen program** either: they wait until you
  finish or leave it (see [Games](#games-and-full-screen)).

Each kind is turned on and adjusted separately; **Break reminders** turns them all off.

---

## Goals, streaks and achievements

In **Settings → Goals**:

- **Daily goal**: minutes per day (0 = no goal). When you reach it you get a notification, and
  the tray shows *Today: 45/60 min (75%)*.
- **Weekly goals per subject**: minutes of a subject from Monday to Sunday.
- **Streak minimum**: what you need to study for a day to count (30 min by default). Your streak
  is the number of days in a row you meet it. It stays alive if you studied today or yesterday;
  if it breaks, you're told once the next day.

### Achievements

There are 27. They are calculated from your history, so they are never lost, and each one keeps
the date you unlocked it. You can see them in **Goals → Your achievements** and in the
dashboard.

| | Achievement | How |
|---|---|---|
| 🎓 | First step | Finish your first session |
| 📘 | Good pace | Finish 10 sessions |
| 📚 | Regular | Finish 50 sessions |
| ⏱️ | First hour | Study 1 hour in total |
| 📖 | Dedicated learner | 10 hours in total |
| 🎯 | Knowledge seeker | 50 hours in total |
| 🏆 | Master | 100 hours in total |
| 🔥 | On a roll | 3 days in a row |
| ⭐ | Full week | 7 days in a row |
| 🌠 | Unstoppable | 14 days in a row |
| 💎 | Iron month | 30 days in a row |
| ✨ | Laser focus | A session with a focus of 100 |
| 🧠 | In the zone | 5 sessions in a row with 90 or more |
| 🌟 | Focus champion | 7 days in a row averaging 90 or more |
| 🛡️ | Shield | Block 10 distractions |
| 🧱 | No distractions | Block 50 distractions |
| 💪 | Iron will | Block 200 distractions |
| 🧘 | Body and mind | Take 10 breaks |
| 💧 | Healthy habits | Take 100 breaks |
| ⛰️ | Deep focus | A session of 2 hours or more |
| 🏃 | Marathon | 4 hours in a single day |
| 🌅 | Early bird | Start a session before 8:00 |
| 🦉 | Night owl | Finish a session after 23:00 |
| 🧭 | Explorer | Study 3 different subjects |
| 🎖️ | Specialist | 20 hours of the same subject |
| ✅ | Goal reached | Meet your daily goal for the first time |
| 📅 | Goal week | Meet your daily goal 7 days in a row |

---

## The dashboard

Tray → **Statistics…** (or **View statistics** in a session summary). It's a page that opens in
your browser, without the internet, with your theme (light or dark; the button at the top right
switches it).

At the top you choose **7, 30 or 90 days**. With the assistant on there are two tabs:

- **Study** (the default), with a subject filter:
  - time studied, number of sessions and average focus; today's goal bar and your streak (and
    record);
  - sessions, focus, streak, % of days the goal was met, distractions and breaks;
  - minutes per day (also as a table) and focus per day;
  - time per subject with its topics, and how you're doing with this week's goals;
  - **Consistency**: a calendar of the last 13 weeks (greener = more study);
  - study by hour of the day and by day of the week;
  - which programs and websites were blocked most, and breaks taken and skipped;
  - all achievements, with their dates.
- **Spotify**: the usual one (buttons shown, accepted, by hour and by app).

Hover over the charts (or use the arrow keys) to see the exact values.

---

## Privacy and your data

- **Everything stays on your PC**, in the app folder. The app doesn't connect to the internet,
  and neither does the dashboard.
- For each session the app stores: subject, topic, platform (e.g. “moodle”), start and end,
  focus, distractions blocked and breaks.
- For each distraction, only the **program name** (`discord.exe`) or the **domain**
  (`reddit.com`). Full addresses, tab or video titles and the song playing are **never** stored.

In **Settings → Privacy**:

- **Export sessions (CSV)…**: all your sessions in a spreadsheet.
- **Delete study data…**: deletes sessions, distractions, breaks, achievements and goals reached
  (and removes any website block left behind). Spotify data stays. It can't be undone.
- **Export profile…** / **Import profile…**: all your settings (subjects, block lists, goals…) in
  a file, to take them to another PC. Imports are checked and nothing is saved until you click
  **Save**.

---

## Coming from v1

There's nothing special to do:

1. Update the app files and reinstall the dependencies (there are new ones, such as `psutil`
   and `pywebview`):

   ```powershell
   .\.venv\Scripts\python -m pip install -r requirements.txt
   ```

2. Start the app as usual.

Your `config.json`, your statistics (`events.json`, `stats.db`) and Do not disturb keep working
as they are: nothing is migrated or rewritten. New options take their default values and the
study assistant starts **off**: the app behaves as before until you turn it on. Study data is
added to the same files and doesn't change your Spotify statistics.

---

## Games and full screen

While a game or another full-screen program is in front, including “borderless full screen”, the
app doesn't show any window on top of it:

- reminders and the Spotify button wait, and appear when you finish or leave the game;
- if a class is detected, it doesn't ask for the subject until then;
- if a session ends, the summary arrives as a Windows notification.

Spotify still pauses as usual. Browsers don't count: with a full-screen video, the button appears
as always.

Also, reminders never activate, even when you click them: you can answer them without the
program you're using losing focus.

---

## Language

The app is available in Spanish and English: tray, notifications, windows, reminders,
achievements and dashboard. At first it uses the Windows language (Spanish if Windows is in
Spanish, from any country; otherwise English). To change it: **Settings → General → Language**
(Automatic, Español or English). It applies when you save, without restarting.

Dates and numbers follow the chosen language. Your subjects, topics and button text stay as you
typed them (the default button text is translated).

---

## Troubleshooting

**I added a website and it isn't blocked.** Check, in this order:

1. That a **study session is running** (green icon). Nothing is blocked outside sessions.
2. That **Block distractions** and **Block websites** are on, and that the permission says
   **Permission granted**.
3. If the website was already open, **close the tab and open it again** (the browser reuses the
   connection for a while).

**The session ended too early.** Automatic sessions end after 15 minutes without seeing the
class play: if you pause the video for a long time or switch to another tab, it counts as no
class. Raise **End by itself after** or start the session by hand from the tray.

**My campus isn't detected.** Open the class, go to **Settings → Study**, add a word from the
tab title in **Your campus keywords** and click **Test detection**.

**The Spotify button doesn't appear.** Spotify (the desktop app) has to be open and the video
playing in Chrome, Edge or Firefox. For another player, add it in **Settings → Apps**. The
sessions Windows sees are written to `spotify_coordinator.log` at start-up.

**The icon is red.** Windows won't let the app read its media controls. The app retries every
10 s by itself; if it keeps happening, restart the app (tray → **Exit** and open it again).

**I open the shortcut and nothing happens.** If the app was already open, a message tells you:
look for it in the tray.
