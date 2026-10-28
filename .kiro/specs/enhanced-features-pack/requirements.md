# Requirements Document

## Introduction

This document specifies the requirements for the Enhanced Features Pack, an extension to the Spotify Coordinator application. The enhancement adds six major features: system tray integration, Do Not Disturb mode with multiple timing options, smooth UI animations, graphical configuration interface, comprehensive usage statistics, and enhanced testing infrastructure. These features maintain backward compatibility with the existing application while significantly improving usability, configurability, and observability.

## Glossary

- **Application**: The Spotify Coordinator application
- **System_Tray_Icon**: The persistent icon displayed in the Windows system tray
- **DND_Manager**: The Do Not Disturb Manager component
- **Animation_Manager**: The component responsible for smooth UI transitions
- **Config_GUI**: The graphical configuration interface window
- **Statistics_Manager**: The component tracking usage statistics
- **Button_UI**: The floating button interface for user interaction
- **Controller**: The core logic component managing Spotify control
- **SMTC**: Windows System Media Transport Controls
- **Event_Log**: The JSON file storing statistics events
- **Stats_Database**: The SQLite database storing aggregated statistics
- **Tray_Status**: The visual state of the system tray icon (active, paused, error)
- **Valid_Config**: A configuration object that passes all validation rules
- **Timed_Mode**: A DND mode with fixed duration (15, 30, or 60 minutes)
- **Session_Mode**: A DND mode that remains active until the video session ends

## Requirements

### Requirement 1: System Tray Integration

**User Story:** As a user, I want a persistent system tray icon, so that I can access application controls without having the main window visible.

#### Acceptance Criteria

1. WHEN the Application starts, THE System_Tray_Icon SHALL be created and displayed in the Windows system tray
2. WHEN the Application state is active, THE System_Tray_Icon SHALL display a green icon
3. WHEN the Application state is paused, THE System_Tray_Icon SHALL display a yellow icon
4. WHEN the Application encounters an error, THE System_Tray_Icon SHALL display a red icon
5. WHEN the user right-clicks the System_Tray_Icon, THE Application SHALL display a context menu with options: Toggle Monitoring, Show Status, Open Configuration, View Statistics, Exit
6. WHEN the user hovers over the System_Tray_Icon, THE Application SHALL display a tooltip showing current status
7. WHEN a significant state change occurs, THE System_Tray_Icon SHALL display a notification to the user
8. WHEN the Application exits, THE System_Tray_Icon SHALL be removed from the system tray

### Requirement 2: Do Not Disturb Mode - Core Functionality

**User Story:** As a user, I want to temporarily pause monitoring without closing the application, so that I can watch videos without interruption for a specified period.

#### Acceptance Criteria

1. WHEN DND mode is enabled, THE DND_Manager SHALL suppress all button display requests
2. WHEN DND mode is active, THE System_Tray_Icon SHALL update to paused status
3. WHEN DND mode is disabled, THE Application SHALL resume normal monitoring behavior
4. WHEN DND mode changes state, THE System_Tray_Icon SHALL display a notification indicating the change
5. WHEN DND mode is active, THE Button_UI SHALL display a visual indicator showing DND is enabled

### Requirement 3: Do Not Disturb Mode - Timing Options

**User Story:** As a user, I want multiple timing options for Do Not Disturb mode, so that I can choose the duration that fits my current activity.

#### Acceptance Criteria

1. THE DND_Manager SHALL support Session mode that remains active until the current video session ends
2. THE DND_Manager SHALL support Timed mode with durations of 15, 30, and 60 minutes
3. THE DND_Manager SHALL support Until Time mode that remains active until a specific clock time
4. WHEN a Timed_Mode is enabled, THE DND_Manager SHALL calculate the expiration timestamp as enabled timestamp plus duration
5. WHEN the current time exceeds the expiration timestamp, THE DND_Manager SHALL automatically disable DND mode
6. WHEN Session_Mode is enabled and the video playback stops, THE DND_Manager SHALL automatically disable DND mode
7. WHEN Until Time mode is enabled and the current clock time reaches the target time, THE DND_Manager SHALL automatically disable DND mode

### Requirement 4: Do Not Disturb Mode - State Persistence

**User Story:** As a user, I want Do Not Disturb mode to persist across application restarts, so that I don't lose my pause setting if the application crashes or restarts.

#### Acceptance Criteria

1. WHEN DND mode state changes, THE DND_Manager SHALL persist the state to dnd_state.json file
2. WHEN the Application starts, THE DND_Manager SHALL load the persisted state from dnd_state.json
3. WHEN the loaded state has not expired, THE DND_Manager SHALL restore DND mode to active
4. WHEN the loaded state has expired, THE DND_Manager SHALL set DND mode to inactive
5. IF dnd_state.json cannot be written, THEN THE DND_Manager SHALL log an error and continue with in-memory state only

### Requirement 5: UI Animations - Animation Types

**User Story:** As a user, I want smooth animations when the button appears and disappears, so that the UI feels polished and professional.

#### Acceptance Criteria

1. THE Animation_Manager SHALL support four animation types: none, fade, slide, fade_slide
2. WHEN animation type is none, THE Button_UI SHALL appear and disappear instantly
3. WHEN animation type is fade, THE Button_UI SHALL transition opacity from 0.0 to 1.0 when appearing
4. WHEN animation type is fade, THE Button_UI SHALL transition opacity from 1.0 to 0.0 when disappearing
5. WHEN animation type is slide, THE Button_UI SHALL transition position from off-screen to final position when appearing
6. WHEN animation type is slide, THE Button_UI SHALL transition position from final position to off-screen when disappearing
7. WHEN animation type is fade_slide, THE Animation_Manager SHALL apply both fade and slide transitions simultaneously

### Requirement 6: UI Animations - Timing and Smoothness

**User Story:** As a developer, I want animations to run smoothly at consistent speed, so that the user experience is high quality regardless of system performance.

#### Acceptance Criteria

1. THE Animation_Manager SHALL target 60 frames per second for all animations
2. THE Animation_Manager SHALL use time-based interpolation to ensure consistent animation speed
3. WHEN animation duration is set to D milliseconds, THE animation SHALL complete within D ± 50 milliseconds
4. THE Animation_Manager SHALL apply ease-out function to animation interpolation for natural motion
5. IF a new animation is requested while another is in progress, THEN THE Animation_Manager SHALL cancel the in-progress animation

### Requirement 7: Configuration GUI - Interface Structure

**User Story:** As a user, I want a graphical interface to configure all application settings, so that I can customize behavior without editing JSON files.

#### Acceptance Criteria

1. THE Config_GUI SHALL organize settings into six tabs: General, Timing, Applications, UI/Animations, Advanced, Statistics
2. WHEN the Config_GUI is opened, THE Application SHALL load current configuration values into all fields
3. THE Config_GUI SHALL provide appropriate input widgets: Spinbox for numeric values, Entry for text, Combobox for selections, Checkbutton for booleans
4. THE Config_GUI SHALL display Save, Cancel, Apply, and Restore Defaults buttons
5. WHEN the user clicks Restore Defaults, THE Config_GUI SHALL reset all fields to default values
6. WHEN the user clicks Cancel, THE Config_GUI SHALL close without saving changes

### Requirement 8: Configuration GUI - Validation and Preview

**User Story:** As a user, I want the configuration interface to validate my inputs and show me previews, so that I can see the effect of my changes before applying them.

#### Acceptance Criteria

1. WHEN the user enters a value outside valid range, THE Config_GUI SHALL display a validation error message
2. WHEN the user clicks Save with invalid values, THE Config_GUI SHALL prevent saving and highlight invalid fields
3. WHEN the user clicks Apply, THE Config_GUI SHALL apply changes to the running application without closing the window
4. WHEN the user changes animation settings and clicks Apply, THE Config_GUI SHALL trigger a preview animation
5. THE Config_GUI SHALL validate that wait_seconds, debounce_seconds, button_timeout_seconds, and poll_seconds are positive
6. THE Config_GUI SHALL validate that animation duration_ms is between 100 and 2000
7. THE Config_GUI SHALL validate that statistics retention_days is at least 1
8. THE Config_GUI SHALL validate that button_position is one of: bottom_left, bottom_right, top_left, top_right

### Requirement 9: Configuration GUI - Persistence

**User Story:** As a user, I want my configuration changes to be saved permanently, so that my preferences persist across application restarts.

#### Acceptance Criteria

1. WHEN the user clicks Save, THE Config_GUI SHALL write the configuration to config.json
2. WHEN writing configuration, THE Config_GUI SHALL use atomic write (temporary file plus rename) to prevent corruption
3. IF config.json write fails due to permissions, THEN THE Config_GUI SHALL display an error dialog with the specific reason
4. IF config.json write fails due to disk full, THEN THE Config_GUI SHALL display an error dialog suggesting to free disk space
5. WHEN configuration is successfully saved, THE Config_GUI SHALL display a success message and close

### Requirement 10: Statistics Collection - Event Logging

**User Story:** As a user, I want the application to track my usage patterns, so that I can understand how I interact with the application.

#### Acceptance Criteria

1. THE Statistics_Manager SHALL log events to events.json in JSON Lines format
2. THE Statistics_Manager SHALL support event types: button_shown, button_accepted, button_dismissed, button_timeout, spotify_paused, spotify_resumed, video_started, video_paused, dnd_enabled, dnd_disabled
3. WHEN an event occurs, THE Statistics_Manager SHALL record timestamp, event_type, and metadata
4. WHEN the button is shown, THE Statistics_Manager SHALL log button_shown event with video_app metadata
5. WHEN the button is accepted, THE Statistics_Manager SHALL log button_accepted event with decision_time metadata
6. WHEN DND mode is enabled, THE Statistics_Manager SHALL log dnd_enabled event with mode metadata
7. THE Statistics_Manager SHALL queue events and write in batches every 5 seconds for efficiency

### Requirement 11: Statistics Collection - Privacy and Control

**User Story:** As a privacy-conscious user, I want to control statistics collection, so that I can disable tracking if I choose.

#### Acceptance Criteria

1. THE Statistics_Manager SHALL be configurable to enable or disable statistics collection
2. WHEN statistics collection is disabled, THE Statistics_Manager SHALL not log any events
3. WHEN statistics collection is enabled, THE Statistics_Manager SHALL log events normally
4. THE Statistics_Manager SHALL not collect sensitive data such as passwords, tokens, or personal information
5. THE Statistics_Manager SHALL limit track metadata to: video app names, decision times, and timestamps

### Requirement 12: Statistics Aggregation and Storage

**User Story:** As a developer, I want statistics aggregated into a database, so that queries are fast and storage is efficient.

#### Acceptance Criteria

1. THE Statistics_Manager SHALL aggregate events into a SQLite database daily
2. THE Stats_Database SHALL store daily_stats table with: date, button_shows, accepts, dismissals, timeouts, total_active_seconds, video_app_usage
3. THE Stats_Database SHALL store hourly_patterns table with: hour, avg_shows, avg_accepts
4. WHEN statistics are queried, THE Statistics_Manager SHALL read from the Stats_Database for fast access
5. THE Statistics_Manager SHALL automatically cleanup events older than retention_days to manage storage

### Requirement 13: Statistics Reporting and Export

**User Story:** As a user, I want to view and export my usage statistics, so that I can analyze my patterns and share data if needed.

#### Acceptance Criteria

1. THE Statistics_Manager SHALL provide a get_summary method that returns aggregated statistics for the last N days
2. THE Statistics_Manager SHALL calculate: total_button_shows, total_accepts, total_dismissals, total_timeouts, accept_rate, avg_decision_time_seconds, total_active_time_hours, most_used_video_app, most_active_hour, dnd_usage_count
3. THE Statistics_Manager SHALL support CSV export of statistics data
4. THE Statistics_Manager SHALL support HTML dashboard generation with Chart.js visualizations
5. IF CSV or HTML export fails due to permissions, THEN THE Statistics_Manager SHALL display an error dialog allowing the user to retry with a different path

### Requirement 14: Testing Infrastructure - SMTC Mocking

**User Story:** As a developer, I want to test MediaWatcher without requiring real Windows SMTC sessions, so that tests are deterministic and fast.

#### Acceptance Criteria

1. THE testing infrastructure SHALL provide MockSMTC class that simulates Windows System Media Transport Controls
2. THE MockSMTC SHALL support creating mock sessions with configurable app_id and status
3. THE MockSMTC SHALL support registering session changed callbacks
4. THE MockSMTC SHALL allow tests to trigger session changes programmatically
5. THE testing infrastructure SHALL provide test cases for video detection, Spotify session tracking, and multiple session handling

### Requirement 15: Testing Infrastructure - UI Testing

**User Story:** As a developer, I want to test UI components with visual regression testing, so that I can catch visual bugs automatically.

#### Acceptance Criteria

1. THE testing infrastructure SHALL provide UITestHarness class for testing UI components
2. THE UITestHarness SHALL support capturing screenshots of Tkinter windows
3. THE UITestHarness SHALL support comparing images with a configurable similarity threshold
4. THE UITestHarness SHALL support simulating hover events on UI elements
5. THE UITestHarness SHALL support simulating click events on UI elements
6. THE testing infrastructure SHALL provide test cases for button rendering, hover effects, click zones, and animation smoothness

### Requirement 16: Testing Infrastructure - Property-Based Testing

**User Story:** As a developer, I want property-based tests for critical algorithms, so that edge cases are automatically discovered.

#### Acceptance Criteria

1. THE testing infrastructure SHALL use hypothesis library for property-based testing
2. THE testing infrastructure SHALL test configuration round-trip property
3. THE testing infrastructure SHALL test DND time calculation property
4. THE testing infrastructure SHALL test statistics aggregation idempotence property
5. THE testing infrastructure SHALL test animation interpolation bounds property
6. THE testing infrastructure SHALL test event log integrity property

### Requirement 17: Thread Safety

**User Story:** As a developer, I want all cross-thread operations to be thread-safe, so that the application is stable and bug-free in concurrent scenarios.

#### Acceptance Criteria

1. WHEN any component logs an event from any thread, THE Statistics_Manager SHALL use a thread-safe queue for async writes
2. WHEN the System_Tray_Icon updates status from the pystray thread, THE operation SHALL be thread-safe
3. WHEN the Config_GUI applies changes from the Tkinter thread, THE configuration update SHALL be coordinated via locks
4. WHEN the Animation_Manager updates UI from the Tkinter thread, THE updates SHALL only be performed on the UI thread via queue
5. THE Application SHALL ensure no race conditions occur during cross-thread operations

### Requirement 18: Error Handling - System Tray Failures

**User Story:** As a user, I want the application to continue working even if system tray icon creation fails, so that I can still use the core functionality.

#### Acceptance Criteria

1. IF system tray icon creation fails, THEN THE Application SHALL log the error and continue without system tray functionality
2. IF system tray icon creation fails, THEN THE Application SHALL display a message box informing the user
3. IF system tray icon creation fails, THEN THE Application SHALL remain functional with floating button and keyboard shortcuts

### Requirement 19: Error Handling - Configuration File Corruption

**User Story:** As a user, I want the application to recover gracefully from corrupted configuration files, so that I don't lose access to the application.

#### Acceptance Criteria

1. IF config.json contains invalid JSON, THEN THE Application SHALL log the error with line number details
2. IF config.json contains invalid JSON, THEN THE Application SHALL load default configuration
3. IF config.json contains invalid JSON, THEN THE Application SHALL notify the user via message box
4. IF config.json contains invalid JSON, THEN THE Application SHALL create a backup as config.json.bak
5. IF config.json contains invalid JSON, THEN THE Application SHALL write a fresh config.json with default values

### Requirement 20: Error Handling - Statistics Database Issues

**User Story:** As a user, I want statistics collection to continue even if the database has issues, so that I don't lose event data.

#### Acceptance Criteria

1. IF the Stats_Database is locked by another process, THEN THE Statistics_Manager SHALL log a warning and fall back to JSON-only logging
2. IF the Stats_Database is corrupted, THEN THE Statistics_Manager SHALL attempt to repair the database on next startup
3. IF database repair fails, THEN THE Statistics_Manager SHALL recreate the database
4. WHEN falling back to JSON-only logging, THE Statistics_Manager SHALL continue collecting events without aggregation

### Requirement 21: Error Handling - Animation Thread Issues

**User Story:** As a developer, I want the application to recover from animation thread deadlocks, so that the UI remains responsive.

#### Acceptance Criteria

1. IF no animation frames are rendered for 1 second, THEN THE Animation_Manager SHALL detect a timeout
2. WHEN animation timeout is detected, THE Animation_Manager SHALL cancel the animation
3. WHEN animation timeout is detected, THE Animation_Manager SHALL log an error
4. WHEN animation is cancelled due to timeout, THE Animation_Manager SHALL fall back to instant show/hide

### Requirement 22: Performance - Resource Usage

**User Story:** As a user, I want the enhanced features to have minimal performance impact, so that my system remains responsive.

#### Acceptance Criteria

1. THE System_Tray_Icon SHALL use less than 0.1% CPU during idle periods
2. THE System_Tray_Icon SHALL use approximately 5MB of memory
3. THE Stats_Database SHALL grow approximately 1MB per month with typical usage
4. THE Animation_Manager SHALL render 60 frames per second during 300ms animations
5. THE Statistics_Manager SHALL write events in batches to minimize I/O operations

### Requirement 23: Performance - Lazy Loading

**User Story:** As a developer, I want non-essential components to load on-demand, so that application startup is fast.

#### Acceptance Criteria

1. THE Config_GUI SHALL only be created when the user opens the configuration interface
2. THE Config_GUI SHALL be destroyed when closed to free memory
3. THE Statistics HTML dashboard SHALL only be generated when the user requests it
4. THE System_Tray_Icon icons SHALL be generated once and cached for reuse

### Requirement 24: Data Privacy and Security

**User Story:** As a privacy-conscious user, I want my data to remain local and secure, so that my usage patterns are not exposed.

#### Acceptance Criteria

1. THE Statistics_Manager SHALL store all data locally and never transmit data externally
2. THE Event_Log SHALL only contain non-sensitive metadata: video app names, decision times, timestamps
3. THE Application SHALL validate all file paths to prevent directory traversal attacks
4. THE Application SHALL sanitize app ID lists to prevent injection attacks
5. THE Application SHALL use atomic writes for all file operations to prevent corruption

### Requirement 25: Backward Compatibility

**User Story:** As an existing user, I want the enhanced features to work with my current configuration, so that I don't need to reconfigure everything.

#### Acceptance Criteria

1. WHEN the Application loads an old config.json without new fields, THE Application SHALL add new fields with default values
2. THE Application SHALL preserve all existing configuration fields and behavior
3. THE Application SHALL maintain the existing architecture's separation of concerns
4. THE Application SHALL ensure new features integrate seamlessly without breaking existing functionality

### Requirement 26: Configuration Schema Extension

**User Story:** As a developer, I want the configuration schema to support new features, so that all settings are persistable.

#### Acceptance Criteria

1. THE configuration schema SHALL include ui field with button_position and animation settings
2. THE configuration schema SHALL include statistics field with enabled, retention_days, and auto_cleanup settings
3. THE configuration schema SHALL include system_tray boolean field
4. THE configuration schema SHALL include show_notifications boolean field
5. THE configuration schema SHALL include log_level string field
6. THE Configuration SHALL use dataclass decorators for type safety and default values

### Requirement 27: System Tray Menu Actions

**User Story:** As a user, I want to access key functions from the system tray menu, so that I can control the application without opening windows.

#### Acceptance Criteria

1. WHEN the user selects Toggle Monitoring from tray menu, THE Application SHALL enable or disable DND mode
2. WHEN the user selects Show Status from tray menu, THE System_Tray_Icon SHALL display current application status
3. WHEN the user selects Open Configuration from tray menu, THE Config_GUI SHALL be displayed
4. WHEN the user selects View Statistics from tray menu, THE Statistics dashboard SHALL be displayed
5. WHEN the user selects Exit from tray menu, THE Application SHALL shut down gracefully

### Requirement 28: Animation Configuration and Preview

**User Story:** As a user, I want to preview animation changes before saving, so that I can find the animation style I prefer.

#### Acceptance Criteria

1. WHEN the user changes animation type in Config_GUI, THE preview button SHALL be enabled
2. WHEN the user clicks the preview button, THE Animation_Manager SHALL demonstrate the selected animation
3. THE preview animation SHALL use the configured duration and easing function
4. WHEN the user changes duration in Config_GUI, THE preview SHALL reflect the new duration
5. THE Config_GUI SHALL update the Animation_Manager configuration when Apply is clicked

### Requirement 29: Statistics Summary Display

**User Story:** As a user, I want to see a summary of my usage statistics, so that I can quickly understand my interaction patterns.

#### Acceptance Criteria

1. THE Statistics summary SHALL display total button shows, accepts, dismissals, and timeouts
2. THE Statistics summary SHALL calculate and display accept rate as a percentage
3. THE Statistics summary SHALL display average decision time in seconds
4. THE Statistics summary SHALL display total active time in hours
5. THE Statistics summary SHALL display the most used video app
6. THE Statistics summary SHALL display the most active hour of the day
7. THE Statistics summary SHALL display the count of DND usage

### Requirement 30: DND State Display and Feedback

**User Story:** As a user, I want to see how much time remains in Do Not Disturb mode, so that I know when monitoring will resume.

#### Acceptance Criteria

1. WHEN DND mode is active, THE System_Tray_Icon tooltip SHALL display remaining time
2. WHEN DND mode is in Session_Mode, THE tooltip SHALL display "Paused until video ends"
3. WHEN DND mode is in Timed_Mode, THE tooltip SHALL display "Paused (X minutes remaining)"
4. WHEN DND mode is in Until Time mode, THE tooltip SHALL display "Paused until HH:MM"
5. WHEN DND mode is disabled, THE System_Tray_Icon tooltip SHALL display "Active"
