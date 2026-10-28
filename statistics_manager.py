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
from string import Template
from typing import Any, Callable, Iterable

from storage import atomic_write_text

log = logging.getLogger("stats")

EVENTS_PATH = Path(__file__).with_name("events.json")
DB_PATH = Path(__file__).with_name("stats.db")
BATCH_SECONDS = 5.0
ALLOWED_METADATA: dict[str, type | tuple[type, ...]] = {
    "video_app": str,
    "decision_time": (int, float),
    "mode": str,
}
MAX_TEXT = 100  # longitud máxima de un valor de texto en la metadata
CHART_JS = "https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"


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


def format_summary(s: StatsSummary, days: int) -> str:
    """Resumen legible (un dato por línea) para diálogos."""
    hour = f"{s.most_active_hour}:00" if s.most_active_hour is not None else "—"
    return "\n".join([
        f"Últimos {days} días",
        "",
        f"Botones mostrados: {s.total_button_shows}",
        f"Aceptados: {s.total_accepts}   Descartados: {s.total_dismissals}   "
        f"Sin respuesta: {s.total_timeouts}",
        f"Tasa de aceptación: {s.accept_rate * 100:.0f} %",
        f"Tiempo medio de decisión: {s.avg_decision_time_seconds:.1f} s",
        f"Tiempo de vídeo: {s.total_active_time_hours:.1f} h",
        f"App de vídeo más usada: {s.most_used_video_app or '—'}",
        f"Hora más activa: {hour}",
        f"Veces en No molestar: {s.dnd_usage_count}",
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
        with self._file_lock:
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

    def generate_html_dashboard(self, output_path: Path | str, days: int = 30) -> bool:
        """Página autónoma con Chart.js (CDN). Los datos van incrustados: no se envía nada.

        Si nada cambió desde la última vez (mismos eventos, día y periodo) y la página sigue
        ahí, no se vuelve a generar. Devuelve True si se escribió.
        """
        output_path = Path(output_path)
        key = (output_path.resolve(), days, self._events_signature(),
               date.fromtimestamp(self._clock()))
        if key == self._dashboard_key and output_path.exists():
            return False
        daily = self.daily_stats(days)
        summary = summarize(daily)
        hours = [sum(d.hourly_shows[h] for d in daily) for h in range(24)]
        data = {
            "days": days,
            "generated": datetime.fromtimestamp(self._clock()).strftime("%Y-%m-%d %H:%M"),
            "summary": asdict(summary),
            "daily": [{"date": d.date, "shows": d.button_shows, "accepts": d.accepts,
                       "dismissals": d.dismissals, "timeouts": d.timeouts} for d in daily],
            "hours": hours,
        }
        payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
        html = _DASHBOARD.substitute(chart_js=CHART_JS, data=payload)
        atomic_write_text(output_path, html)
        self._dashboard_key = key
        return True

    def _events_signature(self) -> tuple[int, int] | None:
        """(mtime, tamaño) de events.json tras escribir lo encolado; None si no existe."""
        self.flush()
        try:
            st = self._events_path.stat()
        except OSError:
            return None
        return st.st_mtime_ns, st.st_size


_DASHBOARD = Template("""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Spotify Coordinator · Estadísticas</title>
<script src="$chart_js"></script>
<style>
  :root { --bg: #f6f6f4; --card: #fff; --fg: #191414; --muted: #6a6a6a; --line: #e2e2de; }
  @media (prefers-color-scheme: dark) {
    :root { --bg: #121212; --card: #1e1e1e; --fg: #f1f1f1; --muted: #a7a7a7; --line: #333; }
  }
  body { margin: 0; padding: 24px 16px; background: var(--bg); color: var(--fg);
         font: 15px/1.45 "Segoe UI", system-ui, sans-serif; }
  main { max-width: 960px; margin: 0 auto; }
  h1 { font-size: 22px; margin: 0 0 4px; }
  .sub { color: var(--muted); margin: 0 0 20px; }
  .tiles { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 12px; }
  .tile, .chart { background: var(--card); border: 1px solid var(--line); border-radius: 10px; }
  .tile { padding: 12px 14px; }
  .tile b { display: block; font-size: 22px; font-variant-numeric: tabular-nums; }
  .tile span { color: var(--muted); font-size: 13px; }
  .chart { padding: 14px; margin-top: 16px; }
  .chart h2 { font-size: 15px; margin: 0 0 10px; }
  .empty { color: var(--muted); }
</style>
</head>
<body>
<main>
  <h1>Estadísticas de uso</h1>
  <p class="sub" id="sub"></p>
  <div class="tiles" id="tiles"></div>
  <div class="chart"><h2>Decisiones por día</h2><canvas id="daily" height="110"></canvas></div>
  <div class="chart"><h2>Botones mostrados por hora del día</h2><canvas id="hours" height="90"></canvas></div>
</main>
<script>
const DATA = $data;
const s = DATA.summary;
document.getElementById("sub").textContent =
  "Últimos " + DATA.days + " días · generado " + DATA.generated;
const tiles = [
  ["Botones mostrados", s.total_button_shows],
  ["Aceptados", s.total_accepts],
  ["Descartados", s.total_dismissals],
  ["Sin respuesta", s.total_timeouts],
  ["Tasa de aceptación", (s.accept_rate * 100).toFixed(0) + " %"],
  ["Decisión media", s.avg_decision_time_seconds.toFixed(1) + " s"],
  ["Tiempo de vídeo", s.total_active_time_hours.toFixed(1) + " h"],
  ["App de vídeo", s.most_used_video_app ?? "—"],
  ["Hora más activa", s.most_active_hour === null ? "—" : s.most_active_hour + ":00"],
  ["No molestar", s.dnd_usage_count],
];
const box = document.getElementById("tiles");
for (const [label, value] of tiles) {
  const el = document.createElement("div");
  el.className = "tile";
  const b = document.createElement("b"); b.textContent = value;
  const span = document.createElement("span"); span.textContent = label;
  el.append(b, span); box.append(el);
}
if (window.Chart) {
  const muted = getComputedStyle(document.body).getPropertyValue("--muted");
  Chart.defaults.color = muted;
  new Chart(document.getElementById("daily"), {
    type: "bar",
    data: { labels: DATA.daily.map(d => d.date), datasets: [
      { label: "Aceptados", data: DATA.daily.map(d => d.accepts), backgroundColor: "#1db954" },
      { label: "Descartados", data: DATA.daily.map(d => d.dismissals), backgroundColor: "#8a8a8a" },
      { label: "Sin respuesta", data: DATA.daily.map(d => d.timeouts), backgroundColor: "#c9c9c4" },
    ]},
    options: { scales: { x: { stacked: true }, y: { stacked: true, beginAtZero: true,
               ticks: { precision: 0 } } } },
  });
  new Chart(document.getElementById("hours"), {
    type: "bar",
    data: { labels: DATA.hours.map((_, h) => h + "h"),
            datasets: [{ label: "Botones mostrados", data: DATA.hours, backgroundColor: "#1db954" }] },
    options: { plugins: { legend: { display: false } },
               scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } },
  });
} else {
  for (const c of document.querySelectorAll(".chart")) {
    c.insertAdjacentHTML("beforeend", '<p class="empty">Gráficos no disponibles sin conexión.</p>');
  }
}
</script>
</body>
</html>
""")
