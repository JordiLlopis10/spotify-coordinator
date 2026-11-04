# Spotify Coordinator

Para estudiar con vídeos en Windows. Vigila las sesiones multimedia de Windows (SMTC):

- **Spotify y el vídeo.** Cuando empieza un vídeo en el navegador, pausa Spotify. Cuando el vídeo
  lleva un momento en pausa, muestra un botón flotante **▶ Reanudar Spotify** (con la canción
  debajo). Al pulsarlo vuelve la música; con la **✕** se descarta; si el vídeo vuelve a sonar,
  el botón se va y Spotify se pausa solo.
- **Asistente de estudio** (opcional, desde la v2.0). Detecta tus clases (The Big School, Moodle,
  Canvas, Udemy, Coursera, Zoom, Teams…), te pregunta la asignatura y cuenta el tiempo. Durante
  las sesiones puede bloquear programas y webs que distraen y recordarte descansar. Lleva
  objetivos, rachas, 27 logros y un dashboard de estadísticas.

**Cómo se usa todo, paso a paso: [GUIA.md](GUIA.md).** · *English: [README.en.md](README.en.md),
[GUIDE.md](GUIDE.md).*

## Instalación (Windows 10/11, Python 3.9–3.13)

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
```

La ventana de configuración usa Edge WebView2, que viene con Windows 10/11 (si faltara, se
abre una ventana clásica con las opciones básicas).

## Arrancar

```powershell
run.bat            # con consola y logs (añade --debug para más detalle)
run_silent.bat     # sin consola (pythonw); logs en spotify_coordinator.log
```

Acceso directo en el escritorio («Spotify Coordinator», con el icono de la app):

```powershell
.\.venv\Scripts\python install_startup.py --desktop            # crear
.\.venv\Scripts\python install_startup.py --desktop --remove   # quitar
```

Arrancar con Windows (acceso directo en la carpeta Inicio):

```powershell
.\.venv\Scripts\python install_startup.py            # activar
.\.venv\Scripts\python install_startup.py --remove   # desactivar
```

Solo puede haber una copia en marcha: si abres el acceso directo con la app ya abierta, te
avisa de que está en la bandeja. Para cerrarla: icono de la bandeja → **Salir**.

## Uso en resumen

- **Icono de la bandeja**: verde = vigilando o estudiando, gris = asistente activado sin sesión,
  amarillo = No molestar o un descanso esperando, rojo = error (reintenta solo cada 10 s).
  Menú: No molestar, empezar y terminar sesiones de estudio, «Hoy» y «Racha»,
  Configuración…, Estadísticas… y Salir.
- **No molestar**: sin botón durante un rato (hasta que termine el vídeo, 15/30/60 min, otra
  duración u hora). Desde la bandeja, con clic derecho en el botón o con un atajo. Sobrevive a
  reiniciar la app.
- **Juegos**: con un juego u otro programa a pantalla completa delante no sale ninguna ventana
  encima; los avisos esperan a que termines (los navegadores no cuentan).
- **Idioma**: español o inglés en toda la app (bandeja, avisos, ventanas y dashboard). Por
  defecto, el de Windows; se cambia en Configuración → General → Idioma, sin reiniciar.
- **Configuración**: Ctrl+Alt+S o bandeja → Configuración…, con el mismo estilo que el
  dashboard. Secciones: General, Estudio, Bloqueo, Bienestar, Objetivos, Tiempos, Animación,
  Aplicaciones, Estadísticas, Avanzado y Privacidad. Los errores se marcan al escribir y los
  cambios se aplican sin reiniciar (la app relee `config.json` cada segundo; editarlo a mano
  también vale).
- **Estadísticas**: bandeja → Estadísticas… abre el dashboard (7, 30 o 90 días; pestañas Estudio
  y Spotify; filtro por asignatura; cada gráfico con tooltips y vista de tabla).

Todo lo del asistente de estudio (sesiones, asignaturas, bloqueo con el permiso de Windows y
cómo quitarlo, descansos, objetivos, logros, dashboard, privacidad y problemas frecuentes) está
en la **[guía de uso](GUIA.md)**.

## Configuración (`config.json`)

### Spotify, botón y app

| Clave | Por defecto | Significado |
|---|---|---|
| `wait_seconds` | 1 (en config.json) | segundos de pausa antes de mostrar el botón |
| `debounce_seconds` | 1 | cambios de estado más cortos se ignoran |
| `button_timeout_seconds` | 60 | autocierre del botón sin interacción (mover el ratón por encima lo reinicia) |
| `poll_seconds` | 1 | sondeo de respaldo (el trabajo real lo hacen los eventos) |
| `video_apps` | chrome, msedge, firefox | apps que cuentan como "vídeo" (nombre o app id completo) |
| `spotify_app` | spotify | nombre de la app de Spotify |
| `button_text` | ▶ Reanudar Spotify | texto del botón (una línea, hasta 60 caracteres) |
| `ui.button_position` | bottom_left | `bottom_left`, `bottom_right`, `top_left`, `top_right` |
| `ui.theme` | dark | `dark` o `light`: ventana de configuración, diálogos y dashboard |
| `ui.language` | auto | `auto` (el idioma de Windows), `es` o `en`: toda la app |
| `ui.animation.type` | fade_slide | `none`, `fade`, `slide`, `fade_slide` |
| `ui.animation.duration_ms` | 300 | de 100 a 2000 |
| `ui.animation.enabled` | true | false = aparece y desaparece sin animar |
| `statistics.enabled` | true | false = no se registra nada nuevo |
| `statistics.retention_days` | 90 | días que se conservan los eventos |
| `statistics.auto_cleanup` | true | borrar solos los eventos más antiguos |
| `system_tray` | true | icono en la bandeja |
| `show_notifications` | true | notificaciones de la bandeja |
| `log_level` | INFO | `DEBUG`, `INFO`, `WARNING`, `ERROR` (`--debug` manda) |
| `hotkeys.config` | ctrl+alt+s | abrir la configuración (vacío = sin atajo) |
| `hotkeys.dnd` | (vacío) | activar/desactivar No molestar, p. ej. `ctrl+alt+d` |
| `hotkeys.dnd_mode` | session | modo del atajo: `session`, `timed_15`, `timed_30`, `timed_60` |

### Asistente de estudio (v2.0)

| Clave | Por defecto | Significado |
|---|---|---|
| `study.enabled` | false | el asistente entero (apagado = la app de siempre) |
| `study.subjects` | {} | asignaturas con sus temas: `{"Matemáticas": ["Derivadas"]}` (hasta 60 caracteres cada nombre) |
| `study.custom_platforms` | [] | palabras del título de tu campus, si no se detecta solo |
| `study.auto_start` | true | preguntar la asignatura y empezar al detectar una clase |
| `study.prompt_timeout_seconds` | 30 | de 5 a 300; sin respuesta, la sesión es «Sin categoría» |
| `study.auto_end_minutes` | 15 | de 1 a 240; una sesión automática sin clase este tiempo termina |
| `blocking.enabled` | false | bloquear distracciones durante las sesiones |
| `blocking.apps` | [] | programas a cerrar: `["discord.exe"]` |
| `blocking.check_seconds` | 2 | de 1 a 30; cada cuánto se miran los programas abiertos |
| `blocking.block_websites` | false | bloquear webs (necesita el permiso, ver la guía) |
| `blocking.websites` | [] | dominios: `["youtube.com", "*.reddit.com"]` |
| `wellness.enabled` | true | recordatorios de descanso durante las sesiones |
| `wellness.eye_enabled` / `eye_minutes` / `eye_snooze_minutes` | true / 20 / 5 | vista (cada 5-60 min) |
| `wellness.posture_enabled` / `posture_minutes` / `posture_snooze_minutes` | true / 45 / 10 | postura (cada 15-120 min) |
| `wellness.hydration_enabled` / `hydration_minutes` / `hydration_snooze_minutes` | true / 60 / 15 | agua (cada 30-180 min); posponer, de 1 a 60 min |
| `goals.daily_minutes` | 0 | objetivo diario en minutos (0 = sin objetivo; hasta 1440) |
| `goals.weekly_subject_minutes` | {} | objetivo semanal por asignatura: `{"Matemáticas": 300}` |
| `goals.streak_minimum_minutes` | 30 | de 1 a 600; mínimo de un día para que cuente en la racha |

Un `config.json` de una versión anterior sigue valiendo: lo que falta toma el valor por
defecto y no se reescribe hasta que guardes desde la ventana. Una clave con un valor no válido
usa su valor por defecto (se explica en el log). Si el fichero entero está dañado (no es JSON),
se copia a `config.json.bak`, se crea uno nuevo por defecto y se avisa con la línea y columna
del error.

Las sesiones multimedia detectadas se listan en el log al arrancar. Se compara con el nombre
de la app, no con un trozo: `msedge` reconoce a Edge pero no a `msedgewebview2.exe` (lo usan
Widgets, Outlook...). Firefox instalado con el instalador normal se presenta con un código
(p. ej. `308046B0AF4A39CB`) que se lee del registro, así que `firefox` basta. Para otra app,
copia a `video_apps` su nombre (`vlc`) o el app id tal como sale en el log.

Si un atajo ya lo usa otro programa, la bandeja avisa y se puede cambiar en Configuración →
Avanzado.

## Privacidad

- Todo se guarda en la carpeta de la app y la app no se conecta a internet: `config.json`,
  `dnd_state.json`, `events.json`, `stats.db`, `study_state.json` (la sesión en marcha),
  `spotify_coordinator.log` y `estadisticas.html` (el dashboard: lleva los datos y los gráficos
  dentro, no descarga ni envía nada).
- De Spotify y el vídeo se guarda la hora de cada evento, qué app de vídeo era (`chrome`),
  cuánto tardaste en decidir y el modo de No molestar. De las sesiones de estudio, asignatura,
  tema, plataforma, inicio y fin, enfoque, distracciones y descansos. De cada distracción, solo
  el programa (`discord.exe`) o el dominio (`reddit.com`).
- Nunca se guardan títulos de vídeos o de pestañas, direcciones completas ni la canción (se
  muestra en el botón pero no se guarda ni se escribe en el log).
- Configuración → Privacidad: exportar las sesiones a CSV, borrar los datos de estudio (lo de
  Spotify se queda) y exportar o importar el perfil. Para borrarlo todo: cierra la app y elimina
  `events.json`, `stats.db` y `study_state.json`.
- Los textos de `config.json` se validan: app ids, nombres y texto del botón de una sola línea
  (un salto de línea podría escribir líneas falsas en el log); si no valen, se usa el valor por
  defecto.
- El bloqueo de webs usa una tarea programada con permisos que solo puede escribir la lista de
  webs en el fichero hosts. Se instala y se quita desde Configuración → Bloqueo; los detalles,
  en la [guía](GUIA.md#el-permiso-para-bloquear-webs).

## Notas

- Con varias pestañas reproduciendo, se usa la sesión "actual" que indica Windows.
- Si no hay sesión de Spotify abierta, no se muestra el botón.
- Si al arrancar suenan vídeo y Spotify a la vez, se pausa Spotify.
- Consumo medido: en reposo, alrededor del 0,01 % de la CPU y ~60 MB de memoria; con una sesión
  y el bloqueo activos, alrededor del 0,05 %. Cada comprobación de programas tarda ~10 ms y el
  dashboard de 90 días se genera en menos de medio segundo.

## Tests

```powershell
.\.venv\Scripts\python -m pytest -q                       # todos
.\.venv\Scripts\python -m pytest -q -m "not visual and not e2e"   # rápido: sin capturas ni la app entera
.\.venv\Scripts\python -m pytest -q --cov                 # con informe de cobertura
```

Algunos tests abren ventanas reales un momento (el botón arriba a la derecha, la ventana de
configuración, un icono en la bandeja), pulsan atajos poco usados (Ctrl+Alt+Mayús+F22/F23/F24)
y cierran una copia de `ping.exe` para probar el bloqueo: mejor no tocar el ratón ni el teclado
mientras se ejecutan. `visual` compara capturas de pantalla y abre páginas en Chrome headless, y
`e2e` arranca la app entera con los controles multimedia simulados. Los tests nunca tocan el
fichero hosts del sistema ni la tarea del permiso (usan un hosts temporal y una tarea de prueba).
Las capturas de referencia están en `tests/visual/` (`UPDATE_VISUAL=1` las regenera si cambias
el aspecto del botón a propósito).
