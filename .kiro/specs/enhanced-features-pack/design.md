# Design Document: Enhanced Features Pack

## Overview

This design extends the Spotify Coordinator application with six major enhancements that improve usability, configurability, and observability. The enhancements maintain the existing architecture's separation of concerns (Controller for pure logic, MediaWatcher for SMTC integration, UI for presentation, Main for orchestration) while adding new subsystems for system tray integration, user preferences management, comprehensive testing, smooth animations, graphical configuration, and usage statistics.

The design prioritizes backward compatibility, thread-safety, and maintainability. All new features integrate seamlessly with the existing config.json structure, adding new optional fields with sensible defaults. The architecture ensures that each enhancement can be developed and tested independently while maintaining cohesive system behavior.

## Architecture

```mermaid
graph TD
    Main[Main Orchestrator<br/>asyncio event loop]
    Controller[Controller<br/>Pure Logic]
    MediaWatcher[MediaWatcher<br/>SMTC Integration]
    UI[ButtonUI<br/>Tkinter Thread]
    TrayIcon[SystemTrayIcon<br/>pystray Thread]
    ConfigGUI[ConfigGUI<br/>Tkinter Window]
    Stats[StatisticsManager<br/>JSON + SQLite]
    Animator[AnimationManager<br/>UI Effects]
    DoNotDisturb[DoNotDisturbManager<br/>State Persistence]
    
    Main --> Controller
    Main --> MediaWatcher
    Main --> UI
    Main --> TrayIcon
    Main --> Stats
    
    Controller --> UI
    Controller --> Stats
    
    UI --> Animator
    UI --> DoNotDisturb
    
    TrayIcon --> ConfigGUI
    TrayIcon --> Controller
    TrayIcon --> DoNotDisturb
    
    ConfigGUI --> Config[config.json]
    Stats --> EventLog[events.json]
    Stats --> StatsDB[stats.db SQLite]
    DoNotDisturb --> DndState[dnd_state.json]
```

## Components and Interfaces

### Component 1: SystemTrayIcon

**Purpose**: Provides persistent system tray presence with status indication and quick access to application controls.

**Interface**:
```python
class SystemTrayIcon:
    def __init__(self, controller: Controller, config: Config, 
                 on_config: Callable[[], None], on_stats: Callable[[], None]) -> None:
        """Initialize system tray icon with controller reference and callbacks."""
        ...
    
    def start(self) -> None:
        """Start the system tray icon in a background thread."""
        ...
    
    def stop(self) -> None:
        """Stop the system tray icon and cleanup resources."""
        ...
    
    def update_status(self, status: TrayStatus) -> None:
        """Update the tray icon to reflect current application status.
        
        Thread-safe: can be called from any thread.
        """
        ...
    
    def show_notification(self, title: str, message: str) -> None:
        """Display a system notification.
        
        Thread-safe: can be called from any thread.
        """
        ...
```

**Responsibilities**:
- Create and manage system tray icon using pystray library
- Maintain icon state (active/paused/error) with visual distinction
- Provide context menu with actions: Toggle Monitoring, Show Status, Open Configuration, View Logs, Exit
- Handle icon click events to show current status tooltip
- Coordinate with DoNotDisturbManager for pause/resume functionality
- Display notifications for important state changes
- Run in dedicated thread to avoid blocking main event loop

**Icon States**:
- **Active** (green): Monitoring is active, system operational
- **Paused** (yellow): Do Not Disturb mode enabled
- **Error** (red): System error or Spotify connection lost

### Component 2: DoNotDisturbManager

**Purpose**: Manages "Do Not Disturb" mode with multiple timing options and persistent state across application restarts.

**Interface**:
```python
class DoNotDisturbMode(Enum):
    OFF = "off"
    SESSION = "session"           # Until video session ends
    TIMED_15 = "timed_15"         # 15 minutes
    TIMED_30 = "timed_30"         # 30 minutes
    TIMED_60 = "timed_60"         # 60 minutes
    UNTIL_TIME = "until_time"     # Until specific clock time

@dataclass
class DoNotDisturbState:
    mode: DoNotDisturbMode
    enabled_at: float             # timestamp when enabled
    expires_at: float | None      # timestamp when expires (None for SESSION)
    target_time: str | None       # "HH:MM" for UNTIL_TIME mode

class DoNotDisturbManager:
    def __init__(self, state_file: str = "dnd_state.json") -> None:
        """Initialize DND manager and load persisted state."""
        ...
    
    def enable(self, mode: DoNotDisturbMode, now: float, 
               target_time: str | None = None) -> None:
        """Enable Do Not Disturb mode with specified duration."""
        ...
    
    def disable(self) -> None:
        """Disable Do Not Disturb mode."""
        ...
    
    def is_active(self, now: float) -> bool:
        """Check if Do Not Disturb mode is currently active."""
        ...
    
    def get_state(self) -> DoNotDisturbState | None:
        """Get current DND state for display purposes."""
        ...
    
    def on_video_stopped(self, now: float) -> None:
        """Notify manager that video session ended (for SESSION mode)."""
        ...
    
    def save_state(self) -> None:
        """Persist current state to disk."""
        ...
    
    def load_state(self) -> None:
        """Load persisted state from disk."""
        ...
```

**Responsibilities**:
- Track Do Not Disturb mode and expiration time
- Persist state to JSON file for recovery after restart
- Validate expiration and auto-disable when time reached
- Integrate with Controller to suppress button display when active
- Provide UI feedback on remaining time
- Handle SESSION mode by monitoring video playback state

**UI Integration Points**:
- Right-click menu on floating button shows DND options
- System tray menu includes DND toggle and options
- Visual indicator on button when DND is active (subtle badge or color shift)

### Component 3: AnimationManager

**Purpose**: Provides smooth, configurable animations for UI show/hide transitions.

**Interface**:
```python
class AnimationType(Enum):
    NONE = "none"
    FADE = "fade"
    SLIDE = "slide"
    FADE_SLIDE = "fade_slide"

@dataclass
class AnimationConfig:
    type: AnimationType
    duration_ms: int = 300
    enabled: bool = True

class AnimationManager:
    def __init__(self, config: AnimationConfig) -> None:
        """Initialize animation manager with configuration."""
        ...
    
    def animate_show(self, window: tk.Toplevel, 
                     final_x: int, final_y: int,
                     on_complete: Callable[[], None]) -> None:
        """Animate window appearance from hidden to visible.
        
        Must be called from Tkinter thread.
        """
        ...
    
    def animate_hide(self, window: tk.Toplevel,
                     on_complete: Callable[[], None]) -> None:
        """Animate window disappearance from visible to hidden.
        
        Must be called from Tkinter thread.
        """
        ...
    
    def update_config(self, config: AnimationConfig) -> None:
        """Update animation configuration (for live preview in config GUI)."""
        ...
```

**Responsibilities**:
- Implement smooth fade in/out using window opacity (0.0 to 1.0)
- Implement slide from edge using coordinate interpolation with easing
- Combine fade and slide for compound animation
- Use time-based interpolation for consistent speed regardless of frame rate
- Allow disabling animations for accessibility or performance
- Provide easing function (ease-out) for natural motion feel
- Cancel in-progress animation if new animation requested

**Animation Details**:
- **Fade**: Opacity transitions from 0.0 to 1.0 (show) or 1.0 to 0.0 (hide)
- **Slide**: Position transitions from off-screen to final position (show) or final to off-screen (hide)
- **Ease-out function**: `t => 1 - (1 - t)^2` for smooth deceleration
- **Frame rate**: Target 60 FPS (16ms intervals) for smooth motion

### Component 4: ConfigGUI

**Purpose**: Provides graphical interface for editing all application settings with live preview and validation.

**Interface**:
```python
class ConfigGUI:
    def __init__(self, config_path: str = "config.json") -> None:
        """Initialize configuration GUI with current config."""
        ...
    
    def show(self) -> None:
        """Display configuration window (creates window if not exists)."""
        ...
    
    def hide(self) -> None:
        """Hide configuration window without destroying it."""
        ...
    
    def save_and_apply(self) -> bool:
        """Validate and save configuration, apply to running application.
        
        Returns True if successful, False if validation failed.
        """
        ...
    
    def restore_defaults(self) -> None:
        """Reset all fields to default values."""
        ...
    
    def apply_without_closing(self) -> bool:
        """Apply changes without closing window (for preview)."""
        ...
```

**Responsibilities**:
- Create ttk-based modern UI with tabbed interface
- Organize settings into logical tabs: General, Timing, Applications, UI/Animations, Advanced, Statistics
- Provide appropriate input widgets: Spinbox for numbers, Entry for text, Combobox for selections, Checkbutton for booleans
- Implement real-time preview for visual settings (button position, animation style)
- Validate input ranges (e.g., timing values must be positive)
- Display current values on load, track modifications
- Provide Save, Cancel, Restore Defaults, Apply buttons
- Show validation errors with clear messaging
- Support keyboard shortcut (Ctrl+,) for quick access
- Thread-safe: GUI runs in Tkinter thread, communicates via queues

**Tab Organization**:

1. **General Tab**: wait_seconds, debounce_seconds, button_timeout_seconds, button_text
2. **Timing Tab**: poll_seconds, animation duration, auto-hide timing
3. **Applications Tab**: video_apps list (editable), spotify_app identifier
4. **UI/Animations Tab**: Animation type selector, duration, position selector with preview, enable/disable animations
5. **Advanced Tab**: Log level, startup behavior, do-not-disturb defaults
6. **Statistics Tab**: Enable/disable statistics, view summary, export options, clear data

### Component 5: StatisticsManager

**Purpose**: Tracks application usage patterns and provides insights into user behavior and system performance.

**Interface**:
```python
class EventType(Enum):
    BUTTON_SHOWN = "button_shown"
    BUTTON_ACCEPTED = "button_accepted"
    BUTTON_DISMISSED = "button_dismissed"
    BUTTON_TIMEOUT = "button_timeout"
    SPOTIFY_PAUSED = "spotify_paused"
    SPOTIFY_RESUMED = "spotify_resumed"
    VIDEO_STARTED = "video_started"
    VIDEO_PAUSED = "video_paused"
    DND_ENABLED = "dnd_enabled"
    DND_DISABLED = "dnd_disabled"

@dataclass
class Event:
    timestamp: float
    event_type: EventType
    metadata: dict[str, Any]

class StatisticsManager:
    def __init__(self, events_file: str = "events.json", 
                 db_file: str = "stats.db",
                 enabled: bool = True) -> None:
        """Initialize statistics manager with storage paths."""
        ...
    
    def log_event(self, event_type: EventType, metadata: dict[str, Any] | None = None) -> None:
        """Log an event with timestamp and optional metadata.
        
        Thread-safe: can be called from any thread.
        """
        ...
    
    def get_summary(self, days: int = 30) -> StatsSummary:
        """Get aggregated statistics for the last N days."""
        ...
    
    def export_csv(self, output_path: str, days: int = 30) -> None:
        """Export statistics to CSV file."""
        ...
    
    def generate_html_dashboard(self, output_path: str, days: int = 30) -> None:
        """Generate HTML dashboard with visualizations."""
        ...
    
    def clear_old_events(self, days: int = 90) -> None:
        """Remove events older than N days to manage storage."""
        ...
    
    def disable(self) -> None:
        """Disable statistics collection (privacy mode)."""
        ...
    
    def enable(self) -> None:
        """Enable statistics collection."""
        ...

@dataclass
class StatsSummary:
    total_button_shows: int
    total_accepts: int
    total_dismissals: int
    total_timeouts: int
    accept_rate: float                    # accepts / (accepts + dismissals + timeouts)
    avg_decision_time_seconds: float      # time from show to action
    total_active_time_hours: float
    most_used_video_app: str
    most_active_hour: int                 # 0-23
    dnd_usage_count: int
```

**Responsibilities**:
- Log detailed events to JSON file (one event per line for efficient append)
- Aggregate statistics into SQLite database daily for fast queries
- Track metrics: button show count, accept/dismiss/timeout counts, decision time, active hours, app usage
- Provide CLI interface via stats.py for viewing summary
- Generate HTML dashboard with charts using minimal JavaScript (Chart.js)
- Support CSV export for external analysis
- Implement privacy mode to disable all tracking
- Auto-cleanup old events to manage disk usage
- Thread-safe logging using queue for async writes

**Storage Schema**:

**events.json** (JSON Lines format):
```json
{"timestamp": 1234567890.123, "event_type": "button_shown", "metadata": {"video_app": "chrome"}}
{"timestamp": 1234567895.456, "event_type": "button_accepted", "metadata": {"decision_time": 5.333}}
```

**stats.db** (SQLite):
```sql
CREATE TABLE daily_stats (
    date TEXT PRIMARY KEY,
    button_shows INTEGER,
    accepts INTEGER,
    dismissals INTEGER,
    timeouts INTEGER,
    total_active_seconds REAL,
    video_app_usage TEXT  -- JSON object: {"chrome": 10, "firefox": 5}
);

CREATE TABLE hourly_patterns (
    hour INTEGER PRIMARY KEY,
    avg_shows REAL,
    avg_accepts REAL
);
```

### Component 6: Enhanced Testing Infrastructure

**Purpose**: Provide comprehensive test coverage for MediaWatcher, UI components, and integration scenarios.

**Interface**:
```python
# Test fixtures and utilities
class MockSMTC:
    """Mock Windows System Media Transport Controls for testing."""
    def create_session(self, app_id: str, status: str) -> MockSession:
        ...
    
    def get_current_session(self) -> MockSession | None:
        ...

class UITestHarness:
    """Test harness for UI component testing."""
    def setup_test_window(self) -> tk.Toplevel:
        ...
    
    def capture_screenshot(self, window: tk.Toplevel) -> Image.Image:
        ...
    
    def compare_images(self, img1: Image.Image, img2: Image.Image, 
                       threshold: float = 0.01) -> bool:
        ...
    
    def simulate_hover(self, window: tk.Toplevel, x: int, y: int) -> None:
        ...
    
    def simulate_click(self, window: tk.Toplevel, x: int, y: int) -> None:
        ...

# Test categories
class TestMediaWatcher:
    """Integration tests for MediaWatcher with mocked SMTC."""
    def test_video_detection_chrome(self) -> None:
        ...
    
    def test_spotify_session_tracking(self) -> None:
        ...
    
    def test_multiple_sessions_handling(self) -> None:
        ...

class TestButtonUI:
    """Visual and interaction tests for ButtonUI."""
    def test_button_rendering(self) -> None:
        ...
    
    def test_hover_effects(self) -> None:
        ...
    
    def test_click_zones(self) -> None:
        ...
    
    def test_animation_smoothness(self) -> None:
        ...

class TestSystemTrayIcon:
    """Tests for system tray integration."""
    def test_icon_creation(self) -> None:
        ...
    
    def test_menu_actions(self) -> None:
        ...
    
    def test_status_updates(self) -> None:
        ...

class TestDoNotDisturb:
    """Tests for Do Not Disturb functionality."""
    def test_timed_expiration(self) -> None:
        ...
    
    def test_session_mode(self) -> None:
        ...
    
    def test_state_persistence(self) -> None:
        ...

class TestStatistics:
    """Tests for statistics collection and aggregation."""
    def test_event_logging(self) -> None:
        ...
    
    def test_aggregation(self) -> None:
        ...
    
    def test_csv_export(self) -> None:
        ...
```

**Responsibilities**:
- Provide mock implementations of SMTC for deterministic testing
- Create test harnesses for UI component validation
- Implement visual regression testing with image comparison
- Test interaction sequences (hover, click, dismiss)
- Validate animation timing and smoothness
- Test thread-safety of cross-thread operations
- Verify state persistence and recovery
- Test configuration validation and error handling
- Use pytest + pytest-mock for mocking framework
- Generate coverage reports to ensure comprehensive testing

## Data Models

### Model 1: Configuration Schema

```python
@dataclass
class AnimationSettings:
    type: str = "fade_slide"              # "none" | "fade" | "slide" | "fade_slide"
    duration_ms: int = 300
    enabled: bool = True

@dataclass
class StatisticsSettings:
    enabled: bool = True
    retention_days: int = 90
    auto_cleanup: bool = True

@dataclass
class UISettings:
    button_position: str = "bottom_left"  # "bottom_left" | "bottom_right" | "top_left" | "top_right"
    animation: AnimationSettings = field(default_factory=AnimationSettings)

@dataclass
class Config:
    # Existing fields
    wait_seconds: float = 1.0
    debounce_seconds: float = 1.0
    button_timeout_seconds: float = 60.0
    poll_seconds: float = 1.0
    video_apps: list[str] = field(default_factory=lambda: ["chrome", "msedge", "firefox"])
    spotify_app: str = "spotify"
    button_text: str = "▶ Reanudar Spotify"
    
    # New fields
    ui: UISettings = field(default_factory=UISettings)
    statistics: StatisticsSettings = field(default_factory=StatisticsSettings)
    system_tray: bool = True
    show_notifications: bool = True
    log_level: str = "INFO"
```

**Validation Rules**:
- `wait_seconds`, `debounce_seconds`, `button_timeout_seconds`, `poll_seconds` must be positive
- `duration_ms` must be between 100 and 2000
- `retention_days` must be at least 1
- `button_position` must be one of the four valid positions
- `log_level` must be valid logging level: DEBUG, INFO, WARNING, ERROR
- `video_apps` must be non-empty list
- `spotify_app` must be non-empty string

### Model 2: Do Not Disturb State

```python
@dataclass
class DoNotDisturbState:
    mode: str                             # "off" | "session" | "timed_15" | "timed_30" | "timed_60" | "until_time"
    enabled_at: float                     # Unix timestamp
    expires_at: float | None              # Unix timestamp or None for session mode
    target_time: str | None               # "HH:MM" format for until_time mode
    
    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary for JSON storage."""
        ...
    
    @staticmethod
    def from_dict(data: dict[str, Any]) -> DoNotDisturbState:
        """Deserialize from dictionary."""
        ...
```

**Storage**: Persisted to `dnd_state.json` on every state change.

### Model 3: Statistics Event

```python
@dataclass
class Event:
    timestamp: float                      # Unix timestamp with millisecond precision
    event_type: str                       # EventType enum value
    metadata: dict[str, Any]              # Flexible metadata storage
    
    def to_json(self) -> str:
        """Serialize to JSON string for logging."""
        ...
    
    @staticmethod
    def from_json(line: str) -> Event:
        """Deserialize from JSON string."""
        ...
```

**Metadata Examples**:
- `button_shown`: `{"video_app": "chrome", "track_info": "Artist — Song"}`
- `button_accepted`: `{"decision_time": 5.333, "track_info": "Artist — Song"}`
- `dnd_enabled`: `{"mode": "timed_30"}`

## Sequence Diagrams

### Sequence 1: System Tray Icon Interaction

```mermaid
sequenceDiagram
    participant User
    participant TrayIcon
    participant DndManager
    participant Controller
    participant UI
    
    User->>TrayIcon: Right-click icon
    TrayIcon->>User: Show context menu
    User->>TrayIcon: Select "Pause for 30 min"
    TrayIcon->>DndManager: enable(TIMED_30)
    DndManager->>DndManager: Save state to disk
    DndManager->>TrayIcon: State updated
    TrayIcon->>TrayIcon: Update icon to "paused"
    TrayIcon->>User: Show notification "Paused for 30 min"
    
    Note over Controller,UI: Button show attempts are suppressed
    
    User->>TrayIcon: Click icon
    TrayIcon->>DndManager: get_state()
    DndManager->>TrayIcon: Return state
    TrayIcon->>User: Show tooltip "Paused (25 min left)"
```

### Sequence 2: Configuration GUI Workflow

```mermaid
sequenceDiagram
    participant User
    participant TrayIcon
    participant ConfigGUI
    participant Config
    participant AnimationMgr
    participant UI
    
    User->>TrayIcon: Select "Open Configuration"
    TrayIcon->>ConfigGUI: show()
    ConfigGUI->>Config: Load current config
    Config->>ConfigGUI: Return config data
    ConfigGUI->>User: Display configuration window
    
    User->>ConfigGUI: Change animation type to "fade"
    User->>ConfigGUI: Click "Apply" (preview)
    ConfigGUI->>AnimationMgr: update_config(fade)
    ConfigGUI->>UI: Trigger test animation
    UI->>User: Show preview animation
    
    User->>ConfigGUI: Click "Save"
    ConfigGUI->>ConfigGUI: Validate all fields
    ConfigGUI->>Config: Write to config.json
    ConfigGUI->>AnimationMgr: Apply new settings
    ConfigGUI->>User: Show success message
    ConfigGUI->>ConfigGUI: Close window
```

### Sequence 3: Statistics Collection

```mermaid
sequenceDiagram
    participant Controller
    participant UI
    participant StatsMgr
    participant EventLog
    participant Database
    
    Controller->>UI: show_button()
    UI->>StatsMgr: log_event(BUTTON_SHOWN)
    StatsMgr->>EventLog: Append event to events.json
    
    Note over UI: User interacts with button
    
    UI->>Controller: button_clicked()
    Controller->>StatsMgr: log_event(BUTTON_ACCEPTED)
    StatsMgr->>EventLog: Append event to events.json
    
    Note over StatsMgr: Daily aggregation (background task)
    
    StatsMgr->>EventLog: Read events from last 24h
    StatsMgr->>Database: Aggregate and store in stats.db
    StatsMgr->>EventLog: Mark events as processed
```

### Sequence 4: Animation Flow

```mermaid
sequenceDiagram
    participant Controller
    participant UI
    participant AnimationMgr
    participant TkWindow
    
    Controller->>UI: show_button()
    UI->>TkWindow: Create window at off-screen position
    UI->>AnimationMgr: animate_show(window, final_x, final_y)
    
    loop Every 16ms (60 FPS)
        AnimationMgr->>AnimationMgr: Calculate interpolated position/opacity
        AnimationMgr->>TkWindow: Update geometry and attributes
        TkWindow->>User: Render frame
    end
    
    AnimationMgr->>UI: on_complete callback
    UI->>UI: Animation finished, window fully visible
    
    Note over User: Later... timeout or dismissal
    
    Controller->>UI: hide_button()
    UI->>AnimationMgr: animate_hide(window)
    
    loop Every 16ms (60 FPS)
        AnimationMgr->>AnimationMgr: Calculate interpolated position/opacity
        AnimationMgr->>TkWindow: Update geometry and attributes
        TkWindow->>User: Render frame
    end
    
    AnimationMgr->>UI: on_complete callback
    UI->>TkWindow: Destroy window
```

## Error Handling

### Error Scenario 1: System Tray Icon Creation Failure

**Condition**: pystray fails to create system tray icon (rare, but possible on some systems)
**Response**: Log error, show message box to user, continue without system tray functionality
**Recovery**: Application remains functional without tray icon; user can still use floating button and keyboard shortcuts

### Error Scenario 2: Configuration File Corruption

**Condition**: config.json contains invalid JSON or invalid values
**Response**: Log detailed error with line number, load default configuration, notify user via message box
**Recovery**: Create backup of corrupted file as config.json.bak, write fresh config.json with defaults

### Error Scenario 3: Statistics Database Locked

**Condition**: SQLite database file is locked by another process or corrupted
**Response**: Log warning, fall back to JSON-only logging (no aggregation)
**Recovery**: Attempt to repair database on next startup, or recreate if repair fails

### Error Scenario 4: Animation Thread Deadlock

**Condition**: Tkinter thread becomes unresponsive during animation
**Response**: Detect timeout (no frame updates for 1 second), cancel animation, log error
**Recovery**: Fall back to instant show/hide without animation, continue operation

### Error Scenario 5: Do Not Disturb State Persistence Failure

**Condition**: Cannot write dnd_state.json due to permissions or disk full
**Response**: Log error, continue with in-memory state only
**Recovery**: DND mode still functions for current session but won't persist across restart

### Error Scenario 6: Statistics Export Failure

**Condition**: Cannot write CSV or HTML dashboard due to permissions or disk space
**Response**: Show error dialog with specific reason, suggest alternative location
**Recovery**: Allow user to retry with different path or different format

## Testing Strategy

### Unit Testing Approach

**Focus Areas**:
- Configuration loading and validation with various valid and invalid inputs
- DoNotDisturb state management and expiration logic
- Statistics event serialization and aggregation algorithms
- Animation interpolation and easing functions
- Controller integration with new components (mocked dependencies)

**Key Test Cases**:
- Config parsing with missing optional fields uses defaults
- Config validation rejects out-of-range values
- DND expiration correctly handles clock changes and system sleep
- Statistics aggregation produces correct counts and averages
- Animation frames are generated at correct timestamps
- Thread-safe operations don't cause race conditions

### Property-Based Testing Approach

**Property Test Library**: hypothesis (Python)

**Properties to Test**:
1. **Configuration Round-Trip**: For any valid Config object, serializing to JSON and deserializing produces equivalent Config
2. **DND Time Calculations**: For any valid duration, expiration time is always `enabled_at + duration`
3. **Statistics Aggregation Idempotence**: Aggregating the same events multiple times produces identical results
4. **Animation Interpolation Bounds**: For any timestamp in animation range, interpolated values are always within [0, 1]
5. **Event Log Integrity**: For any sequence of events, JSON serialization and deserialization preserves all fields

### Integration Testing Approach

**Integration Points**:
- MediaWatcher with mocked SMTC sessions (simulated session creation, status changes, app ID variations)
- ButtonUI with real Tkinter widgets (rendering, event handling, hover states)
- SystemTrayIcon menu actions triggering controller state changes
- ConfigGUI applying changes to live application state
- Statistics collection across multiple components generating events

**Visual Regression Testing**:
- Capture screenshots of ButtonUI in various states (normal, hover main, hover close, with track info)
- Compare pixel-by-pixel with reference images (allow 1% difference for antialiasing)
- Test across different DPI settings (96, 120, 144)
- Validate animation frames at key points (0%, 50%, 100%)

**Test Coverage Goals**:
- Core logic (Controller, DoNotDisturb, Statistics): 95%+
- UI components (ButtonUI, ConfigGUI, SystemTrayIcon): 85%+
- Integration tests: All critical user flows covered

### Mock Strategies

**SMTC Mocking**:
```python
class MockMediaSession:
    def __init__(self, app_id: str, status: str):
        self.source_app_user_model_id = app_id
        self.playback_info = MockPlaybackInfo(status)

class MockSMTCManager:
    def __init__(self):
        self.sessions = []
        self.current_session_changed_callbacks = []
    
    def get_sessions(self):
        return self.sessions
    
    def add_session_changed_callback(self, callback):
        self.current_session_changed_callbacks.append(callback)
```

**UI Testing Utilities**:
```python
def wait_for_window_visible(window: tk.Toplevel, timeout: float = 1.0) -> bool:
    """Wait for window to become visible with timeout."""
    start = time.time()
    while time.time() - start < timeout:
        window.update()
        if window.winfo_viewable():
            return True
        time.sleep(0.016)  # ~60 FPS
    return False
```

## Performance Considerations

**Threading Model**:
- Main thread: asyncio event loop for Controller and MediaWatcher
- Tkinter thread: ButtonUI and ConfigGUI
- pystray thread: SystemTrayIcon
- Background thread: Statistics aggregation (runs daily, low priority)

**Resource Usage**:
- System tray icon: Minimal CPU (<0.1%), ~5MB memory
- Statistics database: Grows ~1MB per month with typical usage, auto-cleanup after 90 days
- Animation: 60 FPS for 300ms = 18 frames, minimal CPU impact
- Configuration GUI: Only loaded when opened, destroyed when closed

**Optimization Strategies**:
- Lazy loading: ConfigGUI and statistics dashboard only created when needed
- Batch statistics writes: Queue events and write in batches every 5 seconds
- Efficient animation: Use Tkinter's after() scheduler instead of busy-wait loop
- Icon caching: System tray icons generated once and reused

**Scalability**:
- Event log pruning prevents unbounded growth
- SQLite database remains fast with proper indexing
- Animation performance independent of system tray or statistics features

## Security Considerations

**Data Privacy**:
- Statistics collection is opt-in and can be fully disabled
- Event logs stored locally, never transmitted externally
- No collection of sensitive data (passwords, tokens, personal info)
- Track metadata limited to: video app names, decision times, timestamps

**File System Safety**:
- Configuration files validated before writing
- Atomic writes using temporary file + rename to prevent corruption
- Proper error handling for permission denied and disk full scenarios
- No execution of user-provided code or scripts

**Thread Safety**:
- All cross-thread operations use thread-safe queues
- Configuration updates coordinated via locks
- Statistics logging uses thread-safe queue for async writes
- UI updates only performed on UI thread via queue

**Input Validation**:
- Configuration GUI validates all numeric inputs before accepting
- File paths sanitized to prevent directory traversal
- Time inputs validated against reasonable ranges (0-24 hours)
- App ID lists sanitized to prevent injection attacks

## Dependencies

**Existing Dependencies**:
- Python 3.12+
- winrt (Windows Runtime access for SMTC)
- Pillow (PIL) (Image manipulation for UI)
- pytest (Testing framework)
- tkinter (Built-in, UI framework)

**New Dependencies**:
- pystray==0.19.5 (System tray icon support)
- pytest-mock==3.12.0 (Enhanced mocking for tests)
- hypothesis==6.98.0 (Property-based testing)

**Optional Dependencies** (for statistics dashboard):
- None required (HTML dashboard uses CDN-hosted Chart.js)

**Dependency Justification**:
- pystray: Most actively maintained and feature-complete system tray library for Python, supports icon updates and notifications
- pytest-mock: Simplifies mock creation and assertion in tests
- hypothesis: Industry-standard property-based testing for Python, excellent for testing edge cases

**Version Pinning Strategy**:
- Pin exact versions for reproducible builds
- Use requirements.txt for production dependencies
- Use requirements-dev.txt for testing dependencies

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system—essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Configuration Round-Trip Preservation

For any valid Config object, serializing to JSON and then deserializing produces a Config object that is equivalent to the original.

**Validates: Requirements 9.1, 9.2, 25.1, 25.2**

### Property 2: Do Not Disturb Time Consistency

For any Do Not Disturb mode with a timed duration, the expiration timestamp always equals the enabled timestamp plus the duration in seconds.

**Validates: Requirements 3.4, 3.5, 3.7**

### Property 3: Statistics Event Ordering

For any sequence of events logged to the statistics system, the events in storage always appear in non-decreasing timestamp order.

**Validates: Requirements 10.1, 10.3**

### Property 4: Animation Interpolation Bounds

For any animation with duration D and any timestamp T where 0 ≤ T ≤ D, the interpolated opacity and position values are always within valid ranges (opacity: 0.0-1.0, position: within screen bounds).

**Validates: Requirements 5.3, 5.4, 5.5, 5.6, 6.2, 6.3, 6.4**

### Property 5: System Tray State Consistency

For any system state change that updates the tray icon, the icon's visual state always matches the logical application state (active/paused/error) within one event loop iteration.

**Validates: Requirements 1.2, 1.3, 1.4, 2.2**

### Property 6: Configuration Validation Completeness

For any configuration input, if validation succeeds, then all fields satisfy their validation rules, and if validation fails, at least one field violates its validation rule.

**Validates: Requirements 8.1, 8.2, 8.5, 8.6, 8.7, 8.8**

### Property 7: DND State Persistence

For any Do Not Disturb state that is persisted to disk, loading the state from disk produces an equivalent DoNotDisturbState object.

**Validates: Requirements 4.1, 4.2, 4.3, 4.4**

### Property 8: Statistics Aggregation Idempotence

For any set of events, aggregating them once or multiple times produces identical statistics summary values.

**Validates: Requirements 13.2, 29.1, 29.2, 29.3, 29.4, 29.5, 29.6, 29.7**

### Property 9: Thread-Safe Queue Operations

For any event logged from any thread, the event eventually appears in the statistics log file without data corruption or loss.

**Validates: Requirements 17.1, 17.2, 17.3, 17.4, 17.5**

### Property 10: Animation Cancellation Safety

For any animation in progress, if a new animation is requested before completion, the window state is valid (not partially transparent or partially off-screen) after the cancellation.

**Validates: Requirements 6.5**
