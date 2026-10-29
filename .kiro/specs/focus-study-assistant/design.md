# Design Document - Focus Study Assistant

## Overview

Focus Study Assistant expands Spotify Coordinator from a simple media coordination tool into a comprehensive productivity assistant for online learning. The system maintains all existing media coordination functionality while adding learning platform detection, distraction blocking, wellness monitoring, study tracking by subject/topic, gamification, and advanced analytics.

**Design Philosophy:**
- **Preserve Existing Architecture**: Build on proven controller/watcher/UI separation
- **Modular Extensions**: New features as independent modules with clear interfaces
- **Privacy-First**: All data remains local, no network transmission
- **Backwards Compatible**: Existing functionality unchanged when new features disabled
- **Testable**: Pure logic separated from system integration, property-based testing for core algorithms

**Core Goals:**
1. Seamlessly integrate study tracking without disrupting existing media coordination
2. Provide distraction blocking that feels helpful, not restrictive
3. Encourage healthy study habits through wellness reminders
4. Motivate consistent learning through gamification
5. Deliver actionable insights through advanced analytics

## Architecture

### High-Level Component Structure

```
┌─────────────────────────────────────────────────────────────────┐
│ Main Orchestration (main.py)                                    │
│ - Event loop coordination                                        │
│ - Component lifecycle management                                 │
│ - Configuration hot-reload                                       │
└───────────────┬─────────────────────────────────────────────────┘
                │
    ┌───────────┴────────────┬────────────────┬──────────────────┐
    │                        │                │                  │
    ▼                        ▼                ▼                  ▼
┌─────────┐         ┌──────────────┐  ┌─────────────┐  ┌──────────────┐
│ Media   │         │ Study        │  │ Distraction │  │ Wellness     │
│ Watcher │────────▶│ Session      │  │ Blocker     │  │ Monitor      │
│         │         │ Manager      │  │             │  │              │
└────┬────┘         └──────┬───────┘  └──────┬──────┘  └──────┬───────┘
     │                     │                 │                │
     │                     │                 │                │
     ▼                     ▼                 ▼                ▼
┌─────────────────────────────────────────────────────────────────┐
│ Controller (controller.py) - Extended with study mode           │
│ - Media coordination logic (existing)                            │
│ - Study session state management (new)                           │
└───────────────┬─────────────────────────────────────────────────┘
                │
                ▼
┌─────────────────────────────────────────────────────────────────┐
│ Study Statistics Manager (study_stats.py)                        │
│ - Event logging (subject, topic, focus score, distractions)     │
│ - Aggregation (daily stats by subject, goals, streaks)          │
│ - Dashboard generation (extended with study metrics)            │
└───────────────┬─────────────────────────────────────────────────┘
                │
                ▼
┌─────────────────────────────────────────────────────────────────┐
│ Gamification Engine (gamification.py)                           │
│ - Achievement tracking                                           │
│ - Streak calculation                                             │
│ - Focus score computation                                        │
└─────────────────────────────────────────────────────────────────┘
                │
                ▼
┌─────────────────────────────────────────────────────────────────┐
│ UI Layer                                                         │
│ - ButtonUI (existing, extended with session prompts)            │
│ - ConfigGUI (extended with study tabs)                          │
│ - SystemTray (extended with session controls)                   │
└─────────────────────────────────────────────────────────────────┘
```

### Data Flow

```
User starts video on learning platform
           │
           ▼
MediaWatcher detects platform → Learning platform identified
           │
           ▼
StudySessionManager checks active session
           │
           ├─ No session → Prompt user for subject/topic
           │                      │
           │                      ▼
           │              Create StudySession with metadata
           │
           └─ Session exists → Continue tracking
           │
           ▼
Distraction Blocker activates (if configured)
           │
           ▼
Wellness Monitor starts break timers
           │
           ▼
[During session...]
           │
           ├─ User attempts blocked site/app → Block + log distraction
           │
           ├─ Break timer expires → Show reminder → Log completion
           │
           └─ Video pauses/resumes → Standard Spotify coordination
           │
           ▼
User ends session or video closes
           │
           ▼
StudySessionManager finalizes session
           │
           ├─ Calculate focus score
           ├─ Update subject/topic totals
           ├─ Check goal progress
           ├─ Update streak
           └─ Check for achievements
           │
           ▼
Display session summary notification
```

## Components and Interfaces

### 1. StudySessionManager (study_session.py)

**Purpose:** Manages study session lifecycle, subject/topic categorization, and session metadata.

**Key Responsibilities:**
- Detect learning platform sessions
- Prompt for subject/topic selection
- Track active session state
- Calculate and store session metrics

**Core Data Structure:**
```python
@dataclass(frozen=True)
class StudySession:
    session_id: str              # UUID
    subject: str                 # User-defined category
    topic: str                   # Optional subcategory
    platform: str                # "udemy", "coursera", etc.
    started_at: float            # time.time()
    ended_at: float | None       # None while active
    total_study_seconds: float   # Actual study time (video playing)
    distraction_count: int       # Blocked attempts
    breaks_completed: int        # Wellness reminders acknowledged
    focus_score: float           # 0-100, calculated on end
```

**Public Interface:**
```python
class StudySessionManager:
    def __init__(self, config: StudyConfig, 
                 stats: StudyStatisticsManager,
                 gamification: GamificationEngine) -> None
    
    def start_session(self, platform: str, subject: str, 
                     topic: str = "") -> StudySession
    
    def end_session(self, now: float) -> SessionSummary
    
    def get_active_session(self) -> StudySession | None
    
    def record_distraction(self, distraction_type: str) -> None
    
    def record_break_completion(self, break_type: str) -> None
    
    def is_learning_platform(self, app_id: str) -> bool
```

**Learning Platform Detection:**
```python
LEARNING_PLATFORMS = {
    "udemy": ["udemy.com"],
    "coursera": ["coursera.org"],
    "youtube_edu": ["youtube.com/edu", "youtube.com/playlist"],
    "khan": ["khanacademy.org"],
    "edx": ["edx.org"],
    "zoom": ["zoom", "zoom.us"],
    "teams": ["msteams", "teams.microsoft.com"],
    "meet": ["meet.google.com"],
    "canvas": ["instructure.com"],
    "moodle": ["moodle"],
}

def classify_platform(app_id: str, title: str = "") -> str | None:
    """Returns platform identifier or None if not educational."""
    # Check app ID against known platforms
    # Support user-defined custom platforms from config
    # Use title for disambiguation (e.g., YouTube regular vs educational)
```

**Subject/Topic Selection:**
- Prompt displayed as overlay dialog (similar to DND dialogs)
- 30-second timeout → "Uncategorized"
- Last selection remembered as default
- Stored in `study_config.json`:
```json
{
  "subjects": {
    "Mathematics": ["Calculus", "Linear Algebra", "Statistics"],
    "Programming": ["Python", "Web Development", "Algorithms"],
    "History": []
  },
  "last_subject": "Mathematics",
  "last_topic": "Calculus"
}
```

### 2. DistractionBlocker (distraction_blocker.py)

**Purpose:** Prevent access to distracting websites and applications during study sessions.

**Key Responsibilities:**
- Block websites via hosts file modification
- Monitor and terminate blocked applications
- Log distraction attempts
- Restore access when session ends

**Core Data Structure:**
```python
@dataclass
class BlockList:
    websites: list[str]      # Domains to block
    applications: list[str]  # Exe names/paths to block
    enabled: bool            # Master toggle
    
@dataclass
class DistractionAttempt:
    timestamp: float
    type: str               # "website" or "application"
    target: str             # URL or app name
    blocked: bool           # Successfully blocked
```

**Public Interface:**
```python
class DistractionBlocker:
    def __init__(self, config: BlockList) -> None
    
    def activate(self) -> bool:
        """Enable blocking. Returns False if admin rights needed."""
    
    def deactivate(self) -> None:
        """Restore normal access."""
    
    def is_active(self) -> bool
    
    def add_to_blocklist(self, target: str, 
                        type: str) -> None
    
    def remove_from_blocklist(self, target: str) -> None
    
    def check_and_block_apps(self) -> list[str]:
        """Returns list of blocked app names."""
```

**Website Blocking Implementation:**

**Approach:** Modify Windows hosts file to redirect blocked domains to 127.0.0.1

```python
HOSTS_FILE = Path(r"C:\Windows\System32\drivers\etc\hosts")
MARKER_START = "# Focus Study Assistant - Start"
MARKER_END = "# Focus Study Assistant - End"

def block_websites(domains: list[str]) -> None:
    """Add blocking entries to hosts file."""
    # Read current hosts file
    # Remove existing FocusStudyAssistant section
    # Add new section with 127.0.0.1 redirects
    # Requires admin rights - check first
    # Atomic write with backup
```

**Advantages:**
- DNS-level blocking, works in all browsers
- No external dependencies
- Fast, no performance impact

**Disadvantages:**
- Requires admin rights once (at activation)
- Cannot block specific URL paths (only domains)
- Doesn't work with IP addresses

**Application Blocking Implementation:**

**Approach:** Monitor process list, terminate blocked processes

```python
def monitor_and_block_apps(blocklist: list[str], 
                           check_interval: float = 2.0) -> None:
    """Background task checking for blocked apps."""
    while active:
        for process in psutil.process_iter(['name', 'exe']):
            if matches_blocklist(process, blocklist):
                try:
                    process.terminate()
                    log_distraction("application", process.name())
                except psutil.AccessDenied:
                    # System process or elevated - skip
                    continue
        time.sleep(check_interval)
```

**System Protection:**
```python
SYSTEM_PROTECTED = {
    "svchost.exe", "explorer.exe", "dwm.exe", 
    "csrss.exe", "winlogon.exe", "system"
}

def is_safe_to_terminate(process_name: str) -> bool:
    """Never terminate critical system processes."""
    return process_name.lower() not in SYSTEM_PROTECTED
```

### 3. WellnessMonitor (wellness.py)

**Purpose:** Track study time and provide health-related break reminders.

**Key Responsibilities:**
- Track elapsed time in current session
- Trigger break reminders at configured intervals
- Log reminder acknowledgments
- Respect Do Not Disturb mode

**Core Data Structure:**
```python
@dataclass
class WellnessConfig:
    eye_break_minutes: int = 20      # 20-20-20 rule
    posture_break_minutes: int = 45
    hydration_break_minutes: int = 60
    enabled: bool = True

@dataclass
class BreakReminder:
    type: str  # "eye", "posture", "hydration"
    timestamp: float
    message: str
    action: str  # Suggested action
    snoozed: bool
    completed: bool
```

**Public Interface:**
```python
class WellnessMonitor:
    def __init__(self, config: WellnessConfig,
                 is_dnd_active: Callable[[], bool]) -> None
    
    def start_monitoring(self, session_start: float) -> None
    
    def stop_monitoring(self) -> None
    
    def tick(self, now: float) -> BreakReminder | None:
        """Returns reminder to show, or None."""
    
    def snooze_reminder(self, type: str, minutes: int) -> None
    
    def complete_reminder(self, type: str) -> None
```

**Break Reminder Content:**
```python
BREAK_MESSAGES = {
    "eye": {
        "message": "Time for an eye break",
        "action": "Look at something 20 feet away for 20 seconds (20-20-20 rule)",
    },
    "posture": {
        "message": "Time to stretch and move",
        "action": "Stand up, stretch your neck and shoulders, walk around for 2 minutes",
    },
    "hydration": {
        "message": "Time to hydrate",
        "action": "Drink a glass of water",
    },
}
```

**Reminder Display:**
- Non-blocking notification from system tray
- Optional snooze buttons (5 min for eye, 10 min for posture)
- "Completed" button logs acknowledgment
- Suppressed during DND mode

### 4. GamificationEngine (gamification.py)

**Purpose:** Calculate focus scores, track achievements, maintain streaks, and manage study goals.

**Key Responsibilities:**
- Calculate focus score for completed sessions
- Track and award achievements
- Maintain study streaks
- Monitor goal progress

**Core Data Structure:**
```python
@dataclass
class Achievement:
    id: str                  # "first_10_hours"
    title: str               # "Study Pioneer"
    description: str         # "Complete 10 hours of study"
    category: str            # "milestone", "streak", "focus"
    requirement: dict        # {"hours": 10} or {"streak_days": 7}
    unlocked_at: float | None
    icon: str                # Emoji or icon name

@dataclass
class StudyGoal:
    id: str
    type: str                # "daily", "weekly"
    target_minutes: int
    subject: str | None      # None for overall goal
    progress_minutes: int
    achieved: bool
    reset_at: float          # Next reset time

@dataclass
class StudyStreak:
    current_days: int
    longest_days: int
    last_study_date: str     # "YYYY-MM-DD"
    minimum_minutes: int = 30  # Required to count
```

**Public Interface:**
```python
class GamificationEngine:
    def __init__(self, stats: StudyStatisticsManager,
                 config: GamificationConfig) -> None
    
    def calculate_focus_score(self, session: StudySession) -> float:
        """Returns 0-100 score."""
    
    def check_achievements(self, now: float) -> list[Achievement]:
        """Returns newly unlocked achievements."""
    
    def update_streak(self, study_date: date, 
                     minutes: int) -> tuple[int, bool]:
        """Returns (current_streak, was_broken)."""
    
    def get_goal_progress(self, goal_id: str) -> float:
        """Returns 0.0-1.0 progress."""
    
    def get_all_achievements(self) -> list[Achievement]
    
    def get_current_streak(self) -> int
```

**Focus Score Algorithm:**

```python
def calculate_focus_score(session: StudySession) -> float:
    """
    Base score: 80
    Penalties:
    - -5 per distraction attempt
    Bonuses:
    - +10 for sessions >= 45 minutes (Pomodoro+)
    - +5 for completing all wellness reminders
    - +5 for zero distractions
    
    Clamped to [0, 100]
    """
    score = 80.0
    
    # Distraction penalty
    score -= session.distraction_count * 5
    
    # Duration bonus
    if session.total_study_seconds >= 45 * 60:
        score += 10
    
    # Wellness bonus
    expected_breaks = calculate_expected_breaks(session)
    if session.breaks_completed >= expected_breaks:
        score += 5
    
    # Perfect focus bonus
    if session.distraction_count == 0:
        score += 5
    
    return max(0.0, min(100.0, score))
```

**Achievement Definitions:**
```python
ACHIEVEMENTS = [
    # Milestone achievements
    Achievement("first_session", "Getting Started", 
                "Complete your first study session", 
                "milestone", {"sessions": 1}, None, "🎓"),
    Achievement("10_hours", "Dedicated Learner", 
                "Study for 10 total hours", 
                "milestone", {"total_hours": 10}, None, "📚"),
    Achievement("50_hours", "Knowledge Seeker", 
                "Study for 50 total hours", 
                "milestone", {"total_hours": 50}, None, "🎯"),
    Achievement("100_hours", "Master Student", 
                "Study for 100 total hours", 
                "milestone", {"total_hours": 100}, None, "🏆"),
    
    # Streak achievements
    Achievement("3_day_streak", "Consistency Beginner", 
                "Study 3 days in a row", 
                "streak", {"streak_days": 3}, None, "🔥"),
    Achievement("7_day_streak", "Week Warrior", 
                "Study 7 days in a row", 
                "streak", {"streak_days": 7}, None, "⭐"),
    Achievement("30_day_streak", "Monthly Master", 
                "Study 30 days in a row", 
                "streak", {"streak_days": 30}, None, "💎"),
    
    # Focus achievements
    Achievement("perfect_focus", "Laser Focus", 
                "Complete a session with 100 focus score", 
                "focus", {"focus_score": 100}, None, "✨"),
    Achievement("focus_champion", "Focus Champion", 
                "Maintain 90+ average focus score for 7 days", 
                "focus", {"avg_focus": 90, "days": 7}, None, "🌟"),
    
    # Distraction achievements
    Achievement("distraction_free", "Distraction Free", 
                "Avoid 50 distractions", 
                "distraction", {"blocked_count": 50}, None, "🛡️"),
    Achievement("willpower", "Iron Willpower", 
                "Avoid 200 distractions", 
                "distraction", {"blocked_count": 200}, None, "💪"),
    
    # Subject achievements (generated dynamically)
    # e.g., "Math Master": 20 hours in Mathematics
]
```

**Streak Calculation:**
```python
def update_streak(self, study_date: date, minutes: int) -> tuple[int, bool]:
    """
    A day counts if >= minimum_minutes studied.
    Streak breaks if more than 1 day gap.
    Returns (current_streak, was_broken).
    """
    if minutes < self.streak.minimum_minutes:
        return (self.streak.current_days, False)
    
    last_date = date.fromisoformat(self.streak.last_study_date)
    gap_days = (study_date - last_date).days
    
    if gap_days == 0:
        # Same day - no change
        return (self.streak.current_days, False)
    elif gap_days == 1:
        # Consecutive day - extend streak
        self.streak.current_days += 1
        self.streak.longest_days = max(self.streak.longest_days, 
                                       self.streak.current_days)
        self.streak.last_study_date = study_date.isoformat()
        return (self.streak.current_days, False)
    else:
        # Gap > 1 day - streak broken
        old_streak = self.streak.current_days
        self.streak.current_days = 1
        self.streak.last_study_date = study_date.isoformat()
        return (self.streak.current_days, old_streak > 0)
```

### 5. StudyStatisticsManager (study_stats.py)

**Purpose:** Extend existing StatisticsManager with study-specific event types and aggregations.

**Approach:** Subclass or extend existing StatisticsManager to preserve backwards compatibility.

**New Event Types:**
```python
class StudyEventType(Enum):
    STUDY_SESSION_STARTED = "study_session_started"
    STUDY_SESSION_ENDED = "study_session_ended"
    DISTRACTION_BLOCKED = "distraction_blocked"
    BREAK_REMINDER_SHOWN = "break_reminder_shown"
    BREAK_REMINDER_COMPLETED = "break_reminder_completed"
    ACHIEVEMENT_UNLOCKED = "achievement_unlocked"
    GOAL_ACHIEVED = "goal_achieved"
```

**Extended Metadata:**
```python
STUDY_METADATA = {
    "subject": str,
    "topic": str,
    "platform": str,
    "session_duration_minutes": (int, float),
    "focus_score": (int, float),
    "distraction_count": int,
    "distraction_type": str,  # "website" or "application"
    "distraction_target": str,
    "break_type": str,  # "eye", "posture", "hydration"
    "achievement_id": str,
    "goal_id": str,
}
```

**Aggregation Extensions:**
```python
@dataclass
class StudyDayStats:
    # Existing fields from DayStats
    date: str
    
    # New fields
    total_study_minutes: float
    sessions_count: int
    subjects: dict[str, float]  # subject -> minutes
    avg_focus_score: float
    distractions_blocked: int
    breaks_completed: int
    breaks_missed: int
    achievements_unlocked: list[str]

def aggregate_study_days(events: Iterable[Event]) -> dict[str, StudyDayStats]:
    """Aggregate study-specific metrics by day."""
    # Pair SESSION_STARTED with SESSION_ENDED
    # Sum durations by subject
    # Calculate average focus score
    # Count distractions and breaks
```

**Dashboard Extensions:**

The existing `generate_html_dashboard` is extended with new sections:

```python
def generate_study_dashboard(self, output_path: Path, 
                            days: int = 30) -> bool:
    """
    Extended dashboard with:
    - Study time by subject (pie chart)
    - Focus score trend (line chart)
    - Study streak calendar (heatmap)
    - Goal progress bars
    - Achievement badges grid
    - Distraction breakdown (bar chart)
    - Peak productivity hours (heatmap)
    """
```

**CSV Export Extensions:**
```python
def export_study_csv(self, output_path: Path, days: int = 30) -> None:
    """
    Columns: date, subject, topic, platform, duration_minutes,
    focus_score, distractions, breaks_completed, breaks_missed
    """
```

### 6. Controller Extensions (controller.py)

**Purpose:** Integrate study session management with existing media coordination logic.

**Key Changes:**
- Detect learning platforms via MediaWatcher
- Trigger subject/topic selection prompt
- Coordinate distraction blocking activation/deactivation
- Pass session events to StudySessionManager

**Extended State:**
```python
class Controller:
    # Existing fields...
    
    def __init__(self, cfg: Config, actions: Actions,
                 is_dnd_active: Callable[[], bool] = lambda: False,
                 study_session: StudySessionManager | None = None) -> None:
        self._study = study_session
        self._platform_detected = False
```

**Integration Points:**

```python
def update(self, snap: Snapshot, now: float) -> None:
    # Existing logic...
    
    # New: Check if learning platform
    if snap.video == PLAYING and not self._platform_detected:
        if self._study and self._study.is_learning_platform(snap.video_app):
            self._platform_detected = True
            if not self._study.get_active_session():
                self._act.prompt_subject_selection(snap.video_app)
    
    # If video stops, platform no longer detected
    if snap.video != PLAYING:
        self._platform_detected = False
```

**New Actions:**
```python
@dataclass
class Actions:
    # Existing actions...
    
    # New actions
    prompt_subject_selection: Callable[[str], None]  # platform
    show_session_summary: Callable[[SessionSummary], None]
```

### 7. UI Extensions

#### ConfigGUI Extensions (config_gui.py)

**New Configuration Tabs:**

1. **Study Tracking Tab:**
   - Subject list with add/remove/edit
   - Topic management per subject
   - Default subject/topic selection
   - Learning platform list (with add custom)
   - Auto-start session toggle

2. **Distraction Blocking Tab:**
   - Master enable/disable toggle
   - Website blocklist (text area, one per line)
   - Application blocklist (with file picker)
   - "Test Block" button
   - Warning about admin rights requirement

3. **Wellness Tab:**
   - Eye break interval slider (5-60 minutes)
   - Posture break interval slider (15-120 minutes)
   - Hydration interval slider (30-180 minutes)
   - Enable/disable toggles per reminder type
   - Snooze duration configuration

4. **Goals & Gamification Tab:**
   - Daily study time goal (minutes)
   - Weekly subject goals (table)
   - Minimum streak minutes
   - Achievement progress display (read-only)
   - Current streak display
   - "Reset Statistics" button (with confirmation)

**Configuration File Structure:**

```json
{
  "study": {
    "enabled": true,
    "subjects": {
      "Mathematics": ["Calculus", "Linear Algebra"],
      "Programming": ["Python", "Algorithms"]
    },
    "last_subject": "Mathematics",
    "last_topic": "Calculus",
    "custom_platforms": ["customlms.edu"],
    "auto_start_session": true,
    "subject_prompt_timeout_seconds": 30
  },
  "distraction_blocking": {
    "enabled": false,
    "websites": ["reddit.com", "twitter.com", "facebook.com"],
    "applications": ["Discord.exe", "Steam.exe"],
    "check_interval_seconds": 2.0
  },
  "wellness": {
    "enabled": true,
    "eye_break_minutes": 20,
    "posture_break_minutes": 45,
    "hydration_break_minutes": 60,
    "eye_snooze_minutes": 5,
    "posture_snooze_minutes": 10
  },
  "gamification": {
    "enabled": true,
    "daily_goal_minutes": 120,
    "weekly_subject_goals": {
      "Mathematics": 300,
      "Programming": 240
    },
    "streak_minimum_minutes": 30
  }
}
```

#### SystemTray Extensions (system_tray.py)

**Enhanced Menu:**
```
Estado: Estudiando (Matemáticas) - 45 min
━━━━━━━━━━━━━━━━━━━━━━━━━━━
Reanudar ahora (if paused)
━━━━━━━━━━━━━━━━━━━━━━━━━━━
▶ Iniciar sesión de estudio
  ├─ Matemáticas
  │  ├─ Cálculo
  │  └─ Álgebra Lineal
  ├─ Programación
  │  ├─ Python
  │  └─ Algoritmos
  └─ Otra asignatura...
Terminar sesión de estudio (if active)
━━━━━━━━━━━━━━━━━━━━━━━━━━━
No molestar
━━━━━━━━━━━━━━━━━━━━━━━━━━━
Progreso del día: 65% (78/120 min)
Racha actual: 5 días 🔥
━━━━━━━━━━━━━━━━━━━━━━━━━━━
Configuración...    Ctrl+Alt+S
Estadísticas...
Dashboard de estudio...
━━━━━━━━━━━━━━━━━━━━━━━━━━━
Salir
```

**Icon Color States:**
- Grey: Idle (no active session)
- Green: Studying (session active)
- Yellow: Break reminder pending
- Red: Error

**Enhanced Tooltip:**
```
Spotify Coordinator
Estudiando: Matemáticas - Cálculo
Tiempo: 45 min | Enfoque: 95
Objetivo diario: 78/120 min (65%)
Racha: 5 días
```

#### Subject/Topic Selection Dialog

**Design:** Modal overlay dialog (similar to DND custom duration)

**Layout:**
```
┌─────────────────────────────────────┐
│  Sesión de estudio                  │
├─────────────────────────────────────┤
│                                     │
│  Asignatura: [Matemáticas ▼]       │
│                                     │
│  Tema (opcional): [Cálculo ▼]      │
│                                     │
│  ┌───────────────────────────────┐ │
│  │ 💡 Última sesión: Matemáticas │ │
│  │    - Cálculo                  │ │
│  └───────────────────────────────┘ │
│                                     │
│         [Iniciar]  [Cancelar]       │
└─────────────────────────────────────┘
```

**Behavior:**
- Pre-filled with last subject/topic
- 30-second auto-close → "Uncategorized"
- Subject dropdown from config
- Topic dropdown filtered by selected subject
- "Add new..." option in both dropdowns

#### Session Summary Notification

**Design:** Rich notification from system tray after session ends

**Content:**
```
Sesión completada
─────────────────
Asignatura: Matemáticas - Cálculo
Duración: 1h 15min
Puntuación de enfoque: 92/100

✓ 0 distracciones evitadas
✓ 2 descansos completados

🎯 Objetivo diario: 95/120 min
```

## Data Models

### Configuration Schema

**Primary Config (config.json) - Extended:**
```json
{
  // Existing Spotify Coordinator config...
  "study_mode_enabled": false,
  
  // New study config imported from study_config.json if exists
}
```

**Study Config (study_config.json):**
```json
{
  "version": 1,
  "study": { /* as shown above */ },
  "distraction_blocking": { /* as shown above */ },
  "wellness": { /* as shown above */ },
  "gamification": { /* as shown above */ }
}
```

**State Files:**
- `study_session.json`: Active session state (survives app restart)
- `achievements.json`: Unlocked achievements
- `streaks.json`: Current and longest streaks
- `goals.json`: Active goals with progress

### Database Schema (stats.db extensions)

**New Tables:**

```sql
CREATE TABLE IF NOT EXISTS study_sessions (
    session_id TEXT PRIMARY KEY,
    subject TEXT NOT NULL,
    topic TEXT NOT NULL DEFAULT '',
    platform TEXT NOT NULL,
    started_at REAL NOT NULL,
    ended_at REAL,
    duration_seconds REAL,
    focus_score REAL,
    distraction_count INTEGER DEFAULT 0,
    breaks_completed INTEGER DEFAULT 0
);

CREATE INDEX idx_sessions_date ON study_sessions(started_at);
CREATE INDEX idx_sessions_subject ON study_sessions(subject);

CREATE TABLE IF NOT EXISTS study_daily_stats (
    date TEXT PRIMARY KEY,
    total_study_minutes REAL NOT NULL,
    sessions_count INTEGER NOT NULL,
    avg_focus_score REAL NOT NULL,
    distractions_blocked INTEGER NOT NULL,
    breaks_completed INTEGER NOT NULL,
    breaks_missed INTEGER NOT NULL,
    subjects_json TEXT NOT NULL  -- JSON: {"Math": 60, "CS": 45}
);

CREATE TABLE IF NOT EXISTS achievements (
    achievement_id TEXT PRIMARY KEY,
    unlocked_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS study_goals (
    goal_id TEXT PRIMARY KEY,
    type TEXT NOT NULL,  -- "daily" or "weekly"
    target_minutes INTEGER NOT NULL,
    subject TEXT,  -- NULL for overall
    progress_minutes INTEGER DEFAULT 0,
    achieved BOOLEAN DEFAULT 0,
    reset_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS study_streaks (
    id INTEGER PRIMARY KEY CHECK (id = 1),  -- Single row
    current_days INTEGER NOT NULL DEFAULT 0,
    longest_days INTEGER NOT NULL DEFAULT 0,
    last_study_date TEXT NOT NULL,
    minimum_minutes INTEGER NOT NULL DEFAULT 30
);
```

### Event Log Schema (events.json extensions)

**Backwards Compatible:** New event types with study-specific metadata

```json
{
  "timestamp": 1699564800.123,
  "event_type": "study_session_started",
  "metadata": {
    "subject": "Mathematics",
    "topic": "Calculus",
    "platform": "udemy"
  }
}

{
  "timestamp": 1699568400.456,
  "event_type": "study_session_ended",
  "metadata": {
    "subject": "Mathematics",
    "topic": "Calculus",
    "session_duration_minutes": 75.5,
    "focus_score": 92.0,
    "distraction_count": 2
  }
}

{
  "timestamp": 1699565200.789,
  "event_type": "distraction_blocked",
  "metadata": {
    "distraction_type": "website",
    "distraction_target": "reddit.com"
  }
}
```

## Error Handling

### Error Categories and Strategies

**1. Configuration Errors:**
- Invalid study_config.json → Use defaults, notify user
- Missing subjects → Prompt user to add first
- Invalid blocklist entries → Log warning, skip entry

**2. Permission Errors:**
- Cannot modify hosts file → Notify user, disable website blocking
- Cannot terminate process → Log warning, count as distraction

**3. State Recovery:**
- Corrupted study_session.json → Recover metadata from events log
- Corrupted stats.db → Rebuild from events.json (existing behavior)
- Missing achievement unlock date → Use earliest possible from logs

**4. Platform Detection Failures:**
- Unknown platform → Allow manual session start
- SMTC unavailable → Log error, retry (existing behavior)

**5. Timeout Handling:**
- Subject selection timeout → Use "Uncategorized"
- Break reminder ignored → Count as missed, continue session

**Error Notification Strategy:**
- Critical errors (admin rights needed): Modal dialog
- Recoverable errors (platform not detected): Tray notification
- Minor errors (invalid config value): Log only

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system-essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Learning Platform Detection Consistency

*For any* app identifier that matches a known learning platform pattern, the system SHALL classify it as educational content.

**Validates: Requirements 1.1, 1.4**

### Property 2: Study Time Recording Completeness

*For any* study session with a defined start and end time, the recorded duration SHALL equal the difference between end and start times.

**Validates: Requirements 1.3, 1.5**

### Property 3: Session Timeout Categorization

*For any* study session where the user does not respond to subject selection within the timeout period, the session SHALL be categorized as "Uncategorized".

**Validates: Requirements 2.4**

### Property 4: Subject/Topic Persistence

*For any* subject and topic selection made during a session, those values SHALL be offered as defaults for the next session.

**Validates: Requirements 2.5**

### Property 5: Study Time Attribution

*For any* study session associated with a subject and topic, all recorded time SHALL be attributed to that subject and topic in statistics.

**Validates: Requirements 2.6, 2.7**

### Property 6: Domain Blocking Pattern Matching

*For any* domain pattern in the blocklist, all subdomains SHALL match the blocking rule.

**Validates: Requirements 3.4**

### Property 7: Wildcard URL Pattern Matching

*For any* wildcard pattern configured, all URLs matching the pattern SHALL be identified for blocking.

**Validates: Requirements 3.5**

### Property 8: Blocking State Round-Trip

*For any* blocklist configuration, activating blocking then deactivating SHALL restore the original unblocked state.

**Validates: Requirements 3.7**

### Property 9: Distraction Logging Completeness

*For any* distraction attempt during a study session, that attempt SHALL appear in the session's distraction statistics.

**Validates: Requirements 4.5**

### Property 10: System Process Protection

*For any* process name that matches a critical system process identifier, the Distraction_Blocker SHALL never attempt to terminate it, regardless of blocklist configuration.

**Validates: Requirements 4.6**

### Property 11: Break Reminder Timing

*For any* configured break interval and elapsed study time, when elapsed time equals or exceeds the interval, a break reminder SHALL be triggered.

**Validates: Requirements 5.2, 6.2, 7.2**

### Property 12: Snooze Reminder Rescheduling

*For any* break reminder that is snoozed for a specified duration, the reminder SHALL reappear after exactly that duration has elapsed.

**Validates: Requirements 5.4, 6.4**

### Property 13: DND Break Suppression

*For any* study session where Do Not Disturb mode is active, no break reminders SHALL be displayed regardless of elapsed time.

**Validates: Requirements 5.6**

### Property 14: Break Completion Tracking

*For any* break reminder that is marked as completed or dismissed, that outcome SHALL be recorded in the session statistics.

**Validates: Requirements 6.5, 7.4**

### Property 15: Daily Goal Progress Calculation

*For any* daily study time goal and accumulated study time, progress SHALL equal (accumulated_time / goal) clamped to [0, 1].

**Validates: Requirements 8.2**

### Property 16: Goal Achievement Notification

*For any* study goal where progress reaches or exceeds 100%, an achievement notification SHALL be triggered.

**Validates: Requirements 8.3, 9.3**

### Property 17: Daily Goal Reset

*For any* daily goal, progress SHALL be reset to zero after midnight local time.

**Validates: Requirements 8.4**

### Property 18: Weekly Goal Reset

*For any* weekly goal, progress SHALL be reset to zero after Monday at midnight local time.

**Validates: Requirements 9.4**

### Property 19: Subject-Specific Progress Tracking

*For any* subject with a defined goal, recorded study time for that subject SHALL contribute to that subject's goal progress and no other subject's progress.

**Validates: Requirements 9.2**

### Property 20: Goal Achievement Rate Calculation

*For any* set of daily goals over a time period, the achievement rate SHALL equal (days_achieved / total_days).

**Validates: Requirements 8.5**

### Property 21: Achievement Unlock at Threshold

*For any* achievement with a defined milestone threshold, when the tracked metric reaches or exceeds that threshold, the achievement SHALL unlock.

**Validates: Requirements 10.1**

### Property 22: Streak Calculation from Consecutive Days

*For any* sequence of study days each having at least the minimum required minutes, the current streak SHALL equal the length of the longest consecutive sequence ending with the most recent day.

**Validates: Requirements 10.2**

### Property 23: Focus Score Range Constraint

*For any* study session inputs (duration, distractions, breaks), the calculated focus score SHALL be within the range [0, 100].

**Validates: Requirements 11.2**

### Property 24: Focus Score Distraction Monotonicity

*For any* two study sessions that differ only in distraction count, the session with more distractions SHALL have a focus score less than or equal to the other session.

**Validates: Requirements 11.3**

### Property 25: Focus Score Duration Bonus

*For any* study session with duration equal to or exceeding 45 minutes, the focus score SHALL include a duration bonus compared to the base calculation.

**Validates: Requirements 11.4**

### Property 26: Focus Score Wellness Bonus

*For any* study session where all expected wellness reminders were completed, the focus score SHALL include a wellness completion bonus.

**Validates: Requirements 11.5**

### Property 27: Average Focus Score Calculation

*For any* set of study sessions over a time period, the average focus score SHALL equal the sum of all session focus scores divided by the session count.

**Validates: Requirements 11.6, 11.7**

### Property 28: Statistics Aggregation Consistency

*For any* set of study events, the total study time reported in aggregated statistics SHALL equal the sum of all individual session durations.

**Validates: Requirements 12.1, 12.2**

### Property 29: Subject Breakdown Completeness

*For any* aggregated study statistics by subject, the sum of all subject times SHALL equal the total study time.

**Validates: Requirements 12.2**

### Property 30: Distraction Blocking Conditional Activation

*For any* study session start event, the Distraction_Blocker SHALL activate if and only if blocking is configured as enabled.

**Validates: Requirements 13.5**

### Property 31: Session Summary Accuracy

*For any* completed study session, the displayed summary SHALL contain the session's actual duration, calculated focus score, and recorded distraction count.

**Validates: Requirements 13.6**

### Property 32: Auto-Start on Platform Detection

*For any* learning platform detection event when no session is active, a study session SHALL be started automatically.

**Validates: Requirements 13.7**

### Property 33: Data Migration Preservation

*For any* existing event in the old statistics format, after migration to the new schema, the event data SHALL be preserved without loss.

**Validates: Requirements 16.6**

## Testing Strategy

### Unit Testing

**Existing Coverage:** 454 tests, 94% coverage - PRESERVE

**New Test Modules:**

1. **test_study_session.py:**
   - Session lifecycle (start, end, metadata)
   - Platform detection (known and custom)
   - Subject/topic assignment
   - Distraction counting
   - Break completion tracking

2. **test_distraction_blocker.py:**
   - Blocklist management (add/remove)
   - Website blocking logic (hosts file parsing)
   - App termination logic (process matching)
   - System protection (never kill critical processes)
   - Activation/deactivation

3. **test_wellness.py:**
   - Timer calculation (intervals, elapsed time)
   - Reminder generation (type, message)
   - Snooze logic
   - DND suppression

4. **test_gamification.py:**
   - Focus score calculation (various scenarios)
   - Achievement checking (all achievement types)
   - Streak calculation (consecutive, broken, same-day)
   - Goal progress tracking

5. **test_study_stats.py:**
   - Event logging (new event types)
   - Aggregation (by subject, by day)
   - Dashboard data generation
   - CSV export format

### Property-Based Testing

**Why PBT Applies:** Focus Study Assistant contains extensive pure logic suitable for property-based testing:
- Mathematical calculations (focus score, progress percentages, averages)
- Data aggregations (session summaries, statistics by subject)
- State transitions (streaks, goals, achievements)
- Pattern matching (domain blocking, URL wildcards)
- Invariants that must hold across all valid inputs

**PBT Library:** Hypothesis (Python's standard PBT library)

**Test Configuration:**
- Minimum 100 iterations per property test
- Each test references its design document property via tag comment
- Tag format: `# Feature: focus-study-assistant, Property N: [property text]`

**Property Test Cases:**

#### Focus Score Properties

```python
from hypothesis import given, strategies as st

@given(
    duration_minutes=st.integers(min_value=1, max_value=300),
    distraction_count=st.integers(min_value=0, max_value=50),
    breaks_completed=st.integers(min_value=0, max_value=10),
    breaks_expected=st.integers(min_value=0, max_value=10)
)
def test_focus_score_range(duration_minutes, distraction_count, 
                           breaks_completed, breaks_expected):
    """Property: Focus score always between 0 and 100."""
    session = create_session(
        duration_minutes=duration_minutes,
        distraction_count=distraction_count,
        breaks_completed=breaks_completed
    )
    score = calculate_focus_score(session, breaks_expected)
    assert 0 <= score <= 100

@given(
    distraction_count=st.integers(min_value=0, max_value=20)
)
def test_focus_score_distraction_monotonic(distraction_count):
    """Property: More distractions = lower or equal score."""
    session1 = create_session(distraction_count=distraction_count)
    session2 = create_session(distraction_count=distraction_count + 1)
    score1 = calculate_focus_score(session1)
    score2 = calculate_focus_score(session2)
    assert score1 >= score2
```

#### Streak Calculation Properties

```python
@given(st.lists(st.dates(), min_size=1, max_size=100))
def test_streak_never_exceeds_dates(dates):
    """Property: Streak length never exceeds number of unique dates."""
    dates = sorted(set(dates))
    streak = calculate_streak_from_dates(dates, min_minutes=30)
    assert streak.current_days <= len(dates)

@given(st.lists(st.dates(), min_size=2, max_size=50))
def test_streak_idempotent_same_day(dates):
    """Property: Recording same day multiple times doesn't change streak."""
    streak = StudyStreak(0, 0, "2020-01-01", 30)
    for date in dates:
        first_update = update_streak(streak, date, 60)
        second_update = update_streak(streak, date, 60)
        assert first_update == second_update
```

#### Subject Time Aggregation Properties

```python
@given(st.lists(
    st.tuples(
        st.text(min_size=1, max_size=20),  # subject
        st.integers(min_value=1, max_value=300)  # minutes
    ),
    min_size=0,
    max_size=100
))
def test_total_time_equals_sum(sessions):
    """Property: Total study time = sum of all session durations."""
    events = [
        create_study_session_ended_event(subject, minutes)
        for subject, minutes in sessions
    ]
    stats = aggregate_study_days(events)
    total = sum(day.total_study_minutes for day in stats.values())
    expected = sum(minutes for _, minutes in sessions)
    assert abs(total - expected) < 0.01  # Float precision

@given(st.lists(
    st.tuples(st.text(), st.integers(min_value=1, max_value=100)),
    min_size=1
))
def test_subject_breakdown_sums_to_total(sessions):
    """Property: Sum of subject times = total time."""
    events = [create_event(subj, mins) for subj, mins in sessions]
    stats = aggregate_study_days(events)
    for day in stats.values():
        subject_sum = sum(day.subjects.values())
        assert abs(subject_sum - day.total_study_minutes) < 0.01
```

#### Distraction Blocker Properties

```python
@given(st.lists(st.text(min_size=1, max_size=50), min_size=0, max_size=100))
def test_blocklist_add_remove_roundtrip(domains):
    """Property: Add then remove restores empty state."""
    blocker = DistractionBlocker(BlockList([], [], True))
    for domain in domains:
        blocker.add_to_blocklist(domain, "website")
    for domain in domains:
        blocker.remove_from_blocklist(domain)
    assert blocker.get_blocklist() == ([], [])

@given(st.text(min_size=1))
def test_system_processes_never_blocked(process_name):
    """Property: System processes always safe."""
    # Even if added to blocklist, system processes not terminated
    for system_process in SYSTEM_PROTECTED:
        assert not should_terminate(system_process)
```

#### Achievement Unlock Properties

```python
@given(
    total_hours=st.integers(min_value=0, max_value=500),
    streak_days=st.integers(min_value=0, max_value=100)
)
def test_achievement_unlock_monotonic(total_hours, streak_days):
    """Property: Once unlocked, stays unlocked."""
    engine = GamificationEngine(...)
    
    # Set initial stats
    set_total_hours(engine, total_hours)
    set_streak(engine, streak_days)
    
    unlocked1 = {a.id for a in engine.check_achievements()}
    
    # Add more progress
    set_total_hours(engine, total_hours + 10)
    set_streak(engine, streak_days + 1)
    
    unlocked2 = {a.id for a in engine.check_achievements()}
    
    # Previously unlocked still unlocked
    assert unlocked1.issubset(unlocked2)
```

### Integration Testing

**1. End-to-End Session Flow:**
- Start app → Detect learning platform → Prompt subject → Block distractions → Complete session → Verify stats

**2. Distraction Blocking:**
- Activate blocking → Launch blocked app → Verify termination
- Access blocked website → Verify redirect

**3. Break Reminders:**
- Start session → Wait for break interval → Verify notification
- Snooze → Verify re-notification

**4. Dashboard Generation:**
- Record various sessions → Generate dashboard → Verify charts render

### Manual Testing Checklist

**Configuration UI:**
- [ ] Add/edit/remove subjects and topics
- [ ] Configure blocklists
- [ ] Test wellness sliders
- [ ] Preview changes without saving

**Session Management:**
- [ ] Manual session start with subject selection
- [ ] Auto-detect learning platform
- [ ] Session survives app restart
- [ ] Session summary displays correctly

**Distraction Blocking:**
- [ ] Website blocking works in all browsers
- [ ] App termination works
- [ ] System processes never terminated
- [ ] Blocking disabled when session ends

**Break Reminders:**
- [ ] Eye reminder at correct interval
- [ ] Snooze works
- [ ] DND suppresses reminders
- [ ] Completion tracked

**Gamification:**
- [ ] Focus score calculated correctly
- [ ] Achievements unlock at milestones
- [ ] Streak updates daily
- [ ] Goals track progress

**Dashboard:**
- [ ] All charts render
- [ ] Data matches manual calculation
- [ ] Theme toggle works
- [ ] Export CSV complete

## Performance Requirements

### Resource Limits

**CPU Usage:**
- Idle (no session): ≤ 0.1% (existing baseline maintained)
- Active monitoring: ≤ 1.0%
  - Distraction blocker: ≤ 0.3% (process checks every 2s)
  - Wellness timers: negligible
  - Stats aggregation: ≤ 0.1%

**Memory Usage:**
- Total: ≤ 100 MB
  - Base app: ~30 MB (existing)
  - Study session manager: ~5 MB
  - Distraction blocker: ~10 MB (process list cache)
  - Gamification engine: ~5 MB (achievement state)
  - UI extensions: ~10 MB
  - Stats extensions: ~10 MB

**Disk I/O:**
- Event logging: append-only, batched every 5s (existing)
- Database writes: after session end only
- Configuration: on change only
- Hosts file: once per session (if blocking enabled)

**Responsiveness:**
- Subject selection prompt: ≤ 200ms to display
- Distraction check: ≤ 500ms per cycle
- Break reminder: ≤ 200ms to display
- Session summary: ≤ 1s to generate
- Dashboard: ≤ 2s for 90 days (existing requirement)

### Optimization Strategies

**1. Lazy Loading:**
- Load achievement definitions on first use
- Initialize distraction blocker only when enabled
- Load dashboard template only when generating

**2. Caching:**
- Cache process list for 2-second intervals
- Cache platform detection results per app ID
- Cache parsed hosts file between modifications

**3. Background Processing:**
- Stats aggregation in background thread
- Achievement checking after session end (async)
- Dashboard generation non-blocking

**4. Database Optimization:**
- Indexes on frequently queried fields
- Batch inserts for daily stats
- Vacuum database weekly (existing)

## Deployment Strategy

### Installation

**Prerequisites (unchanged):**
- Windows 10/11
- Python 3.9-3.13
- Admin rights for website blocking (optional)

**Installation Steps:**
```powershell
# Existing installation
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt

# New dependencies in requirements.txt:
# psutil>=5.9.0,<7  # Process monitoring
# (all other dependencies unchanged)
```

**First Run:**
1. Detect existing config.json → Preserve settings
2. Create study_config.json with defaults if not exists
3. Check admin rights → Warn if website blocking unavailable
4. Initialize databases with new tables (migration)
5. Show welcome dialog explaining new features (one-time)

### Migration from Spotify Coordinator

**Data Migration:**
1. Existing events.json preserved (100% compatible)
2. Existing stats.db extended with new tables
3. Existing config.json unchanged (new features disabled by default)
4. Create new study_config.json alongside

**Backwards Compatibility Guarantees:**
- All existing features work identically
- Existing keyboard shortcuts unchanged
- Existing tray icon behavior preserved
- Existing statistics format maintained
- Test suite passes for original functionality

**Rollback Strategy:**
- Disable study features in config
- Remove study_config.json
- App behaves as original Spotify Coordinator

### Configuration Import/Export

**Profile Structure:**
```json
{
  "version": 1,
  "spotify_coordinator": { /* existing config */ },
  "focus_study_assistant": { /* study config */ }
}
```

**Use Cases:**
- Share configuration between computers
- Backup before experimentation
- Reset to defaults without losing custom subjects

## Privacy and Security

### Data Collection

**Locally Stored Only:**
- Study session metadata (subject, topic, duration, scores)
- Distraction attempts (type, timestamp - NO URLs or window titles)
- Break reminder responses (completed/missed)
- Achievement unlock times
- Goal progress

**NOT Stored:**
- Specific URLs visited
- Window titles or tab names
- Video titles or course content
- Process command-line arguments
- Any personally identifiable information beyond local app names

**Data Sanitization:**
```python
def sanitize_distraction_target(target: str) -> str:
    """
    Only store domain for websites (no paths/queries).
    Only store executable name for apps (no paths/arguments).
    """
    if is_url(target):
        parsed = urlparse(target)
        return parsed.netloc  # e.g., "reddit.com"
    else:
        return Path(target).name  # e.g., "Discord.exe"
```

### Network Isolation

**Verification:**
- No network libraries imported beyond existing dependencies
- No HTTP/HTTPS requests
- No telemetry or analytics
- No external API calls

**Code Review Checklist:**
- [ ] No `requests`, `urllib`, `http.client` imports in new code
- [ ] No `socket` connections
- [ ] No cloud service SDKs
- [ ] All data paths point to local app directory

### Permission Model

**Required Permissions:**
- File system: Read/write app directory (existing)
- SMTC access: Monitor media sessions (existing)
- System tray: Display icon and notifications (existing)

**Optional Permissions:**
- Admin rights: Modify hosts file for website blocking (one-time, user consent)
- Process termination: Kill user-owned processes (no elevation needed)

**Permission Handling:**
```python
def request_admin_for_blocking() -> bool:
    """
    Check if admin rights available.
    If not, show dialog explaining website blocking unavailable.
    Never automatically elevate.
    """
    if not is_admin():
        response = messagebox.askyesno(
            "Website Blocking",
            "Website blocking requires administrator privileges.\n\n"
            "You can:\n"
            "- Run the app as administrator once to enable blocking\n"
            "- Continue without website blocking (apps still blocked)\n"
            "- Configure blocking later\n\n"
            "Enable website blocking now?"
        )
        if response:
            # Show instructions to restart as admin
            return False
    return True
```

### Data Deletion

**Delete All Study Data:**
```python
def delete_all_study_data(confirm: bool = True) -> None:
    """
    Remove all study-related data:
    - study_config.json
    - study_session.json
    - achievements.json
    - streaks.json
    - goals.json
    - Study events from events.json
    - Study tables from stats.db
    
    Preserves: Original Spotify coordination data
    """
    if confirm:
        result = messagebox.askyesnocancel(
            "Delete Study Data",
            "Delete all study sessions, achievements, and statistics?\n\n"
            "This cannot be undone.\n"
            "Spotify coordination data will be preserved.",
            icon="warning"
        )
        if not result:
            return
    
    # Delete files
    for path in [study_config, session_state, achievements, ...]:
        path.unlink(missing_ok=True)
    
    # Remove study events from events.json
    events = read_events()
    non_study = [e for e in events if e.event_type not in STUDY_EVENT_TYPES]
    write_events(non_study)
    
    # Drop study tables from database
    execute_sql("DROP TABLE IF EXISTS study_sessions")
    # ...
    
    messagebox.showinfo("Data Deleted", 
                       "All study data has been removed.")
```

## Future Enhancements

**Phase 2 Features (not in this design):**
1. Pomodoro timer integration
2. Collaborative study sessions (local network only)
3. Study calendar with planning
4. Subject-specific blocking profiles
5. Export study certificates (PDF)
6. Integration with learning management systems (LMS APIs)
7. Voice commands for session control
8. AI-based distraction prediction
9. Spaced repetition reminders
10. Study group coordination

**Extensibility Points:**
- Plugin system for custom learning platforms
- Webhook support for external integrations
- Custom achievement definitions
- Theming system for UI customization

## Appendix

### Dependencies

**Existing (preserved):**
```
winrt-runtime>=3.2,<4
winrt-Windows.Foundation>=3.2,<4
winrt-Windows.Foundation.Collections>=3.2,<4
winrt-Windows.Media.Control>=3.2,<4
Pillow>=10,<12
pystray>=0.19.4,<1
```

**New:**
```
psutil>=5.9.0,<7  # Process monitoring for app blocking
```

**Test Dependencies (new):**
```
hypothesis>=6.82.0,<7  # Property-based testing
```

### File Structure

```
spotify-coordinator/
├── main.py                    # Orchestration (extended)
├── controller.py              # Logic (extended)
├── media.py                   # SMTC watcher (extended)
├── ui.py                      # Button UI (extended)
├── config_gui.py              # Config window (extended)
├── system_tray.py             # Tray icon (extended)
├── statistics_manager.py      # Stats (base, preserved)
├── dnd_manager.py             # Do Not Disturb (preserved)
├── config.py                  # Config handling (extended)
│
├── study_session.py           # NEW: Session management
├── distraction_blocker.py     # NEW: Blocking logic
├── wellness.py                # NEW: Break reminders
├── gamification.py            # NEW: Achievements & goals
├── study_stats.py             # NEW: Study statistics
├── study_dialogs.py           # NEW: Subject/topic prompts
│
├── config.json                # Main config (extended)
├── study_config.json          # NEW: Study settings
├── study_session.json         # NEW: Active session state
├── achievements.json          # NEW: Unlocked achievements
├── streaks.json               # NEW: Streak data
├── goals.json                 # NEW: Active goals
│
├── events.json                # Event log (extended)
├── stats.db                   # SQLite DB (extended schema)
├── estadisticas.html          # Dashboard (extended)
│
├── tests/
│   ├── test_controller.py     # Existing tests (preserved)
│   ├── test_study_session.py  # NEW: Session tests
│   ├── test_distraction_blocker.py  # NEW: Blocking tests
│   ├── test_wellness.py       # NEW: Wellness tests
│   ├── test_gamification.py   # NEW: Gamification tests
│   └── test_study_stats.py    # NEW: Stats tests
│
└── requirements.txt           # Updated dependencies
```

### Glossary of Abbreviations

- **SMTC**: System Media Transport Controls (Windows API)
- **DND**: Do Not Disturb
- **PBT**: Property-Based Testing
- **GUI**: Graphical User Interface
- **CSV**: Comma-Separated Values
- **LMS**: Learning Management System
- **UUID**: Universally Unique Identifier
- **API**: Application Programming Interface

---

**Document Version:** 1.0  
**Last Updated:** 2024-12-21  
**Status:** Ready for Review
