# Implementation Plan: Focus Study Assistant

## Overview

This plan transforms Spotify Coordinator into Focus Study Assistant by adding six new components for study session management, distraction blocking, wellness monitoring, gamification, and enhanced statistics. The implementation preserves all existing functionality (454 tests, 94% coverage) and maintains the proven architecture (controller/watcher/UI separation).

**Implementation Strategy:**
- Build incrementally on existing modules (config.py, statistics_manager.py, controller.py, ui.py)
- Core logic separated from system integration for testability
- Property-based testing for mathematical calculations and invariants
- New features disabled by default for backwards compatibility

**Programming Language:** Python (existing codebase)

## Tasks

- [ ] 1. Project setup and configuration schema
  - Create study_config.json schema with subjects, distraction blocking, wellness, and gamification settings
  - Extend config.py to load and validate study configuration
  - Add new dependency: psutil for process monitoring
  - Update requirements.txt with psutil>=5.9.0,<7 and hypothesis>=6.82.0,<7
  - Create .kiro/specs/focus-study-assistant/.config.kiro file
  - _Requirements: 14.6, 16.3_

- [ ] 2. Core data models and types
  - [ ] 2.1 Create study session data models
    - Define StudySession dataclass with session_id, subject, topic, platform, timestamps, metrics
    - Define SessionSummary dataclass for end-of-session display
    - Define StudyConfig dataclass for configuration structure
    - _Requirements: 1.1, 2.6, 13.6_
  
  - [ ] 2.2 Create distraction blocking data models
    - Define BlockList dataclass with websites and applications lists
    - Define DistractionAttempt dataclass for tracking blocked attempts
    - _Requirements: 3.1, 4.1_
  
  - [ ] 2.3 Create wellness monitoring data models
    - Define WellnessConfig dataclass with break intervals
    - Define BreakReminder dataclass with type, message, action, completion state
    - _Requirements: 5.1, 6.1, 7.1_
  
  - [ ] 2.4 Create gamification data models
    - Define Achievement dataclass with id, title, description, category, requirement, unlock time
    - Define StudyGoal dataclass with type (daily/weekly), target, subject, progress
    - Define StudyStreak dataclass with current_days, longest_days, last_study_date
    - _Requirements: 10.1, 10.2, 8.1, 9.1_

- [ ] 3. StudySessionManager implementation
  - [ ] 3.1 Implement learning platform detection
    - Create LEARNING_PLATFORMS dictionary with platform patterns
    - Implement classify_platform(app_id, title) function
    - Support custom platforms from configuration
    - _Requirements: 1.1, 1.2, 1.4_
  
  - [ ]* 3.2 Write property tests for platform detection
    - **Property 1: Learning Platform Detection Consistency**
    - **Validates: Requirements 1.1, 1.4**
    - Test: For any app_id matching known pattern, SHALL classify as educational
  
  - [ ] 3.3 Implement session lifecycle management
    - Implement start_session(platform, subject, topic) method
    - Implement end_session(now) method returning SessionSummary
    - Implement get_active_session() method
    - Handle session state persistence in study_session.json
    - _Requirements: 1.3, 1.5, 13.3, 13.7_
  
  - [ ]* 3.4 Write property tests for session time recording
    - **Property 2: Study Time Recording Completeness**
    - **Validates: Requirements 1.3, 1.5**
    - Test: For any session with start/end, duration SHALL equal difference
    - **Property 5: Study Time Attribution**
    - **Validates: Requirements 2.6, 2.7**
    - Test: All recorded time SHALL be attributed to correct subject/topic
  
  - [ ] 3.5 Implement subject/topic management
    - Load subjects and topics from study_config.json
    - Remember last selected subject/topic as defaults
    - Handle "Uncategorized" for timeout cases
    - _Requirements: 2.1, 2.2, 2.4, 2.5_
  
  - [ ]* 3.6 Write property tests for subject/topic handling
    - **Property 3: Session Timeout Categorization**
    - **Validates: Requirements 2.4**
    - Test: Timeout SHALL result in "Uncategorized"
    - **Property 4: Subject/Topic Persistence**
    - **Validates: Requirements 2.5**
    - Test: Selected values SHALL be offered as defaults next time
  
  - [ ] 3.7 Implement distraction and break tracking
    - Implement record_distraction(distraction_type) method
    - Implement record_break_completion(break_type) method
    - Update session metrics in real-time
    - _Requirements: 4.5, 6.5, 7.4_

- [ ] 4. DistractionBlocker implementation
  - [ ] 4.1 Implement website blocking via hosts file
    - Define HOSTS_FILE path and markers (# Focus Study Assistant - Start/End)
    - Implement block_websites(domains) to modify hosts file with 127.0.0.1 redirects
    - Implement unblock_websites() to remove blocking section
    - Handle admin rights check with clear error messaging
    - Atomic write with backup for safety
    - _Requirements: 3.1, 3.2, 3.3, 3.6, 3.7, 3.8_
  
  - [ ]* 4.2 Write property tests for domain blocking
    - **Property 6: Domain Blocking Pattern Matching**
    - **Validates: Requirements 3.4**
    - Test: For any domain pattern, all subdomains SHALL match
    - **Property 7: Wildcard URL Pattern Matching**
    - **Validates: Requirements 3.5**
    - Test: All URLs matching wildcard SHALL be identified
    - **Property 8: Blocking State Round-Trip**
    - **Validates: Requirements 3.7**
    - Test: Activate then deactivate SHALL restore original state
  
  - [ ] 4.3 Implement application blocking via process monitoring
    - Define SYSTEM_PROTECTED set for critical Windows processes
    - Implement monitor_and_block_apps() background task with 2s check interval
    - Implement is_safe_to_terminate(process_name) protection
    - Use psutil to enumerate and terminate blocked processes
    - Log distraction attempts when terminating processes
    - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.6_
  
  - [ ]* 4.4 Write property tests for application blocking
    - **Property 9: Distraction Logging Completeness**
    - **Validates: Requirements 4.5**
    - Test: Every distraction attempt SHALL appear in statistics
    - **Property 10: System Process Protection**
    - **Validates: Requirements 4.6**
    - Test: Critical system processes SHALL never be terminated
  
  - [ ] 4.5 Implement DistractionBlocker class
    - Implement __init__(config: BlockList)
    - Implement activate() and deactivate() methods
    - Implement add_to_blocklist() and remove_from_blocklist() methods
    - Implement check_and_block_apps() returning blocked app names
    - Handle permission errors gracefully
    - _Requirements: 3.1, 4.1, 19.3_

- [ ] 5. Checkpoint - Core components functional
  - Ensure all tests pass for StudySessionManager and DistractionBlocker
  - Verify platform detection works with test cases
  - Verify hosts file modification is atomic and reversible
  - Ask the user if questions arise.

- [ ] 6. WellnessMonitor implementation
  - [ ] 6.1 Implement break reminder timing logic
    - Implement __init__(config: WellnessConfig, is_dnd_active: Callable)
    - Implement start_monitoring(session_start) and stop_monitoring()
    - Implement tick(now) returning BreakReminder or None based on elapsed time
    - Track last reminder times for each break type (eye, posture, hydration)
    - _Requirements: 5.1, 5.2, 6.1, 6.2, 7.1, 7.2_
  
  - [ ]* 6.2 Write property tests for break reminder timing
    - **Property 11: Break Reminder Timing**
    - **Validates: Requirements 5.2, 6.2, 7.2**
    - Test: When elapsed >= interval, reminder SHALL be triggered
    - **Property 12: Snooze Reminder Rescheduling**
    - **Validates: Requirements 5.4, 6.4**
    - Test: Snoozed reminder SHALL reappear after snooze duration
    - **Property 13: DND Break Suppression**
    - **Validates: Requirements 5.6**
    - Test: No reminders SHALL be displayed during DND mode
  
  - [ ] 6.3 Implement snooze and completion tracking
    - Implement snooze_reminder(type, minutes) method
    - Implement complete_reminder(type) method
    - Track completion state for session summary
    - _Requirements: 5.4, 5.5, 6.4_
  
  - [ ]* 6.4 Write property tests for break completion tracking
    - **Property 14: Break Completion Tracking**
    - **Validates: Requirements 6.5, 7.4**
    - Test: Completed/dismissed outcome SHALL be recorded in statistics
  
  - [ ] 6.5 Create break reminder messages
    - Define BREAK_MESSAGES dictionary with eye/posture/hydration content
    - Include actionable suggestions (20-20-20 rule, stretches, hydration)
    - _Requirements: 5.3, 6.3, 7.3_

- [ ] 7. GamificationEngine implementation
  - [ ] 7.1 Implement focus score calculation
    - Implement calculate_focus_score(session: StudySession) function
    - Base score: 80, -5 per distraction, +10 for 45+ min, +5 for wellness completion, +5 for zero distractions
    - Clamp result to [0, 100]
    - _Requirements: 11.1, 11.2, 11.3, 11.4, 11.5_
  
  - [ ]* 7.2 Write property tests for focus score
    - **Property 23: Focus Score Range Constraint**
    - **Validates: Requirements 11.2**
    - Test: Score SHALL be within [0, 100] for all inputs
    - **Property 24: Focus Score Distraction Monotonicity**
    - **Validates: Requirements 11.3**
    - Test: More distractions SHALL result in lower or equal score
    - **Property 25: Focus Score Duration Bonus**
    - **Validates: Requirements 11.4**
    - Test: Sessions >= 45 min SHALL include duration bonus
    - **Property 26: Focus Score Wellness Bonus**
    - **Validates: Requirements 11.5**
    - Test: Completing all reminders SHALL include wellness bonus
    - **Property 27: Average Focus Score Calculation**
    - **Validates: Requirements 11.6, 11.7**
    - Test: Average SHALL equal sum / count for any session set
  
  - [ ] 7.3 Implement streak calculation
    - Implement update_streak(study_date, minutes) returning (current_streak, was_broken)
    - Handle consecutive days, same-day updates, and streak breaks
    - Require minimum 30 minutes to count toward streak
    - Track longest_days alongside current_days
    - _Requirements: 10.2, 10.4_
  
  - [ ]* 7.4 Write property tests for streak calculation
    - **Property 22: Streak Calculation from Consecutive Days**
    - **Validates: Requirements 10.2**
    - Test: Streak SHALL equal length of consecutive sequence ending with most recent day
    - Test: Same-day updates SHALL not change streak (idempotence)
    - Test: Streak SHALL never exceed number of unique dates
  
  - [ ] 7.5 Define achievement system
    - Create ACHIEVEMENTS list with all 20+ achievement definitions
    - Include milestone achievements (10h, 50h, 100h)
    - Include streak achievements (3-day, 7-day, 30-day)
    - Include focus achievements (perfect score, 90+ average)
    - Include distraction achievements (50, 200 blocked)
    - _Requirements: 10.1, 10.7_
  
  - [ ] 7.6 Implement achievement checking
    - Implement check_achievements(now) returning newly unlocked achievements
    - Check against total hours, streaks, focus scores, distraction counts
    - Store unlock timestamps in achievements.json
    - _Requirements: 10.1, 10.3_
  
  - [ ]* 7.7 Write property tests for achievement unlocking
    - **Property 21: Achievement Unlock at Threshold**
    - **Validates: Requirements 10.1**
    - Test: When metric reaches threshold, achievement SHALL unlock
    - Test: Once unlocked, achievement SHALL stay unlocked (monotonicity)
  
  - [ ] 7.8 Implement goal tracking
    - Implement get_goal_progress(goal_id) returning 0.0-1.0 progress
    - Handle daily goals with midnight reset
    - Handle weekly goals with Monday midnight reset
    - Track subject-specific goals separately from overall goals
    - _Requirements: 8.1, 8.2, 8.4, 9.1, 9.2, 9.4_
  
  - [ ]* 7.9 Write property tests for goal tracking
    - **Property 15: Daily Goal Progress Calculation**
    - **Validates: Requirements 8.2**
    - Test: Progress SHALL equal (accumulated / goal) clamped to [0, 1]
    - **Property 17: Daily Goal Reset**
    - **Validates: Requirements 8.4**
    - Test: Progress SHALL reset after midnight
    - **Property 18: Weekly Goal Reset**
    - **Validates: Requirements 9.4**
    - Test: Progress SHALL reset Monday midnight
    - **Property 19: Subject-Specific Progress Tracking**
    - **Validates: Requirements 9.2**
    - Test: Subject time SHALL contribute only to that subject's goal
    - **Property 20: Goal Achievement Rate Calculation**
    - **Validates: Requirements 8.5**
    - Test: Achievement rate SHALL equal days_achieved / total_days
  
  - [ ] 7.10 Implement goal achievement notifications
    - Detect when goal progress reaches 100%
    - Trigger achievement notification event
    - _Requirements: 8.3, 9.3_
  
  - [ ]* 7.11 Write property tests for goal achievements
    - **Property 16: Goal Achievement Notification**
    - **Validates: Requirements 8.3, 9.3**
    - Test: Progress >= 100% SHALL trigger notification

- [ ] 8. Checkpoint - Gamification complete
  - Ensure all gamification property tests pass
  - Verify focus score calculation matches design spec
  - Verify streak logic handles edge cases (same day, gaps, breaks)
  - Verify all 20+ achievements defined and testable
  - Ask the user if questions arise.

- [ ] 9. StudyStatisticsManager extension
  - [ ] 9.1 Extend event types for study tracking
    - Define StudyEventType enum with STUDY_SESSION_STARTED, STUDY_SESSION_ENDED, DISTRACTION_BLOCKED, BREAK_REMINDER_SHOWN, BREAK_REMINDER_COMPLETED, ACHIEVEMENT_UNLOCKED, GOAL_ACHIEVED
    - Define STUDY_METADATA schema for event metadata validation
    - _Requirements: 12.1, 16.4_
  
  - [ ] 9.2 Create database schema extensions
    - Create study_sessions table with session_id, subject, topic, platform, timestamps, duration, focus_score, distraction_count, breaks_completed
    - Create study_daily_stats table with date, total_study_minutes, sessions_count, avg_focus_score, distractions_blocked, breaks_completed, subjects_json
    - Create achievements table with achievement_id, unlocked_at
    - Create study_goals table with goal_id, type, target_minutes, subject, progress, achieved, reset_at
    - Create study_streaks table (single row) with current_days, longest_days, last_study_date, minimum_minutes
    - Add indexes on study_sessions(started_at) and study_sessions(subject)
    - _Requirements: 12.1, 12.2_
  
  - [ ] 9.3 Implement study event aggregation
    - Implement aggregate_study_days(events) returning dict[date, StudyDayStats]
    - Calculate total_study_minutes by pairing SESSION_STARTED with SESSION_ENDED
    - Calculate avg_focus_score from all session scores
    - Count distractions and breaks
    - Group study time by subject
    - _Requirements: 12.1, 12.2, 12.3_
  
  - [ ]* 9.4 Write property tests for study aggregation
    - **Property 28: Statistics Aggregation Consistency**
    - **Validates: Requirements 12.1, 12.2**
    - Test: Total study time SHALL equal sum of all session durations
    - **Property 29: Subject Breakdown Completeness**
    - **Validates: Requirements 12.2**
    - Test: Sum of subject times SHALL equal total study time
  
  - [ ] 9.5 Implement CSV export for study data
    - Implement export_study_csv(output_path, days) with columns: date, subject, topic, platform, duration_minutes, focus_score, distractions, breaks_completed, breaks_missed
    - _Requirements: 12.10_

- [ ] 10. Dashboard extensions
  - [ ] 10.1 Extend HTML dashboard template with study sections
    - Add study time by subject pie chart
    - Add focus score trend line chart
    - Add study streak calendar heatmap
    - Add goal progress bars
    - Add achievement badges grid
    - Add distraction breakdown bar chart
    - Add peak productivity hours heatmap
    - _Requirements: 2.7, 12.1-12.9_
  
  - [ ] 10.2 Implement generate_study_dashboard() method
    - Query aggregated study data for selected time period (7/30/90 days)
    - Generate JSON data for all charts
    - Embed chart data in HTML template
    - Support theme toggle (dark/light from config)
    - _Requirements: 12.1-12.9_
  
  - [ ] 10.3 Add dashboard navigation and filters
    - Add time period selector (7/30/90 days)
    - Add subject filter dropdown
    - Add export statistics button
    - _Requirements: 12.10_

- [ ] 11. Controller integration
  - [ ] 11.1 Extend Controller with study session management
    - Add study_session: StudySessionManager parameter to __init__
    - Add _study and _platform_detected state fields
    - _Requirements: 13.1, 13.7_
  
  - [ ] 11.2 Integrate platform detection with media watcher
    - In update(snap, now), check if video_app is learning platform
    - Trigger subject selection prompt if no active session
    - Set _platform_detected flag
    - _Requirements: 1.1, 13.7_
  
  - [ ]* 11.3 Write property tests for controller integration
    - **Property 30: Distraction Blocking Conditional Activation**
    - **Validates: Requirements 13.5**
    - Test: Distraction_Blocker SHALL activate if and only if enabled
    - **Property 32: Auto-Start on Platform Detection**
    - **Validates: Requirements 13.7**
    - Test: Learning platform detection SHALL start session when none active
  
  - [ ] 11.3 Add new actions to Actions dataclass
    - Add prompt_subject_selection(platform) action
    - Add show_session_summary(summary) action
    - Wire actions in main.py orchestration
    - _Requirements: 13.3, 13.6_
  
  - [ ] 11.4 Coordinate distraction blocking with sessions
    - Activate DistractionBlocker when session starts (if enabled)
    - Deactivate DistractionBlocker when session ends
    - Pass distraction events to StudySessionManager
    - _Requirements: 13.5, 4.5_
  
  - [ ] 11.5 Coordinate wellness monitoring with sessions
    - Start WellnessMonitor when session starts
    - Stop WellnessMonitor when session ends
    - Display break reminders via UI
    - Pass completion events to StudySessionManager
    - _Requirements: 5.1, 5.6, 6.5, 7.4_

- [ ] 12. Checkpoint - Integration complete
  - Ensure all components coordinate correctly through Controller
  - Verify session lifecycle from detection to summary
  - Verify distraction blocking activates/deactivates correctly
  - Verify wellness reminders display and track completion
  - Ask the user if questions arise.

- [ ] 13. UI Extensions - Subject/Topic selection dialog
  - [ ] 13.1 Create study_dialogs.py module
    - Create SubjectTopicDialog class inheriting from tk.Toplevel
    - Load subjects and topics from configuration
    - Pre-fill with last selected values
    - Implement 30-second auto-close timer → "Uncategorized"
    - _Requirements: 2.3, 2.4, 2.5_
  
  - [ ] 13.2 Implement subject/topic dropdown widgets
    - Create subject dropdown populated from config
    - Create topic dropdown filtered by selected subject
    - Add "Add new..." options to both dropdowns
    - Display last session info as hint
    - _Requirements: 2.1, 2.2, 2.5_
  
  - [ ] 13.3 Handle dialog result and timeout
    - Return (subject, topic) on "Start" button click
    - Return ("Uncategorized", "") on timeout or "Cancel"
    - Save selection as new defaults in study_config.json
    - _Requirements: 2.4, 2.5_

- [ ] 14. UI Extensions - ConfigGUI tabs
  - [ ] 14.1 Create Study Tracking configuration tab
    - Add "Study Tracking" tab to ConfigGUI
    - Create subject list with add/remove/edit buttons
    - Create topic management per subject
    - Add default subject/topic dropdowns
    - Add learning platform list with add custom button
    - Add auto-start session toggle
    - _Requirements: 14.1, 2.1, 2.2, 1.4_
  
  - [ ] 14.2 Create Distraction Blocking configuration tab
    - Add "Distraction Blocking" tab to ConfigGUI
    - Add master enable/disable toggle
    - Add website blocklist text area (one per line)
    - Add application blocklist with file picker
    - Add "Test Block" button to verify configuration
    - Display warning about admin rights requirement
    - _Requirements: 14.2, 3.1, 4.1_
  
  - [ ] 14.3 Create Wellness configuration tab
    - Add "Wellness" tab to ConfigGUI
    - Add eye break interval slider (5-60 minutes, default 20)
    - Add posture break interval slider (15-120 minutes, default 45)
    - Add hydration interval slider (30-180 minutes, default 60)
    - Add enable/disable toggles per reminder type
    - Add snooze duration configuration fields
    - _Requirements: 14.3, 5.1, 6.1, 7.1_
  
  - [ ] 14.4 Create Goals & Gamification configuration tab
    - Add "Goals & Gamification" tab to ConfigGUI
    - Add daily study time goal input (minutes)
    - Add weekly subject goals table (editable)
    - Add minimum streak minutes input
    - Display achievement progress (read-only list)
    - Display current streak (read-only)
    - Add "Reset Statistics" button with confirmation dialog
    - _Requirements: 14.4, 8.1, 9.1, 10.5_
  
  - [ ] 14.5 Implement configuration validation
    - Validate subject names are non-empty
    - Validate blocklist entries (valid domains/paths)
    - Validate time intervals are within allowed ranges
    - Validate goal targets are positive integers
    - Display validation errors inline with red text
    - _Requirements: 14.5_
  
  - [ ] 14.6 Implement configuration save/load
    - Save all study settings to study_config.json on Apply/Save
    - Load study settings on startup
    - Trigger hot-reload in main.py when config changes
    - _Requirements: 14.6, 16.3_
  
  - [ ] 14.7 Implement configuration import/export
    - Add "Export Profile" button to save combined config
    - Add "Import Profile" button to load combined config
    - Include both spotify_coordinator and focus_study_assistant settings
    - _Requirements: 14.7_

- [ ] 15. UI Extensions - SystemTray enhancements
  - [ ] 15.1 Extend system tray menu structure
    - Add "Start Study Session" submenu with subject quick-select
    - Add "End Study Session" menu item (visible when session active)
    - Add daily goal progress display in menu
    - Add current streak display in menu
    - Add "Study Dashboard" menu item
    - _Requirements: 13.1, 13.2, 15.2, 15.3, 15.4, 15.5_
  
  - [ ] 15.2 Implement tray icon color states
    - Grey: Idle (no active session)
    - Green: Studying (session active)
    - Yellow: Break reminder pending
    - Red: Error (existing)
    - _Requirements: 15.6_
  
  - [ ] 15.3 Enhance tray tooltip with study info
    - Display "Estudiando: [Subject] - [Topic]" when session active
    - Display elapsed time and focus score (live)
    - Display daily goal progress percentage
    - Display current streak count
    - _Requirements: 15.1_
  
  - [ ] 15.4 Implement session summary notification
    - Display rich notification after session ends
    - Include subject/topic, duration, focus score
    - Include distraction count and breaks completed
    - Include daily goal progress
    - _Requirements: 13.6_
  
  - [ ]* 15.5 Write property tests for session summary
    - **Property 31: Session Summary Accuracy**
    - **Validates: Requirements 13.6**
    - Test: Summary SHALL contain actual duration, focus score, and distraction count

- [ ] 16. Checkpoint - UI complete
  - Ensure all new UI tabs render correctly
  - Verify subject/topic dialog appears on session start
  - Verify configuration validation works for all fields
  - Verify tray menu shows correct session state
  - Verify session summary notification displays after session end
  - Ask the user if questions arise.

- [ ] 17. Data migration and backwards compatibility
  - [ ] 17.1 Implement database migration
    - Create migration script to add new tables to existing stats.db
    - Preserve all existing event and statistics data
    - Run migration on first launch with new version
    - _Requirements: 16.6_
  
  - [ ]* 17.2 Write property tests for data migration
    - **Property 33: Data Migration Preservation**
    - **Validates: Requirements 16.6**
    - Test: After migration, all old event data SHALL be preserved without loss
  
  - [ ] 17.3 Implement configuration migration
    - Detect existing config.json from Spotify Coordinator
    - Add study_mode_enabled: false by default
    - Create study_config.json with default values if not exists
    - Preserve all existing configuration settings
    - _Requirements: 16.3, 16.5_
  
  - [ ] 17.4 Verify existing functionality preservation
    - Run all 454 existing tests to ensure no regressions
    - Verify Spotify coordination still works when study mode disabled
    - Verify Do Not Disturb functionality unchanged
    - Verify existing statistics dashboard still works
    - _Requirements: 16.1, 16.2, 16.3_

- [ ] 18. Privacy and security implementation
  - [ ] 18.1 Implement data sanitization
    - Implement sanitize_distraction_target() to store only domains/exe names
    - Remove URL paths, query parameters, and command-line arguments
    - Never log window titles or video titles
    - _Requirements: 17.3_
  
  - [ ] 18.2 Implement network isolation verification
    - Code review: verify no network libraries imported
    - Verify no HTTP/HTTPS requests in new code
    - Verify no telemetry or analytics
    - _Requirements: 17.2_
  
  - [ ] 18.3 Implement permission handling
    - Implement request_admin_for_blocking() with clear dialog
    - Never automatically elevate privileges
    - Gracefully degrade if admin rights not available
    - Display clear explanation of what requires admin rights
    - _Requirements: 3.8_
  
  - [ ] 18.4 Implement data deletion
    - Implement delete_all_study_data() with confirmation
    - Remove all study config, session, achievement, and stats files
    - Remove study events from events.json
    - Drop study tables from stats.db
    - Preserve original Spotify coordination data
    - _Requirements: 17.4_

- [ ] 19. Error handling and recovery
  - [ ] 19.1 Implement configuration error handling
    - Handle invalid study_config.json → use defaults, notify user
    - Handle missing subjects → prompt to add first
    - Handle invalid blocklist entries → log warning, skip entry
    - _Requirements: 19.1_
  
  - [ ] 19.2 Implement permission error handling
    - Handle hosts file access denied → notify user, disable website blocking
    - Handle process termination access denied → log warning, count as distraction
    - _Requirements: 19.2_
  
  - [ ] 19.3 Implement state recovery
    - Handle corrupted study_session.json → recover from events log
    - Handle corrupted stats.db → rebuild from events.json
    - Handle missing achievement unlock date → use earliest from logs
    - _Requirements: 19.3, 19.4_
  
  - [ ] 19.4 Implement timeout handling
    - Handle subject selection timeout → use "Uncategorized"
    - Handle break reminder ignored → count as missed, continue session
    - _Requirements: 19.5_
  
  - [ ] 19.5 Add error logging and user notifications
    - Log all errors to log file with full context
    - Display critical errors in modal dialog
    - Display recoverable errors as tray notification
    - Display minor errors in log only
    - _Requirements: 19.6_

- [ ] 20. Performance optimization and testing
  - [ ] 20.1 Implement performance optimizations
    - Cache process list for 2-second intervals in DistractionBlocker
    - Cache platform detection results per app ID
    - Cache parsed hosts file between modifications
    - Lazy load achievement definitions
    - Background thread for stats aggregation
    - _Requirements: 18.1, 18.2, 18.3_
  
  - [ ] 20.2 Verify resource limits
    - Measure CPU usage: idle ≤0.1%, active ≤1.0%
    - Measure memory usage: total ≤100 MB
    - Measure response times: UI actions ≤200ms, dashboard ≤2s
    - _Requirements: 18.1, 18.2, 18.3, 18.4_
  
  - [ ] 20.3 Run full test suite
    - Run all existing 454 tests for Spotify Coordinator
    - Run all new unit tests for study components
    - Run all property-based tests (100+ iterations per property)
    - Verify 94% coverage maintained or improved
    - _Requirements: 16.1, 16.2_

- [ ] 21. Integration testing
  - [ ] 21.1 Test end-to-end session flow
    - Start app → detect learning platform → prompt subject → block distractions → complete session → verify stats
    - _Requirements: 1.1, 2.3, 3.2, 4.2, 13.6_
  
  - [ ] 21.2 Test distraction blocking functionality
    - Activate blocking → launch blocked app → verify termination within 2s
    - Access blocked website → verify redirect to 127.0.0.1
    - _Requirements: 3.2, 4.3_
  
  - [ ] 21.3 Test break reminders
    - Start session → wait for break interval → verify notification appears
    - Snooze reminder → verify re-notification after snooze duration
    - Enable DND → verify reminders suppressed
    - _Requirements: 5.2, 5.4, 5.6_
  
  - [ ] 21.4 Test gamification features
    - Complete study sessions → verify focus scores calculated correctly
    - Reach achievement thresholds → verify unlock notifications
    - Study consecutive days → verify streak updates
    - Reach goal targets → verify achievement notifications
    - _Requirements: 10.1, 10.2, 10.3, 8.3, 11.1_
  
  - [ ] 21.5 Test dashboard generation
    - Record various study sessions across subjects
    - Generate dashboard for 7/30/90 day periods
    - Verify all charts render correctly
    - Verify data accuracy matches manual calculation
    - _Requirements: 12.1-12.9_

- [ ] 22. Documentation and deployment
  - [ ] 22.1 Update README.md
    - Add Focus Study Assistant overview section
    - Document new configuration options in table
    - Add study tracking usage examples
    - Add distraction blocking setup instructions
    - Add wellness and gamification feature descriptions
    - Add privacy and security section
    - _Requirements: 17.5_
  
  - [ ] 22.2 Create installation and migration guide
    - Document new dependency (psutil)
    - Document database migration process
    - Document admin rights requirement for website blocking
    - Document backwards compatibility guarantees
    - Document rollback strategy
    - _Requirements: 16.3, 16.5, 16.6_
  
  - [ ] 22.3 Create user guide
    - Document how to start/end study sessions
    - Document how to configure subjects and topics
    - Document how to set up distraction blocking
    - Document how to configure wellness reminders
    - Document how to set study goals
    - Document how to view achievements and streaks
    - Document how to access study dashboard
    - Document how to export statistics
  
  - [ ] 22.4 Prepare release artifacts
    - Update requirements.txt with final versions
    - Update version number in all relevant files
    - Generate final test coverage report
    - Create release notes with feature summary
    - Create demo screenshots for documentation

- [ ] 23. Final validation and release
  - Ensure all property-based tests pass with 100+ iterations
  - Ensure all integration tests pass
  - Ensure all existing 454 tests still pass
  - Verify performance metrics meet requirements (CPU, memory, response times)
  - Verify privacy requirements met (no network calls, data sanitization)
  - Verify backwards compatibility with existing Spotify Coordinator features
  - Verify documentation complete and accurate
  - Ask the user if questions arise.

## Notes

- Tasks marked with `*` are optional property-based tests and can be skipped for faster MVP
- Each task references specific requirements for traceability
- Checkpoints ensure incremental validation at major milestones
- Property tests validate universal correctness properties from design document
- Unit tests validate specific examples and edge cases
- All new features disabled by default for backwards compatibility
- Existing 454 tests must continue to pass throughout implementation
- Focus on testability: pure logic separated from system integration

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1"] },
    { "id": 1, "tasks": ["2.1", "2.2", "2.3", "2.4"] },
    { "id": 2, "tasks": ["3.1", "4.1", "6.1", "7.1", "7.5", "9.1"] },
    { "id": 3, "tasks": ["3.2", "3.3", "4.2", "4.3", "6.2", "7.2", "7.3", "9.2"] },
    { "id": 4, "tasks": ["3.4", "3.5", "4.4", "6.3", "7.4", "7.6", "9.3"] },
    { "id": 5, "tasks": ["3.6", "3.7", "4.5", "6.4", "6.5", "7.7", "7.8", "9.4", "9.5"] },
    { "id": 6, "tasks": ["7.9", "7.10", "10.1"] },
    { "id": 7, "tasks": ["7.11", "10.2", "11.1"] },
    { "id": 8, "tasks": ["10.3", "11.2", "11.3"] },
    { "id": 9, "tasks": ["11.3", "11.4", "11.5", "13.1"] },
    { "id": 10, "tasks": ["13.2", "13.3", "14.1"] },
    { "id": 11, "tasks": ["14.2", "14.3", "14.4", "15.1"] },
    { "id": 12, "tasks": ["14.5", "14.6", "15.2", "15.3"] },
    { "id": 13, "tasks": ["14.7", "15.4", "15.5", "17.1"] },
    { "id": 14, "tasks": ["17.2", "17.3", "18.1"] },
    { "id": 15, "tasks": ["17.4", "18.2", "18.3", "19.1"] },
    { "id": 16, "tasks": ["18.4", "19.2", "19.3", "19.4"] },
    { "id": 17, "tasks": ["19.5", "20.1", "21.1"] },
    { "id": 18, "tasks": ["20.2", "20.3", "21.2", "21.3"] },
    { "id": 19, "tasks": ["21.4", "21.5", "22.1"] },
    { "id": 20, "tasks": ["22.2", "22.3", "22.4"] }
  ]
}
```
