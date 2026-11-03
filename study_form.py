"""Formulario <-> secciones de la v2.0 (estudio, bloqueo, bienestar, objetivos).

Lo usan `config_gui.form_from_config` / `config_from_form`, que a su vez usa la ventana web.
Mismas convenciones que la v1: los números llegan como texto (admiten coma decimal o espacios),
las casillas como bool y las listas como listas. Los errores van a `errors[campo]`.
"""
from __future__ import annotations

from typing import Any

from i18n import N_, _

from config import (BREAK_KINDS, LIMITS, BlockingSettings, Config, GoalsSettings, StudySettings,
                    WellnessSettings, clean_domain, clean_exe, clean_name)

KEYS = (
    "study_enabled", "subjects", "custom_platforms", "auto_start", "prompt_timeout_seconds",
    "auto_end_minutes", "blocking_enabled", "blocked_apps", "blocked_websites", "block_websites",
    "check_seconds", "wellness_enabled",
    *(f"{kind}_{suffix}" for kind in BREAK_KINDS for suffix in ("enabled", "minutes",
                                                                 "snooze_minutes")),
    "daily_goal_minutes", "weekly_goals", "streak_minimum_minutes",
)


def form_from_config(cfg: Config) -> dict[str, Any]:
    s, b, w, g = cfg.study, cfg.blocking, cfg.wellness, cfg.goals
    return {
        "study_enabled": s.enabled,
        "subjects": [{"name": name, "topics": list(topics)} for name, topics in s.subjects],
        "custom_platforms": list(s.custom_platforms),
        "auto_start": s.auto_start,
        "prompt_timeout_seconds": str(s.prompt_timeout_seconds),
        "auto_end_minutes": str(s.auto_end_minutes),
        "blocking_enabled": b.enabled,
        "blocked_apps": list(b.apps),
        "blocked_websites": list(b.websites),
        "block_websites": b.block_websites,
        "check_seconds": str(b.check_seconds),
        "wellness_enabled": w.enabled,
        **{f"{kind}_enabled": getattr(w, f"{kind}_enabled") for kind in BREAK_KINDS},
        **{f"{kind}_minutes": str(w.interval(kind)) for kind in BREAK_KINDS},
        **{f"{kind}_snooze_minutes": str(w.snooze(kind)) for kind in BREAK_KINDS},
        "daily_goal_minutes": str(g.daily_minutes),
        "weekly_goals": [{"subject": name, "minutes": str(minutes)}
                         for name, minutes in g.weekly_subject_minutes],
        "streak_minimum_minutes": str(g.streak_minimum_minutes),
    }


def sections_from_form(form: dict[str, Any], errors: dict[str, str]) -> dict[str, Any] | None:
    """{"study": ..., "blocking": ..., "wellness": ..., "goals": ...}; None si hay errores
    (en ese caso ya están en `errors`)."""
    start = len(errors)

    def integer(key: str, limits: str | None = None) -> int:
        lo, hi = LIMITS[limits or key]
        try:
            value = int(str(form[key]).strip())
        except ValueError:
            errors[key] = _("Escribe un número entero")
            return lo
        if not lo <= value <= hi:
            errors[key] = _("Entre {min} y {max}").format(min=lo, max=hi)
        return value

    def names(key: str, clean, message: str) -> tuple[str, ...]:
        entries = [str(item) for item in form[key] if str(item).strip()]
        cleaned = [clean(item) for item in entries]
        if None in cleaned:
            bad = entries[cleaned.index(None)]
            errors[key] = _(message).format(name=bad.strip()[:40])
            return ()
        return tuple(dict.fromkeys(cleaned))

    # asignaturas y temas
    subjects: dict[str, tuple[str, ...]] = {}
    for entry in form["subjects"]:
        name = clean_name(entry.get("name", ""))
        if name is None:
            errors["subjects"] = _("Cada asignatura necesita un nombre de una línea (hasta 60 "
                                   "letras)")
            break
        if name.casefold() in {s.casefold() for s in subjects}:
            errors["subjects"] = _("«{name}» está repetida").format(name=name)
            break
        topics = [clean_name(t) for t in entry.get("topics", []) if str(t).strip()]
        if None in topics:
            errors["subjects"] = _("Hay un tema no válido en «{name}»").format(name=name)
            break
        subjects[name] = tuple(dict.fromkeys(topics))

    weekly: dict[str, int] = {}
    lo, hi = LIMITS["weekly_minutes"]
    for entry in form["weekly_goals"]:
        name = clean_name(entry.get("subject", ""))
        try:
            minutes = int(str(entry.get("minutes", "")).strip())
        except ValueError:
            minutes = -1
        if name is None or not lo <= minutes <= hi:
            errors["weekly_goals"] = _("Cada objetivo necesita asignatura y minutos (de {min} a "
                                       "{max})").format(min=lo, max=hi)
            break
        weekly[name] = minutes

    study = StudySettings(
        enabled=bool(form["study_enabled"]),
        subjects=tuple(subjects.items()),
        custom_platforms=names("custom_platforms", clean_name,
                               N_("«{name}» no es una palabra clave válida")),
        auto_start=bool(form["auto_start"]),
        prompt_timeout_seconds=integer("prompt_timeout_seconds"),
        auto_end_minutes=integer("auto_end_minutes"),
    )
    blocking = BlockingSettings(
        enabled=bool(form["blocking_enabled"]),
        apps=names("blocked_apps", clean_exe, N_("«{name}» no es un nombre de programa (.exe) "
                                                 "válido")),
        websites=names("blocked_websites", clean_domain,
                       N_("«{name}» no es un dominio válido (reddit.com)")),
        block_websites=bool(form["block_websites"]),
        check_seconds=integer("check_seconds"),
    )
    wellness = WellnessSettings(
        enabled=bool(form["wellness_enabled"]),
        **{f"{kind}_enabled": bool(form[f"{kind}_enabled"]) for kind in BREAK_KINDS},
        **{f"{kind}_minutes": integer(f"{kind}_minutes") for kind in BREAK_KINDS},
        **{f"{kind}_snooze_minutes": integer(f"{kind}_snooze_minutes", "snooze_minutes")
           for kind in BREAK_KINDS},
    )
    goals = GoalsSettings(
        daily_minutes=integer("daily_goal_minutes", "daily_minutes"),
        weekly_subject_minutes=tuple(weekly.items()),
        streak_minimum_minutes=integer("streak_minimum_minutes"),
    )
    if len(errors) > start:
        return None
    return {"study": study, "blocking": blocking, "wellness": wellness, "goals": goals}
