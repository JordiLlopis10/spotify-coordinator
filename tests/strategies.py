"""Estrategias de hypothesis compartidas por varios tests."""
import string
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hypothesis import strategies as st

from config import (ANIMATION_TYPES, BUTTON_POSITIONS, HOTKEY_DND_MODES, LOG_LEVELS,
                    MAX_BUTTON_TEXT, MAX_DURATION_MS, MIN_DURATION_MS, AnimationSettings, Config,
                    THEMES, BREAK_KINDS, LIMITS, BlockingSettings, GoalsSettings,
                    HotkeySettings, StatisticsSettings, StudySettings, UISettings,
                    WellnessSettings, clean_button_text, clean_name)

positive = st.floats(min_value=1e-3, max_value=1e6, allow_nan=False, allow_infinity=False)
app_id = st.text(alphabet=string.ascii_lowercase + string.digits + "._-!", min_size=1,
                 max_size=30)

animations = st.builds(AnimationSettings,
                       type=st.sampled_from(ANIMATION_TYPES),
                       duration_ms=st.integers(MIN_DURATION_MS, MAX_DURATION_MS),
                       enabled=st.booleans())

hotkey_texts = st.sampled_from(["", "ctrl+alt+s", "ctrl+shift+f9", "alt+win+d", "ctrl+alt+,",
                                "ctrl+alt+shift+pageup"])
hotkey_settings = st.builds(HotkeySettings, config=hotkey_texts, dnd=hotkey_texts,
                            dnd_mode=st.sampled_from(HOTKEY_DND_MODES)).filter(
    lambda h: not h.dnd or h.dnd != h.config)

# ---- v2.0 -----------------------------------------------------------------------------------
def limited(key):
    return st.integers(*LIMITS[key])


names = st.text(alphabet=string.ascii_letters + string.digits + " áéíóúñÁ-", min_size=1,
                max_size=20).map(clean_name).filter(lambda n: n is not None)


def _unique_casefold(items):
    seen, out = set(), []
    for name, value in items:
        if name.casefold() not in seen:
            seen.add(name.casefold())
            out.append((name, value))
    return tuple(out)


subjects = st.lists(st.tuples(names, st.lists(names, max_size=4, unique=True).map(tuple)),
                    max_size=5).map(_unique_casefold)
domains = st.from_regex(r"\A(\*\.)?[a-z0-9]{1,10}(\.[a-z0-9]{1,8}){1,2}\Z")
exes = st.from_regex(r"\A[a-z0-9_-]{1,20}\.exe\Z")

study_settings = st.builds(
    StudySettings, enabled=st.booleans(), subjects=subjects,
    custom_platforms=st.lists(names, max_size=3, unique=True).map(tuple),
    auto_start=st.booleans(), prompt_timeout_seconds=limited("prompt_timeout_seconds"),
    auto_end_minutes=limited("auto_end_minutes"))
blocking_settings = st.builds(
    BlockingSettings, enabled=st.booleans(),
    apps=st.lists(exes, max_size=4, unique=True).map(tuple),
    websites=st.lists(domains, max_size=4, unique=True).map(tuple),
    block_websites=st.booleans(), check_seconds=limited("check_seconds"))
wellness_settings = st.builds(
    WellnessSettings, enabled=st.booleans(),
    **{f"{k}_enabled": st.booleans() for k in BREAK_KINDS},
    **{f"{k}_minutes": limited(f"{k}_minutes") for k in BREAK_KINDS},
    **{f"{k}_snooze_minutes": limited("snooze_minutes") for k in BREAK_KINDS})
goals_settings = st.builds(
    GoalsSettings, daily_minutes=limited("daily_minutes"),
    weekly_subject_minutes=st.lists(st.tuples(names, limited("weekly_minutes")),
                                    max_size=4).map(_unique_casefold),
    streak_minimum_minutes=limited("streak_minimum_minutes"))

# Cualquier Config válida
configs = st.builds(
    Config,
    wait_seconds=positive,
    debounce_seconds=positive,
    button_timeout_seconds=positive,
    poll_seconds=positive,
    video_apps=st.lists(app_id, min_size=1, max_size=5, unique=True).map(tuple),
    spotify_app=app_id,
    button_text=st.text(max_size=MAX_BUTTON_TEXT).filter(clean_button_text),
    ui=st.builds(UISettings, button_position=st.sampled_from(BUTTON_POSITIONS),
                 animation=animations, theme=st.sampled_from(THEMES)),
    statistics=st.builds(StatisticsSettings, enabled=st.booleans(),
                         retention_days=st.integers(1, 3650), auto_cleanup=st.booleans()),
    system_tray=st.booleans(),
    show_notifications=st.booleans(),
    log_level=st.sampled_from(LOG_LEVELS),
    hotkeys=hotkey_settings,
    study=study_settings,
    blocking=blocking_settings,
    wellness=wellness_settings,
    goals=goals_settings,
)
