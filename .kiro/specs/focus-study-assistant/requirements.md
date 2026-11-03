# Requirements Document

## Introduction

Focus Study Assistant is an evolution of Spotify Coordinator that transforms it from a simple media coordination tool into a comprehensive productivity assistant for online studying. The system will help students maintain focus during online learning sessions by managing distractions, tracking study metrics, encouraging healthy habits, and providing detailed productivity insights.

The system builds upon the existing architecture (controller, media watcher, UI, statistics manager, system tray) while adding new modules for distraction blocking, learning platform detection, wellness reminders, and gamification.

## Glossary

- **System**: The Focus Study Assistant application
- **Study_Session**: A continuous period where the user is actively viewing educational content
- **Learning_Platform**: An educational website or application (Udemy, Coursera, Zoom, Microsoft Teams, YouTube Education, Khan Academy, edX, etc.)
- **Distraction_App**: An application or website configured by the user as potentially distracting during study sessions
- **Media_Coordinator**: The existing module that manages Spotify and video playback coordination
- **Distraction_Blocker**: The new module that prevents access to distracting apps and websites
- **Wellness_Monitor**: The module that tracks time and provides health reminders
- **Study_Tracker**: The module that categorizes and tracks study time by subject and topic
- **Gamification_Engine**: The module that manages achievements, streaks, and goals
- **Statistics_Dashboard**: The HTML dashboard that displays study metrics and analytics
- **Break_Reminder**: A notification prompting the user to take a health-related break
- **Subject**: A user-defined category for organizing study content (e.g., "Mathematics", "Programming", "History")
- **Topic**: A user-defined subcategory within a subject (e.g., "Calculus" within "Mathematics")
- **Study_Streak**: Consecutive days where the user has studied for at least a minimum duration
- **Achievement**: A milestone reached by the user based on study behavior
- **Study_Goal**: A user-defined target for study duration or sessions
- **Focus_Score**: A calculated metric representing productivity quality based on distractions avoided and session duration

## Requirements

### Requirement 1: Learning Platform Detection

**User Story:** As a student, I want the system to automatically detect when I'm using educational platforms, so that my study time is accurately tracked.

#### Acceptance Criteria

1. WHEN a learning platform session is detected, THE System SHALL classify it as educational content
2. THE System SHALL support detection of Udemy, Coursera, Zoom, Microsoft Teams, YouTube Education, Khan Academy, edX, Canvas, Moodle, and Google Meet
3. WHEN educational content is playing, THE Study_Tracker SHALL begin recording study time
4. WHERE custom learning platforms are configured, THE System SHALL detect them using user-provided identifiers
5. WHEN a learning platform session ends, THE Study_Tracker SHALL stop recording study time for that session

### Requirement 2: Subject and Topic Categorization

**User Story:** As a student, I want to categorize my study sessions by subject and topic, so that I can see how I'm spending my study time across different areas.

#### Acceptance Criteria

1. THE System SHALL allow users to create, edit, and delete subjects
2. THE System SHALL allow users to create, edit, and delete topics within subjects
3. WHEN a study session starts, THE System SHALL prompt the user to select a subject and optional topic
4. WHERE the user does not respond within 30 seconds, THE System SHALL categorize the session as "Uncategorized"
5. THE System SHALL remember the last selected subject and topic and offer them as defaults for the next session
6. THE Study_Tracker SHALL associate all study time with the selected subject and topic
7. THE Statistics_Dashboard SHALL display study time broken down by subject and topic

### Requirement 3: Distraction Blocking - Website Blocking

**User Story:** As a student, I want to block distracting websites during study sessions, so that I can maintain focus on my learning.

#### Acceptance Criteria

1. THE System SHALL allow users to add websites to a distraction blocklist
2. WHILE a study session is active, THE Distraction_Blocker SHALL prevent access to blocklisted websites
3. WHEN a user attempts to access a blocked website, THE System SHALL display a redirect page with a focus reminder
4. THE System SHALL support blocking entire domains (e.g., "reddit.com" blocks all Reddit subdomains)
5. THE System SHALL support blocking specific URL patterns using wildcards
6. THE Distraction_Blocker SHALL modify the Windows hosts file or use DNS-level blocking to prevent access
7. WHEN a study session ends, THE Distraction_Blocker SHALL restore normal access to previously blocked websites
8. WHERE blocking is enabled, THE System SHALL require administrative privileges during installation

### Requirement 4: Distraction Blocking - Application Blocking

**User Story:** As a student, I want to block distracting applications during study sessions, so that I cannot launch them while studying.

#### Acceptance Criteria

1. THE System SHALL allow users to add applications to a distraction blocklist by executable name or path
2. WHILE a study session is active, THE Distraction_Blocker SHALL monitor for launches of blocklisted applications
3. WHEN a blocklisted application is launched during a study session, THE Distraction_Blocker SHALL terminate it within 2 seconds
4. WHEN a blocklisted application is terminated, THE System SHALL display a notification reminding the user to stay focused
5. THE System SHALL track distraction attempts and include them in study statistics
6. THE Distraction_Blocker SHALL exempt critical system applications from blocking regardless of blocklist configuration

### Requirement 5: Break Reminders - Eye Strain Prevention

**User Story:** As a student, I want to be reminded to rest my eyes periodically, so that I can prevent eye strain during long study sessions.

#### Acceptance Criteria

1. THE System SHALL provide a configurable eye break reminder interval (default: 20 minutes)
2. WHEN the eye break interval elapses during a study session, THE Wellness_Monitor SHALL display a reminder notification
3. THE Break_Reminder SHALL suggest the 20-20-20 rule (look at something 20 feet away for 20 seconds)
4. THE System SHALL allow users to snooze the reminder for 5 minutes
5. THE System SHALL allow users to mark the reminder as completed
6. WHERE the user is in "Do Not Disturb" mode, THE Wellness_Monitor SHALL suppress break reminders

### Requirement 6: Break Reminders - Posture and Movement

**User Story:** As a student, I want to be reminded to move and stretch periodically, so that I can maintain good posture and prevent physical discomfort.

#### Acceptance Criteria

1. THE System SHALL provide a configurable posture break reminder interval (default: 45 minutes)
2. WHEN the posture break interval elapses during a study session, THE Wellness_Monitor SHALL display a reminder notification
3. THE Break_Reminder SHALL suggest specific stretches or movements
4. THE System SHALL allow users to snooze the reminder for 10 minutes
5. THE System SHALL track whether break reminders were completed or dismissed

### Requirement 7: Break Reminders - Hydration

**User Story:** As a student, I want to be reminded to drink water, so that I stay hydrated during study sessions.

#### Acceptance Criteria

1. THE System SHALL provide a configurable hydration reminder interval (default: 60 minutes)
2. WHEN the hydration interval elapses during a study session, THE Wellness_Monitor SHALL display a reminder notification
3. THE System SHALL allow users to mark when they have taken a drink
4. THE System SHALL track daily hydration reminder completions in statistics

### Requirement 8: Study Goals - Daily Time Goals

**User Story:** As a student, I want to set daily study time goals, so that I can ensure I'm dedicating enough time to learning.

#### Acceptance Criteria

1. THE System SHALL allow users to set a daily study time goal in minutes
2. THE System SHALL track progress toward the daily goal in real-time
3. WHEN the daily goal is achieved, THE System SHALL display a congratulatory notification
4. THE System SHALL reset daily goal progress at midnight local time
5. THE Statistics_Dashboard SHALL display daily goal achievement rate over selected time periods

### Requirement 9: Study Goals - Subject-Specific Goals

**User Story:** As a student, I want to set weekly study time goals for specific subjects, so that I can balance my learning across different areas.

#### Acceptance Criteria

1. THE System SHALL allow users to set weekly study time goals for individual subjects
2. THE System SHALL track progress toward subject-specific goals
3. WHEN a subject goal is achieved, THE System SHALL display a notification
4. THE System SHALL reset weekly goals on Monday at midnight local time
5. THE Statistics_Dashboard SHALL display subject-specific goal progress

### Requirement 10: Achievements and Streaks

**User Story:** As a student, I want to earn achievements and maintain study streaks, so that I feel motivated to study consistently.

#### Acceptance Criteria

1. THE Gamification_Engine SHALL award achievements for milestones such as "First 10 hours studied", "7-day streak", "100 distractions avoided"
2. THE System SHALL track consecutive days with at least 30 minutes of study time as a study streak
3. WHEN an achievement is earned, THE System SHALL display a celebration notification
4. WHEN a study streak is broken, THE System SHALL display a notification informing the user
5. THE System SHALL display current streak and total achievements in the system tray tooltip
6. THE Statistics_Dashboard SHALL display all earned achievements with unlock dates
7. THE Gamification_Engine SHALL include at least 20 different achievement types

### Requirement 11: Focus Score Calculation

**User Story:** As a student, I want to see a focus score that reflects the quality of my study sessions, so that I can understand how well I'm maintaining concentration.

#### Acceptance Criteria

1. THE System SHALL calculate a focus score for each study session based on duration, distraction attempts, and break adherence
2. THE Focus_Score SHALL range from 0 to 100, where 100 represents perfect focus
3. THE Focus_Score SHALL decrease by 5 points for each distraction attempt
4. THE Focus_Score SHALL increase by bonus points for sessions longer than 45 minutes
5. THE Focus_Score SHALL increase by bonus points for completing wellness reminders
6. THE Statistics_Dashboard SHALL display average focus scores over time
7. THE Statistics_Dashboard SHALL display focus score trends by subject

### Requirement 12: Advanced Study Statistics

**User Story:** As a student, I want to see detailed statistics about my study patterns, so that I can identify when and how I learn most effectively.

#### Acceptance Criteria

1. THE Statistics_Dashboard SHALL display total study time by subject for 7, 30, and 90 day periods
2. THE Statistics_Dashboard SHALL display study time by day of week to identify most productive days
3. THE Statistics_Dashboard SHALL display study time by hour of day to identify peak productivity hours
4. THE Statistics_Dashboard SHALL display distraction attempts over time with breakdown by type (app vs website)
5. THE Statistics_Dashboard SHALL display wellness reminder completion rates
6. THE Statistics_Dashboard SHALL display focus score trends over time
7. THE Statistics_Dashboard SHALL display achievement progress and earned badges
8. THE Statistics_Dashboard SHALL display study streak history with longest streak
9. THE Statistics_Dashboard SHALL display goal achievement rates
10. THE System SHALL allow users to export statistics as CSV with all tracked metrics

### Requirement 13: Session Management

**User Story:** As a student, I want to manually start and end study sessions, so that I have control over when the system is actively tracking.

#### Acceptance Criteria

1. THE System SHALL provide a "Start Study Session" action in the system tray menu
2. THE System SHALL provide an "End Study Session" action in the system tray menu
3. WHEN a study session is manually started, THE System SHALL prompt for subject and topic selection
4. WHEN a study session is active, THE System tray icon SHALL change color to indicate active studying
5. WHEN a study session is manually started, THE Distraction_Blocker SHALL activate if configured
6. WHEN a study session is ended, THE System SHALL display a session summary with duration, focus score, and distractions avoided
7. WHERE a learning platform is detected, THE System SHALL automatically start a study session if none is active

### Requirement 14: Configuration UI Enhancements

**User Story:** As a student, I want an enhanced configuration interface for all new features, so that I can easily customize the study assistant to my needs.

#### Acceptance Criteria

1. THE System SHALL add a "Study Tracking" tab to the configuration GUI for managing subjects and topics
2. THE System SHALL add a "Distraction Blocking" tab for managing blocklists and blocking behavior
3. THE System SHALL add a "Wellness" tab for configuring break reminder intervals and types
4. THE System SHALL add a "Goals & Gamification" tab for setting study goals and viewing achievements
5. THE System SHALL provide visual indicators of configuration validation errors
6. THE System SHALL save all configuration changes to config.json in real-time
7. THE System SHALL allow import and export of configuration profiles including all study assistant settings

### Requirement 15: Enhanced System Tray Integration

**User Story:** As a student, I want quick access to study session controls and status from the system tray, so that I can manage my studying without opening windows.

#### Acceptance Criteria

1. THE System tray tooltip SHALL display current session status, elapsed time, and active subject
2. THE System tray menu SHALL include "Start Study Session" with subject quick-select submenu
3. THE System tray menu SHALL include "End Study Session" when a session is active
4. THE System tray menu SHALL display current daily goal progress as a percentage
5. THE System tray menu SHALL display current study streak count
6. THE System tray icon SHALL use different colors for idle (grey), studying (green), break reminder (yellow), and error (red) states

### Requirement 16: Backwards Compatibility

**User Story:** As an existing user, I want all current Spotify coordination features to continue working, so that I don't lose functionality I rely on.

#### Acceptance Criteria

1. THE Media_Coordinator SHALL continue to pause Spotify when video content plays during study sessions
2. THE Media_Coordinator SHALL continue to offer the resume button when video pauses during study sessions
3. THE System SHALL continue to support all existing configuration options in config.json
4. THE System SHALL continue to log existing event types for backwards compatibility with analysis tools
5. WHERE new features are not configured, THE System SHALL behave identically to the previous version
6. THE System SHALL migrate existing statistics to the new schema without data loss

### Requirement 17: Privacy and Data Protection

**User Story:** As a student, I want my study data to remain private and local, so that my learning habits are not shared with third parties.

#### Acceptance Criteria

1. THE System SHALL store all study data locally in the application directory
2. THE System SHALL not transmit any data over the network
3. THE System SHALL not log website URLs or application window titles beyond checking against blocklists
4. THE System SHALL allow users to delete all stored statistics and reset the application
5. THE System SHALL include a privacy notice in the configuration GUI explaining what data is collected
6. THE System SHALL sanitize all exported data to remove potentially sensitive metadata

### Requirement 18: Performance Requirements

**User Story:** As a user, I want the system to remain lightweight and responsive, so that it doesn't slow down my computer during study sessions.

#### Acceptance Criteria

1. WHILE idle, THE System SHALL consume no more than 0.1% average CPU usage
2. WHILE actively monitoring, THE System SHALL consume no more than 1% average CPU usage
3. THE System SHALL consume no more than 100 MB of memory during normal operation
4. WHEN checking for blocked applications, THE Distraction_Blocker SHALL complete checks within 500 milliseconds
5. WHEN displaying notifications, THE System SHALL render them within 200 milliseconds
6. THE Statistics_Dashboard SHALL generate and display within 2 seconds for 90-day periods

### Requirement 19: Error Handling and Recovery

**User Story:** As a user, I want the system to handle errors gracefully, so that temporary issues don't disrupt my study sessions.

#### Acceptance Criteria

1. IF the SMTC API becomes unavailable, THEN THE System SHALL log an error and continue attempting reconnection every 10 seconds
2. IF the statistics database becomes corrupted, THEN THE System SHALL rebuild it from the events log
3. IF the distraction blocker fails to modify the hosts file, THEN THE System SHALL display an error notification and continue operating without blocking
4. IF a study session is interrupted by application crash, THEN THE System SHALL recover the session data on restart and prompt for confirmation
5. THE System SHALL log all errors to the log file with full context for debugging
6. THE System SHALL never lose more than 5 minutes of study time data due to crashes

### Requirement 20: Localization Support

**User Story:** As a non-English speaking student, I want the system to support my language, so that I can use it comfortably.

#### Acceptance Criteria

1. THE System SHALL support externalized string resources for UI text
2. THE System SHALL detect the Windows system language on first launch
3. THE System SHALL initially support English and Spanish languages
4. THE System SHALL allow users to change the interface language in configuration
5. THE Statistics_Dashboard SHALL display dates and times according to system locale
6. THE System SHALL provide documentation in all supported languages

