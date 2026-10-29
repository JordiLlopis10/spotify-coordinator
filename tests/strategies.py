"""Estrategias de hypothesis compartidas por varios tests."""
import string
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hypothesis import strategies as st

from config import (ANIMATION_TYPES, BUTTON_POSITIONS, HOTKEY_DND_MODES, LOG_LEVELS,
                    MAX_BUTTON_TEXT, MAX_DURATION_MS, MIN_DURATION_MS, AnimationSettings, Config,
                    THEMES, HotkeySettings, StatisticsSettings, UISettings, clean_button_text)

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
)
