# Implementation Plan: Enhanced Features Pack

## Overview

This implementation plan breaks down the Enhanced Features Pack into discrete, incremental tasks that build on each other. The plan follows a bottom-up approach: starting with core data structures and utilities, then building individual feature components, and finally integrating everything together. Each task references specific requirements and includes both implementation and testing sub-tasks.

The implementation uses Python with type hints throughout, maintaining consistency with the existing Spotify Coordinator codebase. Testing uses pytest with hypothesis for property-based tests, pytest-mock for mocking, and Pillow for visual regression testing.

## Tasks

- [x] 1. Set up enhanced project structure and dependencies
  - Create new Python modules for each major component
  - Add required dependencies to requirements.txt: pystray, pillow, hypothesis, pytest-mock
  - Create directory structure for test files
  - Set up logging configuration for new components
  - _Requirements: 25.3, 25.4_

- [x] 2. Implement core data models and configuration schema
  - [x] 2.1 Extend Config dataclass with new fields
    - Add AnimationSettings, StatisticsSettings, UISettings dataclasses
    - Add ui, statistics, system_tray, show_notifications, log_level fields to Config
    - Implement default values using field(default_factory=...)
    - Add to_dict() and from_dict() methods for JSON serialization
    - _Requirements: 26.1, 26.2, 26.3, 26.4, 26.5, 26.6_
  
  - [x]* 2.2 Write property test for configuration round-trip
    - **Property 1: Configuration Round-Trip**
    - For any valid Config object, serializing to JSON and deserializing produces equivalent Config
    - **Validates: Requirements 26.1, 26.2, 26.3, 26.4, 26.5, 26.6**
  
  - [x] 2.3 Implement DoNotDisturbState dataclass
    - Create DoNotDisturbMode enum with OFF, SESSION, TIMED_15, TIMED_30, TIMED_60, UNTIL_TIME
    - Create DoNotDisturbState dataclass with mode, enabled_at, expires_at, target_time fields
    - Implement to_dict() and from_dict() methods
    - _Requirements: 3.1, 3.2, 3.3_
  
  - [x]* 2.4 Write property test for DND time calculations
    - **Property 2: DND Time Calculations**
    - For any valid duration, expiration time is always enabled_at + duration
    - **Validates: Requirements 3.4, 3.5**

- [x] 3. Implement DoNotDisturbManager component
  - [x] 3.1 Create DoNotDisturbManager class with state management
    - Implement __init__ with state_file parameter
    - Implement enable() method to activate DND mode with mode, timestamp, and optional target_time
    - Implement disable() method to deactivate DND mode
    - Implement is_active() method to check current state with expiration logic
    - Implement get_state() method to return current state for display
    - _Requirements: 2.1, 2.3, 3.4, 3.5, 3.6, 3.7_
  
  - [x] 3.2 Implement state persistence for DoNotDisturbManager
    - Implement save_state() method to write state to JSON file
    - Implement load_state() method to read state from JSON file
    - Add error handling for file I/O failures (log error, continue with in-memory state)
    - Use atomic writes (temp file + rename) to prevent corruption
    - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.5_
  
  - [x] 3.3 Add on_video_stopped() method for Session mode handling
    - Implement logic to disable DND when video session ends (Session mode only)
    - _Requirements: 3.6_
  
  - [x]* 3.4 Write unit tests for DoNotDisturbManager
    - Test timed expiration with various durations
    - Test session mode activation and deactivation
    - Test state persistence and recovery
    - Test Until Time mode with various clock times
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 3.7, 4.1, 4.2, 4.3, 4.4_

- [x] 4. Implement AnimationManager component
  - [x] 4.1 Create AnimationManager class with animation types
    - Create AnimationType enum with NONE, FADE, SLIDE, FADE_SLIDE
    - Create AnimationConfig dataclass with type, duration_ms, enabled fields
    - Implement __init__ with AnimationConfig parameter
    - Implement update_config() method for live configuration updates
    - _Requirements: 5.1, 5.2_
  
  - [x] 4.2 Implement fade animation logic
    - Implement animate_show() with opacity interpolation from 0.0 to 1.0
    - Implement animate_hide() with opacity interpolation from 1.0 to 0.0
    - Use window.attributes('-alpha', value) for opacity control
    - _Requirements: 5.3, 5.4_
  
  - [x] 4.3 Implement slide animation logic
    - Implement position interpolation from off-screen to final position (show)
    - Implement position interpolation from final position to off-screen (hide)
    - Use window.geometry() for position updates
    - _Requirements: 5.5, 5.6_
  
  - [x] 4.4 Implement combined fade_slide animation
    - Apply both fade and slide transformations simultaneously
    - _Requirements: 5.7_
  
  - [x] 4.5 Implement timing and easing functions
    - Use time-based interpolation with time.time() for consistent speed
    - Implement ease-out function: t => 1 - (1 - t)^2
    - Target 60 FPS with 16ms frame intervals using window.after()
    - Cancel in-progress animation if new animation requested
    - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5_
  
  - [x]* 4.6 Write property test for animation interpolation bounds
    - **Property 3: Animation Interpolation Bounds**
    - For any timestamp in animation range, interpolated values are always within [0, 1]
    - **Validates: Requirements 6.1, 6.2, 6.4**
  
  - [x]* 4.7 Write unit tests for AnimationManager
    - Test animation timing accuracy (within ±50ms of configured duration)
    - Test animation cancellation when new animation requested
    - Test ease-out function produces correct values
    - Test frame generation at 60 FPS intervals
    - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5_

- [x] 5. Implement StatisticsManager component
  - [x] 5.1 Create EventType enum and Event dataclass
    - Create EventType enum with all event types: button_shown, button_accepted, button_dismissed, button_timeout, spotify_paused, spotify_resumed, video_started, video_paused, dnd_enabled, dnd_disabled
    - Create Event dataclass with timestamp, event_type, metadata fields
    - Implement to_json() and from_json() methods for JSON Lines format
    - _Requirements: 10.2, 10.3_
  
  - [x] 5.2 Implement StatisticsManager with event logging
    - Implement __init__ with events_file, db_file, enabled parameters
    - Implement log_event() method with thread-safe queue for async writes
    - Implement batch writing every 5 seconds for efficiency
    - Add enable() and disable() methods to control collection
    - _Requirements: 10.1, 10.2, 10.3, 10.4, 10.5, 10.6, 10.7, 11.1, 11.2, 11.3_
  
  - [x] 5.3 Implement SQLite database schema and aggregation
    - Create daily_stats table with date, button_shows, accepts, dismissals, timeouts, total_active_seconds, video_app_usage columns
    - Create hourly_patterns table with hour, avg_shows, avg_accepts columns
    - Implement daily aggregation logic (runs as background task)
    - Implement cleanup of events older than retention_days
    - _Requirements: 12.1, 12.2, 12.3, 12.4, 12.5_
  
  - [x] 5.4 Implement statistics summary and export
    - Create StatsSummary dataclass with all metrics
    - Implement get_summary() method to query aggregated data
    - Implement export_csv() method for CSV export
    - Implement generate_html_dashboard() method with Chart.js visualizations
    - _Requirements: 13.1, 13.2, 13.3, 13.4, 13.5, 29.1, 29.2, 29.3, 29.4, 29.5, 29.6, 29.7_
  
  - [x]* 5.5 Write property test for statistics aggregation idempotence
    - **Property 4: Statistics Aggregation Idempotence**
    - Aggregating the same events multiple times produces identical results
    - **Validates: Requirements 12.1, 12.4**
  
  - [x]* 5.6 Write property test for event log integrity
    - **Property 5: Event Log Integrity**
    - For any sequence of events, JSON serialization and deserialization preserves all fields
    - **Validates: Requirements 10.1, 10.2, 10.3**
  
  - [x]* 5.7 Write unit tests for StatisticsManager
    - Test event logging with various event types and metadata
    - Test batch writing and queue processing
    - Test aggregation calculations (accept rate, avg decision time, etc.)
    - Test CSV and HTML export
    - Test privacy mode (disable/enable statistics)
    - Test database fallback when locked or corrupted
    - _Requirements: 10.1, 10.2, 10.3, 10.4, 10.5, 10.6, 10.7, 11.1, 11.2, 11.3, 12.1, 12.2, 12.3, 12.4, 12.5, 13.1, 13.2, 13.3, 13.4, 20.1, 20.2, 20.3, 20.4_

- [x] 6. Checkpoint - Core components complete
  - Ensure all core data models and managers pass tests
  - Verify configuration extension works with backward compatibility
  - Verify state persistence works correctly
  - Ask the user if questions arise

- [x] 7. Implement SystemTrayIcon component
  - [x] 7.1 Create SystemTrayIcon class with pystray integration
    - Implement __init__ with controller, config, on_config, on_stats callback parameters
    - Create icon images for three states: active (green), paused (yellow), error (red)
    - Implement start() method to run pystray in background thread
    - Implement stop() method to cleanup and terminate thread
    - _Requirements: 1.1, 1.2, 1.3, 1.4_
  
  - [x] 7.2 Implement tray icon context menu
    - Create menu with items: Toggle Monitoring, Show Status, Open Configuration, View Statistics, Exit
    - Implement menu action handlers for each item
    - Integrate with DoNotDisturbManager for Toggle Monitoring
    - Call on_config callback for Open Configuration
    - Call on_stats callback for View Statistics
    - _Requirements: 1.5, 27.1, 27.2, 27.3, 27.4, 27.5_
  
  - [x] 7.3 Implement status updates and notifications
    - Implement update_status() method to change icon based on TrayStatus enum
    - Make update_status() thread-safe (can be called from any thread)
    - Implement show_notification() method for system notifications
    - Make show_notification() thread-safe
    - _Requirements: 1.2, 1.3, 1.4, 1.7, 2.4, 17.2_
  
  - [x] 7.4 Implement icon hover tooltip with DND state
    - Display current status on hover
    - Show remaining time for timed DND modes
    - Show "Paused until video ends" for session mode
    - Show "Paused until HH:MM" for until time mode
    - Show "Active" when DND is off
    - _Requirements: 1.6, 30.1, 30.2, 30.3, 30.4, 30.5_
  
  - [x] 7.5 Implement graceful cleanup on application exit
    - Remove icon from system tray on stop()
    - Join background thread properly
    - _Requirements: 1.8_
  
  - [x]* 7.6 Write unit tests for SystemTrayIcon
    - Test icon creation and state transitions
    - Test menu action callbacks
    - Test notification display
    - Test thread-safe status updates
    - Test graceful cleanup
    - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.7, 1.8, 17.2_

- [x] 8. Implement ConfigGUI component
  - [x] 8.1 Create ConfigGUI class with tabbed interface
    - Implement __init__ with config_path parameter
    - Create ttk-based window with Notebook widget for tabs
    - Create six tabs: General, Timing, Applications, UI/Animations, Advanced, Statistics
    - Load current configuration values into fields on initialization
    - _Requirements: 7.1, 7.2_
  
  - [x] 8.2 Implement General tab with basic settings
    - Add Spinbox for wait_seconds, debounce_seconds, button_timeout_seconds
    - Add Entry for button_text
    - Bind fields to config values
    - _Requirements: 7.3_
  
  - [x] 8.3 Implement Timing tab
    - Add Spinbox for poll_seconds
    - Add Spinbox for animation duration_ms
    - _Requirements: 7.3_
  
  - [x] 8.4 Implement Applications tab
    - Add Listbox for video_apps with Add/Remove buttons
    - Add Entry for spotify_app
    - Implement add/remove functionality for app list
    - _Requirements: 7.3_
  
  - [x] 8.5 Implement UI/Animations tab
    - Add Combobox for animation type selection (none, fade, slide, fade_slide)
    - Add Spinbox for animation duration
    - Add Combobox for button position (bottom_left, bottom_right, top_left, top_right)
    - Add Checkbutton to enable/disable animations
    - Add Preview button to test animations
    - _Requirements: 7.3, 28.1, 28.2, 28.3, 28.4, 28.5_
  
  - [x] 8.6 Implement Advanced tab
    - Add Combobox for log_level (DEBUG, INFO, WARNING, ERROR)
    - Add Checkbutton for system_tray
    - Add Checkbutton for show_notifications
    - _Requirements: 7.3_
  
  - [x] 8.7 Implement Statistics tab
    - Add Checkbutton to enable/disable statistics
    - Add Spinbox for retention_days
    - Add button to view statistics summary
    - Add button to export CSV
    - Add button to generate HTML dashboard
    - Add button to clear old events
    - _Requirements: 7.3_
  
  - [x] 8.8 Implement validation logic
    - Validate positive values for wait_seconds, debounce_seconds, button_timeout_seconds, poll_seconds
    - Validate animation duration_ms between 100 and 2000
    - Validate retention_days at least 1
    - Validate button_position is one of four valid positions
    - Display validation errors with clear messaging
    - Highlight invalid fields
    - _Requirements: 8.1, 8.2, 8.5, 8.6, 8.7, 8.8_
  
  - [x] 8.9 Implement Save, Cancel, Apply, Restore Defaults buttons
    - Save button: validate, write to config.json, close window
    - Cancel button: close without saving
    - Apply button: validate, apply to running application without closing
    - Restore Defaults button: reset all fields to default values
    - Use atomic writes for config.json (temp file + rename)
    - _Requirements: 7.4, 7.5, 7.6, 8.3, 8.4, 9.1, 9.2, 9.3, 9.4, 9.5_
  
  - [x]* 8.10 Write unit tests for ConfigGUI
    - Test field initialization with current config
    - Test validation logic for all fields
    - Test Save with valid and invalid values
    - Test Apply without closing
    - Test Restore Defaults
    - Test animation preview triggering
    - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 8.1, 8.2, 8.3, 8.4, 8.5, 8.6, 8.7, 8.8, 9.1, 9.2, 9.5_

- [x] 9. Integrate DoNotDisturbManager with existing components
  - [x] 9.1 Modify Controller to check DND state before showing button
    - Import DoNotDisturbManager
    - Create DoNotDisturbManager instance in __init__
    - Check is_active() before calling UI.show_button()
    - Suppress button display when DND is active
    - _Requirements: 2.1, 2.2_
  
  - [-] 9.2 Modify ButtonUI to display DND indicator
    - **No aplica**: con DND activo el botón nunca se muestra (2.1), así que no hay
      botón donde poner el indicador; el estado se ve en la bandeja (fase 5).
    - Add visual indicator (badge or color shift) when DND is active
    - Query DND state when rendering button
    - _Requirements: 2.5_
  
  - [x] 9.3 Add DND menu to ButtonUI right-click context
    - Add right-click handler to button
    - Create popup menu with DND options: Session, 15 min, 30 min, 60 min, Until Time, Disable
    - Call DndManager.enable() with selected mode
    - _Requirements: 2.1, 3.1, 3.2, 3.3_
  
  - [x]* 9.4 Write integration tests for DND integration
    - Test button suppression when DND is active
    - Test DND visual indicator on button
    - Test right-click menu activation
    - _Requirements: 2.1, 2.2, 2.5_

- [x] 10. Integrate AnimationManager with ButtonUI
  - [x] 10.1 Modify ButtonUI to use AnimationManager for show/hide
    - Import AnimationManager
    - Create AnimationManager instance with config
    - Replace instant show/hide with animate_show() and animate_hide()
    - Handle animation completion callbacks
    - _Requirements: 5.1, 5.2, 5.3, 5.4, 5.5, 5.6, 5.7_
  
  - [x] 10.2 Update ButtonUI to support configurable positioning
    - Calculate final position based on config.ui.button_position
    - Support bottom_left, bottom_right, top_left, top_right positions
    - Adjust off-screen starting position based on target position
    - _Requirements: 8.8_
  
  - [x]* 10.3 Write integration tests for animated button show/hide
    - Test animation timing accuracy
    - Test different animation types
    - Test position calculations for all four positions
    - Test cancellation of in-progress animation
    - _Requirements: 5.1, 5.2, 5.3, 5.4, 5.5, 5.6, 5.7, 6.1, 6.2, 6.3, 6.4, 6.5_

- [x] 11. Integrate StatisticsManager with all components
  - [x] 11.1 Modify Controller to log statistics events
    - Import StatisticsManager
    - Create StatisticsManager instance in __init__
    - Log button_shown event when showing button
    - Log button_accepted event when button clicked
    - Log button_dismissed event when button dismissed
    - Log button_timeout event when button times out
    - Log spotify_paused and spotify_resumed events
    - _Requirements: 10.4, 10.5, 10.6, 11.4, 11.5_
  
  - [x] 11.2 Modify MediaWatcher to log video events
    - Log video_started event when video session detected
    - Log video_paused event when video session pauses
    - Include video app name in metadata
    - _Requirements: 10.4, 11.5_
  
  - [x] 11.3 Modify DoNotDisturbManager to log DND events
    - Log dnd_enabled event when DND is activated
    - Log dnd_disabled event when DND is deactivated
    - Include mode in metadata
    - _Requirements: 10.6_
  
  - [x]* 11.4 Write integration tests for statistics collection
    - Test event logging from Controller
    - Test event logging from MediaWatcher
    - Test event logging from DoNotDisturbManager
    - Verify metadata is correct for each event type
    - _Requirements: 10.1, 10.2, 10.3, 10.4, 10.5, 10.6_

- [x] 12. Checkpoint - Integration phase complete
  - Verify all components work together correctly
  - Test DND suppresses button display
  - Test animations work with new positioning
  - Test statistics are collected from all sources
  - Ask the user if questions arise

- [x] 13. Wire SystemTrayIcon into main application
  - [x] 13.1 Modify main.py to create and start SystemTrayIcon
    - Import SystemTrayIcon
    - Create SystemTrayIcon instance with controller, config, callbacks
    - Call start() to initialize tray icon
    - Pass on_config callback to open ConfigGUI
    - Pass on_stats callback to show statistics summary
    - Handle system tray creation failure gracefully
    - _Requirements: 1.1, 18.1, 18.2, 18.3_
  
  - [x] 13.2 Implement graceful shutdown with tray icon cleanup
    - Call SystemTrayIcon.stop() in shutdown handler
    - Ensure proper thread cleanup
    - _Requirements: 1.8_
  
  - [x] 13.3 Update Controller to send status updates to tray icon
    - Update tray icon when monitoring state changes
    - Update tray icon when errors occur (Spotify connection lost)
    - Send notifications for important events
    - _Requirements: 1.2, 1.3, 1.4, 1.7_

- [x] 14. Implement ConfigGUI integration with main application
  - [x] 14.1 Create show_config_gui() function in main.py
    - Create ConfigGUI instance on first call
    - Show existing instance on subsequent calls
    - Run in Tkinter thread (same as ButtonUI)
    - _Requirements: 27.3_
  
  - [x] 14.2 Implement configuration hot-reload
    - Watch config.json for changes using file modification time
    - Reload configuration when file changes
    - Apply changes to running components (AnimationManager, StatisticsManager, etc.)
    - _Requirements: 8.3, 8.4_
  
  - [x] 14.4 Atajo de teclado global para abrir la configuración (pedido por el usuario, 28/10/2026)
    - Atajo de todo el sistema (también con el foco en el navegador), registrado con RegisterHotKey
    - Si el atajo ya está ocupado: avisar en el log y seguir sin él
    - _Requirements: diseño, ConfigGUI «Support keyboard shortcut (Ctrl+,)»_

  - [x]* 14.3 Write integration tests for configuration GUI
    - Verificado con scripts de humo sobre la app real (Ctrl+Alt+S abre la ventana,
      editar config.json recarga y registra atajos nuevos, Salir cierra todo); no
      están en pytest porque pulsan teclas reales y abren ventanas.
    - Test opening ConfigGUI from tray menu
    - Test applying configuration changes
    - Test hot-reload when config.json changes
    - _Requirements: 7.1, 7.2, 8.3, 8.4, 27.3_

- [x] 15. Implement statistics viewing and export interfaces
  - [x] 15.1 Create show_statistics() function in main.py
    - Call StatisticsManager.get_summary()
    - Display summary in a simple Tkinter dialog or message box
    - Show metrics: total shows, accepts, dismissals, timeouts, accept rate, avg decision time, active time, most used app, most active hour, DND usage
    - _Requirements: 13.1, 13.2, 27.4, 29.1, 29.2, 29.3, 29.4, 29.5, 29.6, 29.7_
  
  - [x] 15.2 Add CSV export menu option in ConfigGUI Statistics tab
    - Open file dialog for save location
    - Call StatisticsManager.export_csv()
    - Handle export errors (permissions, disk full)
    - _Requirements: 13.3, 13.5_
  
  - [x] 15.3 Add HTML dashboard generation in ConfigGUI Statistics tab
    - Open file dialog for save location
    - Call StatisticsManager.generate_html_dashboard()
    - Open generated HTML in default browser
    - Handle export errors
    - _Requirements: 13.4, 13.5_

- [x] 16. Implement error handling and recovery
  - [x] 16.1 Add error handling for system tray failures
    - Catch pystray creation exceptions
    - Log error with details
    - Display message box to user
    - Continue without tray functionality
    - _Requirements: 18.1, 18.2, 18.3_
  
  - [x] 16.2 Add error handling for config file corruption
    - Catch JSON parsing exceptions
    - Log error with line number
    - Create backup as config.json.bak
    - Load default configuration
    - Notify user via message box
    - Write fresh config.json
    - _Requirements: 19.1, 19.2, 19.3, 19.4, 19.5_
  
  - [x] 16.3 Add error handling for statistics database issues
    - Catch SQLite lock and corruption exceptions
    - Log warnings for database issues
    - Fall back to JSON-only logging
    - Attempt database repair on startup
    - Recreate database if repair fails
    - Nota: stats.db se deriva de events.json, así que "reparar" = apartarla como
      .corrupt y recrearla; no se pierde nada.
    - _Requirements: 20.1, 20.2, 20.3, 20.4_
  
  - [x] 16.4 Add error handling for animation thread issues
    - Detect animation timeout (no frames for 1 second)
    - Cancel stuck animation
    - Log error
    - Fall back to instant show/hide
    - _Requirements: 21.1, 21.2, 21.3, 21.4_
  
  - [x]* 16.5 Write unit tests for error handling
    - Test system tray creation failure
    - Test config corruption recovery
    - Test database fallback
    - Test animation timeout detection
    - _Requirements: 18.1, 18.2, 18.3, 19.1, 19.2, 19.3, 19.4, 19.5, 20.1, 20.2, 20.3, 20.4, 21.1, 21.2, 21.3, 21.4_

- [x] 17. Checkpoint - Error handling complete
  - Test all error scenarios
  - Verify graceful degradation
  - Verify user is informed of errors appropriately
  - Ask the user if questions arise

- [x] 18. Implement comprehensive testing infrastructure
  - [x] 18.1 Create MockSMTC class for testing MediaWatcher
    - Implement mock session creation
    - Implement session changed callbacks
    - Allow programmatic session changes in tests
    - _Requirements: 14.1, 14.2, 14.3, 14.4_
  
  - [x] 18.2 Create UITestHarness class for UI testing
    - Implement screenshot capture using Pillow
    - Implement image comparison with configurable threshold
    - Implement hover event simulation
    - Implement click event simulation
    - _Requirements: 15.1, 15.2, 15.3, 15.4, 15.5_
  
  - [x] 18.3 Write MediaWatcher integration tests
    - Test video detection for chrome, msedge, firefox
    - Test Spotify session tracking
    - Test multiple session handling
    - Use MockSMTC for deterministic testing
    - _Requirements: 14.5_
  
  - [x] 18.4 Write ButtonUI visual regression tests
    - Capture screenshots in normal, hover main, hover close states
    - Compare with reference images (allow 1% difference)
    - Test across different DPI settings (96, 120, 144 if possible)
    - Nota: 96/120/144 sobre `_render` (PIL puro); en pantalla solo al DPI del equipo
      (cambiar el DPI de Windows exige cerrar sesión).
    - Validate animation frames at 0%, 50%, 100%
    - _Requirements: 15.6_
  
  - [x] 18.5 Verify property-based tests are in place
    - Ensure hypothesis is configured correctly
    - Verify Property 1: Configuration round-trip
    - Verify Property 2: DND time calculations
    - Verify Property 3: Animation interpolation bounds
    - Verify Property 4: Statistics aggregation idempotence
    - Verify Property 5: Event log integrity
    - Nota: con la numeración de design.md, P5 (bandeja = estado lógico) se añadió en
      test_system_tray.py; P9 (colas entre hilos) va con la tarea 19.
    - _Requirements: 16.1, 16.2, 16.3, 16.4, 16.5, 16.6_
  
  - [x]* 18.6 Achieve target test coverage
    - Run pytest with coverage plugin
    - Verify core logic (Controller, DoNotDisturb, Statistics) has 95%+ coverage
    - Verify UI components (ButtonUI, ConfigGUI, SystemTrayIcon) have 85%+ coverage
    - Verify all critical user flows are covered by integration tests
    - Generate coverage report
    - Resultado (código de la app, sin tests): 87 % total; controller 98 %, dnd 100 %,
      estadísticas 99 %, ui 89 %, config_gui 93 %, bandeja 92 %.
      main.py 21 % (pegamento con Tk/winrt/pystray reales; tarea 23).

- [x] 19. Implement thread safety measures
  - [x] 19.1 Ensure StatisticsManager uses thread-safe queue
    - Use queue.Queue for event logging
    - Process queue in background thread
    - Make log_event() callable from any thread
    - _Requirements: 17.1_
  
  - [x] 19.2 Ensure SystemTrayIcon updates are thread-safe
    - Use locks or queues for status updates from other threads
    - Ensure pystray methods are called from pystray thread only
    - Hecho: cola + WM_USER+50 a la ventana de pystray; con el menú abierto no se
      reconstruye (antes update_menu() desde el hilo de refresco destruía el visible).
    - _Requirements: 17.2_
  
  - [x] 19.3 Ensure ConfigGUI updates are coordinated
    - Use locks for configuration updates
    - Ensure Tkinter methods are called from Tkinter thread only
    - _Requirements: 17.3_
  
  - [x] 19.4 Ensure AnimationManager updates are on UI thread
    - Use window.after() to schedule updates on Tkinter thread
    - Use queues to pass animation requests from other threads
    - _Requirements: 17.4_
  
  - [x]* 19.5 Write unit tests for thread safety
    - Test concurrent event logging from multiple threads
    - Test concurrent status updates to tray icon
    - Test concurrent configuration updates
    - Use threading.Thread to spawn test threads
    - _Requirements: 17.1, 17.2, 17.3, 17.4, 17.5_

- [x] 20. Implement performance optimizations
  - [x] 20.1 Implement lazy loading for ConfigGUI
    - Only create ConfigGUI instance when user opens it
    - Destroy ConfigGUI when closed to free memory
    - _Requirements: 23.1, 23.2_
  
  - [x] 20.2 Implement lazy generation for statistics dashboard
    - Only generate HTML dashboard when user requests it
    - Cache generated dashboard for session
    - Hecho: se regenera solo si cambian events.json (mtime/tamaño), el día o el periodo.
    - _Requirements: 23.3_
  
  - [x] 20.3 Implement icon caching for SystemTrayIcon
    - Generate icon images once at startup
    - Reuse cached images for status updates
    - _Requirements: 23.4_
  
  - [x] 20.4 Verify resource usage meets targets
    - Monitor CPU usage during idle (should be <0.1%)
    - Monitor memory usage (tray icon ~5MB)
    - Monitor database growth (should be ~1MB/month with cleanup)
    - Monitor animation frame rate (should achieve 60 FPS)
    - Medido: CPU en reposo 0,54 % de un núcleo = 0,045 % del total; ~31 MB privados;
      events.json ~100 B/evento (cientos de KB/mes, tope por retención de 90 días);
      animación 44-56 FPS → 62 FPS con timeBeginPeriod(1) durante la animación.
    - _Requirements: 22.1, 22.2, 22.3, 22.4_

- [x] 21. Implement data privacy and security measures
  - [x] 21.1 Ensure statistics data is stored locally only
    - Verify no network transmission of statistics data
    - Add documentation about local storage
    - _Requirements: 24.1_
  
  - [x] 21.2 Ensure statistics contain only non-sensitive data
    - Review all logged metadata
    - Ensure only video app names, decision times, timestamps are logged
    - No passwords, tokens, or personal information
    - _Requirements: 11.4, 11.5, 24.2_
  
  - [x] 21.3 Add input validation and sanitization
    - Validate all file paths to prevent directory traversal
    - Sanitize app ID lists to prevent injection
    - Hecho: clean_app_id/clean_button_text (una línea, longitud máxima); los app id que
      llegan de otras apps se escapan en el log. Rutas fijas junto a la app.
    - Use atomic writes for all file operations
    - _Requirements: 24.3, 24.4, 24.5_

- [x] 22. Ensure backward compatibility
  - [x] 22.1 Test with old config.json files
    - Load config.json without new fields
    - Verify new fields are added with defaults
    - Verify existing fields are preserved
    - _Requirements: 25.1, 25.2_
  
  - [x] 22.2 Verify existing functionality unchanged
    - Test basic button show/hide flow
    - Test Spotify pause/resume
    - Test video detection
    - Verify no regressions in core features
    - Hecho: los tests originales de main (controller, UI) pasan sin cambios.
    - _Requirements: 25.2, 25.4_
  
  - [x]* 22.3 Write integration tests for backward compatibility
    - Test loading old config format
    - Test migration to new config format
    - Test existing features work with enhanced config
    - _Requirements: 25.1, 25.2, 25.3, 25.4_

- [x] 23. Final integration and end-to-end testing
  - [x] 23.1 Test complete user flow: Install to daily use
    - Start application with default config
    - System tray icon appears
    - Detect video, button appears with animation
    - Accept button, Spotify resumes
    - Enable DND mode for 30 minutes
    - Button suppressed during DND
    - DND expires, monitoring resumes
    - View statistics summary
    - Export CSV
    - Hecho en tests/test_e2e.py: amain() real con SMTC simulado y carpeta temporal.
    - _Requirements: All requirements_
  
  - [x] 23.2 Test complete user flow: Configuration changes
    - Open ConfigGUI from tray menu
    - Change animation type to fade
    - Preview animation
    - Save configuration
    - Verify animation reflects new setting
    - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 8.1, 8.2, 8.3, 8.4, 8.5, 28.1, 28.2, 28.3, 28.4, 28.5_
  
  - [x] 23.3 Test complete user flow: Error recovery
    - Corrupt config.json
    - Restart application
    - Verify backup created
    - Verify default config loaded
    - Verify user notified
    - _Requirements: 19.1, 19.2, 19.3, 19.4, 19.5_
  
  - [-]* 23.4 Perform manual testing on real system
    - Test on actual Windows machine with real Spotify and browsers
    - Test system tray integration
    - Test animations smoothness
    - Test DND modes with real video playback
    - Collect statistics over multiple sessions
    - Parcial: la app real del usuario funciona a diario con Chrome + Spotify (bandeja,
      atajo, autocierre vistos en el log). Firefox/Edge y varias pestañas solo simulados.

- [x] 24. Final checkpoint and documentation
  - Ensure all tests pass
  - Generate final coverage report
  - Update README.md with new features
  - Update requirements.txt with all dependencies
  - Ask the user if questions arise or if ready for deployment
  - Hecho: 451 tests, cobertura 94 % (main.py 83 %), README reescrito.

- [x] 25. Rediseño visual del dashboard de estadísticas (pedido por el usuario, 28/10/2026)
  - Aspecto mucho más futurista y moderno, pero intuitivo y claro
  - Afecta a generate_html_dashboard (estadisticas.html); confirmar alcance al empezar
  - Hecho (29/10/2026): dashboard_template.html, oscuro por defecto + claro; cifra principal
    (tasa de aceptación) con barra de reparto, 6 cifras, decisiones por día, por hora y apps;
    filtro 7/30/90 días; SVG propio sin dependencias (funciona sin internet); tooltips con
    ratón y teclado; vista de tabla; móvil. Paleta validada (CVD y contraste).

## Notes

- Tasks marked with `*` are optional test-related sub-tasks that can be skipped for faster MVP
- Each task references specific requirements for traceability using _Requirements: X.Y_ format
- Checkpoints ensure incremental validation at reasonable milestones
- Implementation follows bottom-up approach: data models → managers → UI components → integration
- Testing includes unit tests, property-based tests, integration tests, and visual regression tests
- Thread safety is critical due to multiple threads (asyncio main, Tkinter, pystray, statistics background)
- Error handling ensures graceful degradation and user notification
- Performance optimizations use lazy loading and caching strategies
- All features maintain backward compatibility with existing configuration and behavior

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1"] },
    { "id": 1, "tasks": ["2.1", "2.3"] },
    { "id": 2, "tasks": ["2.2", "2.4", "3.1", "4.1", "5.1"] },
    { "id": 3, "tasks": ["3.2", "3.3", "4.2", "4.3", "4.4", "5.2"] },
    { "id": 4, "tasks": ["3.4", "4.5", "5.3"] },
    { "id": 5, "tasks": ["4.6", "4.7", "5.4"] },
    { "id": 6, "tasks": ["5.5", "5.6", "5.7", "7.1"] },
    { "id": 7, "tasks": ["7.2", "7.3", "7.4", "8.1"] },
    { "id": 8, "tasks": ["7.5", "8.2", "8.3", "8.4", "8.5", "8.6", "8.7"] },
    { "id": 9, "tasks": ["7.6", "8.8"] },
    { "id": 10, "tasks": ["8.9", "8.10", "9.1", "10.1"] },
    { "id": 11, "tasks": ["9.2", "9.3", "10.2"] },
    { "id": 12, "tasks": ["9.4", "10.3", "11.1", "11.2", "11.3"] },
    { "id": 13, "tasks": ["11.4", "13.1", "13.2"] },
    { "id": 14, "tasks": ["13.3", "14.1", "14.2"] },
    { "id": 15, "tasks": ["14.3", "15.1", "15.2", "15.3"] },
    { "id": 16, "tasks": ["16.1", "16.2", "16.3", "16.4"] },
    { "id": 17, "tasks": ["16.5", "18.1", "18.2"] },
    { "id": 18, "tasks": ["18.3", "18.4", "18.5", "19.1", "19.2", "19.3", "19.4"] },
    { "id": 19, "tasks": ["18.6", "19.5", "20.1", "20.2", "20.3"] },
    { "id": 20, "tasks": ["20.4", "21.1", "21.2", "21.3"] },
    { "id": 21, "tasks": ["22.1", "22.2"] },
    { "id": 22, "tasks": ["22.3", "23.1", "23.2", "23.3"] },
    { "id": 23, "tasks": ["23.4"] }
  ]
}
```
