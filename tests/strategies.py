"""Estrategias de hypothesis compartidas por varios tests."""
import string
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hypothesis import strategies as st

from config import (ANIMATION_TYPES, BUTTON_POSITIONS, LOG_LEVELS, MAX_DURATION_MS,
                    MIN_DURATION_MS, AnimationSettings, Config, StatisticsSettings, UISettings)

positive = st.floats(min_value=1e-3, max_value=1e6, allow_nan=False, allow_infinity=False)
app_id = st.text(alphabet=string.ascii_lowercase + string.digits + "._-!", min_size=1,
                 max_size=30)

animations = st.builds(AnimationSettings,
                       type=st.sampled_from(ANIMATION_TYPES),
                       duration_ms=st.integers(MIN_DURATION_MS, MAX_DURATION_MS),
                       enabled=st.booleans())

# Cualquier Config válida
configs = st.builds(
    Config,
    wait_seconds=positive,
    debounce_seconds=positive,
    button_timeout_seconds=positive,
    poll_seconds=positive,
    video_apps=st.lists(app_id, min_size=1, max_size=5).map(tuple),
    spotify_app=app_id,
    button_text=st.text(),
    ui=st.builds(UISettings, button_position=st.sampled_from(BUTTON_POSITIONS),
                 animation=animations),
    statistics=st.builds(StatisticsSettings, enabled=st.booleans(),
                         retention_days=st.integers(1, 3650), auto_cleanup=st.booleans()),
    system_tray=st.booleans(),
    show_notifications=st.booleans(),
    log_level=st.sampled_from(LOG_LEVELS),
)
