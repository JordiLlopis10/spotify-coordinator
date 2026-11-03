"""Estadísticas de uso: eventos en events.json (JSON Lines) y agregados en stats.db (SQLite).

events.json es la fuente de verdad; stats.db se recalcula entero a partir de él (agregar
es idempotente), así que si la base de datos se corrompe se recrea sin perder nada, y si
está bloqueada los resúmenes se calculan en memoria. Todo queda en local y solo se guarda
la metadata de ALLOWED_METADATA (nada de canciones ni datos personales).
"""
from __future__ import annotations

import csv
import io
import json
import logging
import math
import queue
import sqlite3
import threading
import time
from collections import Counter
from contextlib import closing
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Iterable

from i18n import _, format_number, language, page_strings
from storage import InterProcessLock, atomic_write_text

log = logging.getLogger("stats")

EVENTS_PATH = Path(__file__).with_name("events.json")
DB_PATH = Path(__file__).with_name("stats.db")
BATCH_SECONDS = 5.0
ALLOWED_METADATA: dict[str, type | tuple[type, ...]] = {
    "video_app": str,
    "decision_time": (int, float),
    "mode": str,
    # v2.0. Nunca URLs ni títulos de ventanas o vídeos: `target` es un dominio o un .exe.
    "session_id": str,
    "subject": str,
    "topic": str,
    "platform": str,
    "trigger": str,          # "auto", "manual", "recovered"
    "minutes": (int, float),
    "started_at": (int, float),  # inicio y fin reales de una sesión (el evento se registra
    "ended_at": (int, float),    # después: al recuperarla o al cerrarse sola)
    "focus_score": (int, float),
    "app_distractions": int,
    "website_distractions": int,
    "breaks_done": int,
    "breaks_missed": int,
    "kind": str,             # distracción: "app"/"website"; descanso: "eye"/"posture"/"hydration"
    "target": str,           # "discord.exe" o "reddit.com"
    "outcome": str,          # "done", "snoozed", "missed"
    "achievement": str,
    "goal": str,             # "daily" o "weekly:<asignatura>"
}
MAX_TEXT = 100  # longitud máxima de un valor de texto en la metadata
DASHBOARD_TEMPLATE = Path(__file__).with_name("dashboard_template.html")
DASHBOARD_RANGES = (7, 30, 90)  # periodos que se pueden elegir en la página
DASHBOARD_TOP_APPS = 5          # el resto se agrupa en "Otras"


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
    # v2.0: asistente de estudio (study_stats.py los agrega)
    STUDY_STARTED = "study_session_started"
    STUDY_ENDED = "study_session_ended"
    DISTRACTION_BLOCKED = "distraction_blocked"
    BREAK_SHOWN = "break_reminder_shown"
    BREAK_ANSWERED = "break_reminder_answered"
    ACHIEVEMENT_UNLOCKED = "achievement_unlocked"
    GOAL_ACHIEVED = "goal_achieved"


@dataclass(frozen=True)
class Event:
    timestamp: float  # time.time()
    event_type: EventType
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_json(self) -> str:
        return json.dumps({"timestamp": self.timestamp, "event_type": self.event_type.value,
                           "metadata": self.metadata}, ensure_ascii=False, allow_nan=False)

    @staticmethod
    def from_json(line: str) -> Event:
        """Inverso de to_json(); ValueError si la línea no es un evento válido."""
        data = json.loads(line)
        if not isinstance(data, dict):
            raise ValueError("El evento debe ser un objeto JSON")
        ts = data.get("timestamp")
        if isinstance(ts, bool) or not isinstance(ts, (int, float)) or not math.isfinite(ts):
            raise ValueError(f"timestamp inválido: {ts!r}")
        metadata = data.get("metadata", {})
        if not isinstance(metadata, dict):
            raise ValueError("metadata debe ser un objeto JSON")
        return Event(float(ts), EventType(data.get("event_type")), metadata)


def clean_metadata(metadata: dict[str, Any] | None) -> dict[str, Any]:
    """Solo claves de ALLOWED_METADATA con valores del tipo esperado (privacidad)."""
    clean: dict[str, Any] = {}
    for key, value in (metadata or {}).items():
        expected = ALLOWED_METADATA.get(key)
        if (expected is None or isinstance(value, bool) or not isinstance(value, expected)
                or (isinstance(value, float) and not math.isfinite(value))):
            log.debug("Metadata descartada: %s=%r", key, value)
            continue
        clean[key] = value[:MAX_TEXT] if isinstance(value, str) else value
    return clean


# ---- agregación (pura) ------------------------------------------------------
@dataclass
class DayStats:
    date: str  # "YYYY-MM-DD", hora local
    button_shows: int = 0
    accepts: int = 0
    dismissals: int = 0
    timeouts: int = 0
    total_active_seconds: float = 0.0  # vídeo reproduciéndose (video_started -> video_paused)
    video_app_usage: dict[str, int] = field(default_factory=dict)  # video_started por app
    decision_seconds: float = 0.0
    decisions: int = 0
    dnd_enabled: int = 0
    hourly_shows: list[int] = field(default_factory=lambda: [0] * 24)
    hourly_accepts: list[int] = field(default_factory=lambda: [0] * 24)


def aggregate_days(events: Iterable[Event]) -> dict[str, DayStats]:
    """Estadísticas por día local. Un intervalo de vídeo cuenta en el día en que empezó."""
    days: dict[str, DayStats] = {}
    playing: tuple[float, DayStats] | None = None
    for event in sorted(events, key=lambda e: e.timestamp):
        when = datetime.fromtimestamp(event.timestamp)
        key = when.date().isoformat()
        day = days.get(key)
        if day is None:
            day = days[key] = DayStats(key)
        kind, meta = event.event_type, event.metadata
        if kind is EventType.BUTTON_SHOWN:
            day.button_shows += 1
            day.hourly_shows[when.hour] += 1
        elif kind is EventType.BUTTON_ACCEPTED:
            day.accepts += 1
            day.hourly_accepts[when.hour] += 1
        elif kind is EventType.BUTTON_DISMISSED:
            day.dismissals += 1
        elif kind is EventType.BUTTON_TIMEOUT:
            day.timeouts += 1
        elif kind is EventType.DND_ENABLED:
            day.dnd_enabled += 1
        elif kind is EventType.VIDEO_STARTED:
            playing = (event.timestamp, day)
            app = meta.get("video_app")
            if isinstance(app, str):
                day.video_app_usage[app] = day.video_app_usage.get(app, 0) + 1
        elif kind is EventType.VIDEO_PAUSED and playing is not None:
            started, start_day = playing
            start_day.total_active_seconds += event.timestamp - started
            playing = None
        if kind in (EventType.BUTTON_ACCEPTED, EventType.BUTTON_DISMISSED):
            decision = meta.get("decision_time")
            if (isinstance(decision, (int, float)) and not isinstance(decision, bool)
                    and math.isfinite(decision) and decision >= 0):
                day.decision_seconds += decision
                day.decisions += 1
    return days


@dataclass(frozen=True)
class StatsSummary:
    total_button_shows: int
    total_accepts: int
    total_dismissals: int
    total_timeouts: int
    accept_rate: float                # accepts / (accepts + dismissals + timeouts), 0-1
    avg_decision_time_seconds: float  # de mostrar el botón a aceptar/descartar
    total_active_time_hours: float
    most_used_video_app: str | None   # None sin datos
    most_active_hour: int | None      # 0-23 (más botones mostrados); None sin datos
    dnd_usage_count: int


def summarize(days: Iterable[DayStats]) -> StatsSummary:
    days = list(days)
    shows = sum(d.button_shows for d in days)
    accepts = sum(d.accepts for d in days)
    dismissals = sum(d.dismissals for d in days)
    timeouts = sum(d.timeouts for d in days)
    decided = accepts + dismissals + timeouts
    decisions = sum(d.decisions for d in days)
    apps: Counter[str] = Counter()
    hours = [0] * 24
    for d in days:
        apps.update(d.video_app_usage)
        hours = [a + b for a, b in zip(hours, d.hourly_shows)]
    top_app = min(apps.items(), key=lambda kv: (-kv[1], kv[0]))[0] if apps else None
    return StatsSummary(
        total_button_shows=shows,
        total_accepts=accepts,
        total_dismissals=dismissals,
        total_timeouts=timeouts,
        accept_rate=accepts / decided if decided else 0.0,
        avg_decision_time_seconds=(sum(d.decision_seconds for d in days) / decisions
                                   if decisions else 0.0),
        total_active_time_hours=sum(d.total_active_seconds for d in days) / 3600,
        most_used_video_app=top_app,
        most_active_hour=hours.index(max(hours)) if max(hours) > 0 else None,
        dnd_usage_count=sum(d.dnd_enabled for d in days),
    )


def dashboard_range(by_date: dict[str, DayStats], today: date, days: int) -> dict[str, Any]:
    """Datos de la página para los últimos `days` días (hoy incluido).

    `daily` trae todos los días, también los vacíos, para que el eje del tiempo sea continuo.
    """
    dates = [(today - timedelta(days=days - 1 - i)).isoformat() for i in range(days)]
    stats = [by_date.get(d) or DayStats(d) for d in dates]
    apps: Counter[str] = Counter()
    for d in stats:
        apps.update(d.video_app_usage)
    ranked = sorted(apps.items(), key=lambda kv: (-kv[1], kv[0]))
    top = [list(kv) for kv in ranked[:DASHBOARD_TOP_APPS]]
    rest = sum(n for _, n in ranked[DASHBOARD_TOP_APPS:])
    return {
        "days": days,
        "summary": asdict(summarize(stats)),
        "daily": [{"date": d.date, "shows": d.button_shows, "accepts": d.accepts,
                   "dismissals": d.dismissals, "timeouts": d.timeouts,
                   "video_hours": round(d.total_active_seconds / 3600, 2)} for d in stats],
        "hours": [sum(d.hourly_shows[h] for d in stats) for h in range(24)],
        "apps": top + ([[_("Otras"), rest]] if rest else []),
    }


def format_summary(s: StatsSummary, days: int) -> str:
    """Resumen legible (un dato por línea) para diálogos."""
    hour = f"{s.most_active_hour}:00" if s.most_active_hour is not None else "—"
    return "\n".join([
        _("Últimos {days} días").format(days=days),
        "",
        _("Botones mostrados: {count}").format(count=s.total_button_shows),
        _("Aceptados: {accepts}   Descartados: {dismissals}   Sin respuesta: {timeouts}").format(
            accepts=s.total_accepts, dismissals=s.total_dismissals, timeouts=s.total_timeouts),
        _("Tasa de aceptación: {rate} %").format(rate=round(s.accept_rate * 100)),
        _("Tiempo medio de decisión: {seconds} s").format(
            seconds=format_number(s.avg_decision_time_seconds, 1)),
        _("Tiempo de vídeo: {hours} h").format(hours=format_number(s.total_active_time_hours, 1)),
        _("App de vídeo más usada: {app}").format(app=s.most_used_video_app or "—"),
        _("Hora más activa: {hour}").format(hour=hour),
        _("Veces en No molestar: {count}").format(count=s.dnd_usage_count),
    ])


# ---- SQLite -------------------------------------------------------------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS daily_stats (
    date TEXT PRIMARY KEY,
    button_shows INTEGER NOT NULL,
    accepts INTEGER NOT NULL,
    dismissals INTEGER NOT NULL,
    timeouts INTEGER NOT NULL,
    total_active_seconds REAL NOT NULL,
    video_app_usage TEXT NOT NULL,   -- JSON: {"chrome": 10, "firefox": 5}
    decision_seconds REAL NOT NULL,
    decisions INTEGER NOT NULL,
    dnd_enabled INTEGER NOT NULL,
    hourly_shows TEXT NOT NULL,      -- JSON: lista de 24 enteros
    hourly_accepts TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS hourly_patterns (
    hour INTEGER PRIMARY KEY,
    avg_shows REAL NOT NULL,
    avg_accepts REAL NOT NULL
);
"""
_COLUMNS = ("date", "button_shows", "accepts", "dismissals", "timeouts", "total_active_seconds",
            "video_app_usage", "decision_seconds", "decisions", "dnd_enabled", "hourly_shows",
            "hourly_accepts")
_JSON_COLUMNS = {"video_app_usage", "hourly_shows", "hourly_accepts"}


def _to_row(day: DayStats) -> tuple:
    return tuple(json.dumps(getattr(day, c), sort_keys=True) if c in _JSON_COLUMNS
                 else getattr(day, c) for c in _COLUMNS)


def _from_row(row: tuple) -> DayStats:
    return DayStats(**{c: json.loads(v) if c in _JSON_COLUMNS else v
                       for c, v in zip(_COLUMNS, row)})


class StatisticsManager:
    def __init__(self, events_file: Path = EVENTS_PATH, db_file: Path = DB_PATH,
                 enabled: bool = True, retention_days: int = 90, auto_cleanup: bool = True,
                 clock: Callable[[], float] = time.time) -> None:
        self._events_path = Path(events_file)
        self._db_path = Path(db_file)
        self._enabled = enabled
        self.retention_days = retention_days
        self.auto_cleanup = auto_cleanup
        self._clock = clock
        self._queue: queue.Queue[Event] = queue.Queue()
        self._log_lock = threading.Lock()    # timestamp + encolar, en orden
        self._file_lock = threading.RLock()  # events.json (añadir, leer, reescribir)
        self._shared_lock = InterProcessLock.for_file(self._events_path)  # y otros procesos
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._dashboard_key: tuple | None = None  # datos de la última página generada
        self._check_db()

    # ---- recogida -------------------------------------------------------
    @property
    def enabled(self) -> bool:
        return self._enabled

    def enable(self) -> None:
        self._enabled = True

    def disable(self) -> None:
        """Modo privacidad: no se registra nada nuevo (lo ya guardado se conserva)."""
        self._enabled = False

    def log_event(self, event_type: EventType, metadata: dict[str, Any] | None = None) -> None:
        """Encola el evento; se escribe en el siguiente lote. Seguro desde cualquier hilo."""
        if not self._enabled:
            return
        meta = clean_metadata(metadata)
        with self._log_lock:
            self._queue.put(Event(self._clock(), event_type, meta))

    def flush(self) -> None:
        """Escribe ya los eventos encolados."""
        with self._file_lock:
            try:
                with self._shared_lock:
                    self._flush_locked()
            except TimeoutError:  # se quedan en la cola para el siguiente lote
                log.warning("%s bloqueado por otro proceso; se escribirá después",
                            self._events_path.name)

    def _flush_locked(self) -> None:
        batch: list[Event] = []
        while True:
            try:
                batch.append(self._queue.get_nowait())
            except queue.Empty:
                break
        if not batch:
            return
        try:
            with open(self._events_path, "a", encoding="utf-8", newline="\n") as fh:
                fh.write("".join(e.to_json() + "\n" for e in batch))
        except OSError as exc:
            log.error("No se pudo escribir %s (%s); se pierden %d eventos",
                      self._events_path.name, exc, len(batch))

    def start(self) -> None:
        """Hilo de fondo: lotes cada BATCH_SECONDS y mantenimiento (limpieza + agregación)
        al arrancar y cada vez que cambia el día."""
        if self._thread is not None:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="stats", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self._thread is not None:
            self._stop.set()
            self._thread.join(timeout=5)
            self._thread = None
        self.flush()

    def _loop(self) -> None:
        last_day = None
        while True:
            today = date.fromtimestamp(self._clock())
            if today != last_day:
                last_day = today
                try:
                    if self.auto_cleanup:
                        self.clear_old_events(self.retention_days)
                    self.aggregate()
                except Exception:  # el hilo de fondo no debe morir
                    log.exception("Fallo en el mantenimiento de estadísticas")
            if self._stop.wait(BATCH_SECONDS):
                return
            self.flush()

    # ---- events.json ----------------------------------------------------
    def read_events(self) -> list[Event]:
        """Eventos guardados (incluye los encolados); las líneas inválidas se ignoran."""
        self.flush()
        with self._file_lock:
            try:
                lines = self._events_path.read_text(encoding="utf-8").splitlines()
            except FileNotFoundError:
                return []
            except OSError as exc:
                log.error("No se pudo leer %s (%s)", self._events_path.name, exc)
                return []
        events, bad = [], 0
        for line in lines:
            if not line.strip():
                continue
            try:
                events.append(Event.from_json(line))
            except ValueError:  # JSONDecodeError es ValueError
                bad += 1
        if bad:
            log.warning("%s: %d líneas inválidas ignoradas", self._events_path.name, bad)
        return events

    def clear_old_events(self, days: int = 90) -> int:
        """Borra los eventos de hace más de `days` días. Devuelve cuántos se borraron."""
        cutoff = self._clock() - days * 86400
        with self._file_lock, self._shared_lock:
            events = self.read_events()
            keep = [e for e in events if e.timestamp >= cutoff]
            removed = len(events) - len(keep)
            if removed:
                try:
                    atomic_write_text(self._events_path,
                                      "".join(e.to_json() + "\n" for e in keep))
                except OSError as exc:
                    log.error("No se pudo limpiar %s (%s)", self._events_path.name, exc)
                    return 0
                log.info("Borrados %d eventos de hace más de %d días", removed, days)
        return removed

    def delete_events(self, kinds: Iterable[EventType]) -> int:
        """Borra de events.json los eventos de esos tipos (p. ej. todos los de estudio). Devuelve
        cuántos. Con el mismo bloqueo entre procesos que la escritura de la app."""
        kinds = set(kinds)
        with self._file_lock, self._shared_lock:
            events = self.read_events()
            keep = [e for e in events if e.event_type not in kinds]
            removed = len(events) - len(keep)
            if removed:
                atomic_write_text(self._events_path, "".join(e.to_json() + "\n" for e in keep))
                log.info("Borrados %d eventos a petición del usuario", removed)
        self._dashboard_key = None
        return removed

    # ---- stats.db -------------------------------------------------------
    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._db_path, timeout=1.0)
        try:
            conn.executescript(SCHEMA)
        except sqlite3.Error:
            conn.close()
            raise
        return conn

    def _check_db(self) -> None:
        """Al arrancar: si stats.db está corrupta se aparta (.corrupt) y se crea de nuevo.

        No se pierde nada: se recalcula a partir de events.json.
        """
        try:
            with closing(self._connect()) as conn:
                result = conn.execute("PRAGMA quick_check").fetchone()
            if result is not None and result[0] == "ok":
                return
            reason = result[0] if result else "sin respuesta"
        except sqlite3.OperationalError as exc:
            if "locked" in str(exc):
                log.warning("stats.db bloqueada (%s); de momento solo events.json", exc)
                return
            reason = str(exc)
        except sqlite3.DatabaseError as exc:
            reason = str(exc)
        log.warning("stats.db dañada (%s); se recrea a partir de events.json", reason)
        try:
            self._db_path.replace(self._db_path.with_name(self._db_path.name + ".corrupt"))
            with closing(self._connect()):
                pass
        except (OSError, sqlite3.Error) as exc:
            log.error("No se pudo recrear stats.db (%s); solo events.json", exc)

    def aggregate(self) -> bool:
        """Recalcula stats.db desde events.json (idempotente). False si la BD no responde."""
        days = aggregate_days(self.read_events())
        rows = [_to_row(d) for d in sorted(days.values(), key=lambda d: d.date)]
        n = len(days) or 1
        hourly = [(h, sum(d.hourly_shows[h] for d in days.values()) / n,
                   sum(d.hourly_accepts[h] for d in days.values()) / n) for h in range(24)]
        try:
            with closing(self._connect()) as conn, conn:
                conn.execute("DELETE FROM daily_stats")
                conn.executemany(f"INSERT INTO daily_stats ({', '.join(_COLUMNS)}) "
                                 f"VALUES ({', '.join('?' * len(_COLUMNS))})", rows)
                conn.execute("DELETE FROM hourly_patterns")
                conn.executemany("INSERT INTO hourly_patterns VALUES (?, ?, ?)", hourly)
        except sqlite3.Error as exc:
            log.warning("stats.db no disponible (%s); solo se registran eventos", exc)
            return False
        return True

    def daily_stats(self, days: int = 30) -> list[DayStats]:
        """Días con datos dentro de los últimos `days` (hoy incluido), del más antiguo al
        más reciente. Lee stats.db; si no está disponible, calcula en memoria."""
        since = (date.fromtimestamp(self._clock()) - timedelta(days=days - 1)).isoformat()
        if self.aggregate():
            try:
                with closing(self._connect()) as conn:
                    rows = conn.execute(f"SELECT {', '.join(_COLUMNS)} FROM daily_stats "
                                        "WHERE date >= ? ORDER BY date", (since,)).fetchall()
                return [_from_row(r) for r in rows]
            except sqlite3.Error as exc:
                log.warning("No se pudo leer stats.db (%s); calculo en memoria", exc)
        computed = aggregate_days(self.read_events())
        return sorted((d for d in computed.values() if d.date >= since), key=lambda d: d.date)

    def get_summary(self, days: int = 30) -> StatsSummary:
        return summarize(self.daily_stats(days))

    # ---- exportación ----------------------------------------------------
    def export_csv(self, output_path: Path | str, days: int = 30) -> None:
        """Un día por fila. Propaga OSError (la interfaz ofrece elegir otra ruta)."""
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow(["date", "button_shows", "accepts", "dismissals", "timeouts",
                         "active_minutes", "avg_decision_seconds", "dnd_enabled",
                         "video_app_usage"])
        for d in self.daily_stats(days):
            writer.writerow([d.date, d.button_shows, d.accepts, d.dismissals, d.timeouts,
                             round(d.total_active_seconds / 60, 1),
                             round(d.decision_seconds / d.decisions, 2) if d.decisions else "",
                             d.dnd_enabled, json.dumps(d.video_app_usage, sort_keys=True)])
        atomic_write_text(Path(output_path), buf.getvalue())

    def track_dnd(self, dnd: Any) -> None:
        """Registra dnd_enabled/dnd_disabled (con el modo) escuchando a un DoNotDisturbManager."""
        last_mode: list[str] = []

        def listener(state: Any) -> None:
            if state is not None:
                last_mode[:] = [state.mode.value]
                self.log_event(EventType.DND_ENABLED, {"mode": state.mode.value})
            else:
                self.log_event(EventType.DND_DISABLED,
                               {"mode": last_mode[0]} if last_mode else {})

        dnd.add_listener(listener)

    def generate_html_dashboard(self, output_path: Path | str, days: int = 30,
                                theme: str = "dark", study: Any = None) -> bool:
        """Página autónoma (dashboard_template.html): gráficos en SVG dibujados por la propia
        página, sin librerías ni nada que descargar. Los datos van incrustados para los
        periodos de DASHBOARD_RANGES (más `days`, que es el que se ve al abrirla). `theme` es el
        tema con el que abre (el de la configuración; el botón de la página lo cambia solo ahí).
        `study`: la configuración (Config) si el asistente de estudio está activado, para la
        pestaña Estudio (también sale si ya hay datos de estudio).

        Si nada cambió desde la última vez (mismos eventos, día, periodo y plantilla) y la
        página sigue ahí, no se vuelve a generar. Devuelve True si se escribió.
        """
        output_path = Path(output_path)
        goals = study.goals if study is not None else None
        key = (output_path.resolve(), days, theme, goals, study is not None, language(),
               self._events_signature(),
               date.fromtimestamp(self._clock()), DASHBOARD_TEMPLATE.stat().st_mtime_ns)
        if key == self._dashboard_key and output_path.exists():
            return False
        ranges = sorted({*DASHBOARD_RANGES, days})
        today = date.fromtimestamp(self._clock())
        by_date = {d.date: d for d in self.daily_stats(max(ranges))}
        data = {
            "generated": datetime.fromtimestamp(self._clock()).strftime("%Y-%m-%d %H:%M"),
            "default": days,
            "theme": theme,
            "ranges": {str(n): dashboard_range(by_date, today, n) for n in ranges},
            "i18n": page_strings(),  # idioma, formato de fechas y números, y textos
        }
        data["study"] = self._study_dashboard(today, ranges, study)
        payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
        template = DASHBOARD_TEMPLATE.read_text(encoding="utf-8")
        atomic_write_text(output_path, template.replace("/*__DATA__*/null", payload, 1))
        self._dashboard_key = key
        return True

    def _study_dashboard(self, today: date, ranges: list[int], cfg: Any) -> dict[str, Any] | None:
        """Datos de la pestaña Estudio, o None si no hay estudio (ni activado ni datos)."""
        from gamification import ACHIEVEMENTS, unlocked
        from study_stats import STUDY_EVENTS, dashboard_study, events_for_subject, history_items

        events = self.read_events()
        if cfg is None and not any(e.event_type in STUDY_EVENTS for e in events):
            return None
        g = cfg.goals if cfg is not None else None
        daily_goal = g.daily_minutes if g else 0
        minimum = g.streak_minimum_minutes if g else 30
        weekly = g.weekly_subject_minutes if g else ()
        when, _history = unlocked(history_items(events), minimum, daily_goal)
        study_ranges = {str(n): dashboard_study(events, today, n, daily_goal, minimum, weekly)
                        for n in ranges}
        by_subject = {}  # filtro por asignatura: las del periodo más largo, de más a menos tiempo
        for name, _minutes, _topics in study_ranges[str(max(ranges))]["subjects"]:
            only = events_for_subject(events, name)
            goals = [(s, m) for s, m in weekly if s == name]
            by_subject[name] = {str(n): dashboard_study(only, today, n, 0, minimum, goals)
                                for n in ranges}
        return {
            "ranges": study_ranges,
            "subjects": by_subject,
            "achievements": [{"id": a.id, "title": _(a.title), "description": _(a.description),
                              "icon": a.icon, "unlocked_at": when.get(a.id)} for a in ACHIEVEMENTS],
        }

    def _events_signature(self) -> tuple[int, int] | None:
        """(mtime, tamaño) de events.json tras escribir lo encolado; None si no existe."""
        self.flush()
        try:
            st = self._events_path.stat()
        except OSError:
            return None
        return st.st_mtime_ns, st.st_size
