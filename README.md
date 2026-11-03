# Spotify ↔ vídeo de clase

Vigila las sesiones multimedia de Windows (SMTC). Cuando empieza un vídeo en el navegador,
pausa Spotify. Cuando el vídeo lleva `wait_seconds` en pausa, muestra un botón flotante
**▶ Reanudar Spotify** (abajo a la izquierda por defecto, siempre visible, con la canción
debajo). Al pulsarlo reanuda Spotify; con la **✕** se descarta sin reproducir; si el vídeo
vuelve a sonar, el botón se cierra y Spotify se pausa solo.

## Instalación (Windows 10/11, Python 3.9–3.13)

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
```

## Uso

```powershell
run.bat            # con consola y logs (añade --debug para más detalle)
run_silent.bat     # sin consola (pythonw); logs en spotify_coordinator.log
```

Arrancar con Windows (acceso directo en Startup, con pythonw):

```powershell
.\.venv\Scripts\python install_startup.py            # activar
.\.venv\Scripts\python install_startup.py --remove   # desactivar
```

Acceso directo en el escritorio («Spotify Coordinator», con el icono de la app):

```powershell
.\.venv\Scripts\python install_startup.py --desktop            # crear
.\.venv\Scripts\python install_startup.py --desktop --remove   # quitar
```

Solo puede haber una copia en marcha: si abres el acceso directo con la app ya abierta, te
avisa de que está en la bandeja. Para cerrarla: icono de la bandeja → **Salir**.

### Icono de la bandeja

Verde = vigilando, amarillo = No molestar, rojo = error (p. ej. los controles multimedia de
Windows no responden; la app reintenta sola cada 10 s). El tooltip dice cuánto queda de No
molestar. Menú: estado, Reanudar ahora, No molestar, Configuración…, Estadísticas… (abre el
dashboard) y Salir. Avisa con una notificación al cambiar de estado (se puede quitar).

### No molestar

Mientras está activo no aparece el botón (Spotify se sigue pausando al empezar un vídeo).
Se activa desde la bandeja, con **clic derecho en el botón** o con un atajo de teclado:

- **Hasta que termine el vídeo**: se apaga al cerrar la pestaña del vídeo (no al pausarlo).
- **15 minutos**, **30 minutos**, **1 hora**.
- **Otra duración…** (de 1 a 1440 minutos) y **Hasta las…** (acepta `18:30`, `9.05`, `18h`).

Se guarda en `dnd_state.json`: sobrevive a reiniciar la app.

### Ventana de configuración

Con **Ctrl+Alt+S**, desde la bandeja o con `.\.venv\Scripts\python settings_window.py`.
Tiene el mismo estilo que el dashboard (oscuro o claro, según «Tema de las ventanas») y seis
secciones: General, Tiempos, Animación (con vista previa del botón), Aplicaciones,
Estadísticas (resumen, abrir el dashboard, exportar CSV, borrar eventos antiguos) y Avanzado
(los atajos se graban pulsando la combinación). Los errores se marcan al escribir;
**Guardar** aplica y cierra, **Aplicar** aplica sin cerrar y **Restaurar valores por
defecto** no guarda hasta que pulses Guardar. Los cambios se aplican sin reiniciar (la app
relee `config.json` cada segundo; editarlo a mano también vale y, si está a medio escribir,
espera a que sea válido).

Usa Edge WebView2, que viene con Windows 10/11. Si no estuviera, se abre la ventana clásica
(`config_gui.py`), con las mismas opciones.

### Estadísticas

Se cuentan botones mostrados, aceptados, descartados y sin respuesta, el tiempo que tardas en
decidir, el tiempo de vídeo, la app más usada, la hora más activa y los usos de No molestar.
Bandeja → **Estadísticas…** abre el dashboard: una página con la tasa
de aceptación, las cifras clave y gráficos por día, por hora y por app, para los últimos 7, 30
o 90 días. Abre con el tema de la configuración (el botón de arriba a la derecha lo cambia en la
página), tooltips con el ratón o las flechas
del teclado, y cada gráfico se puede ver también como tabla.
En la pestaña Estadísticas de la configuración: exportar a CSV, guardar el dashboard donde
quieras y borrar los eventos más antiguos que el periodo de conservación.

## Configuración (`config.json`)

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

Un `config.json` de una versión anterior sigue valiendo: lo que falta toma el valor por
defecto y no se reescribe hasta que guardes desde la ventana. Una clave con un valor no válido
usa su valor por defecto (se explica en el log). Si el fichero entero está dañado (no es JSON),
se copia a `config.json.bak`, se crea uno nuevo por defecto y se avisa con la línea y columna
del error.

Las sesiones detectadas se listan en el log al arrancar. Se compara con el nombre
de la app, no con un trozo: `msedge` reconoce a Edge pero no a `msedgewebview2.exe` (lo usan
Widgets, Outlook...). Firefox instalado con el instalador normal se presenta con un código
(p. ej. `308046B0AF4A39CB`) que se lee del registro, así que `firefox` basta. Para otra app,
copia a `video_apps` su nombre (`vlc`) o el app id tal como sale en el log.

Si un atajo ya lo usa otro programa, la bandeja avisa y se puede cambiar en Configuración →
Avanzado.

## Privacidad

- Todo se guarda en la carpeta de la app: `config.json`, `dnd_state.json`, `events.json`,
  `stats.db`, `spotify_coordinator.log` y `estadisticas.html`. La app no se conecta a internet.
- Las estadísticas solo guardan la hora de cada evento, qué app de vídeo era (`chrome`), cuánto
  tardaste en decidir y el modo de No molestar. Nada de títulos de vídeos ni de canciones (la
  canción se muestra en el botón pero no se guarda ni se escribe en el log).
- `estadisticas.html` lleva los datos y los gráficos dentro: funciona sin internet y no descarga
  ni envía nada. Desactivar estadísticas: Configuración → Estadísticas (lo ya guardado
  se conserva). Para borrarlo todo: cierra la app y elimina `events.json` y `stats.db`.
- Los textos de `config.json` se validan: app ids y texto del botón de una sola línea (un salto
  de línea podría escribir líneas falsas en el log); si no valen, se usa el valor por defecto.

## Notas

- Con varias pestañas reproduciendo, se usa la sesión "actual" que indica Windows.
- Si no hay sesión de Spotify abierta, no se muestra el botón.
- Si al arrancar suenan vídeo y Spotify a la vez, se pausa Spotify.
- Consumo en reposo: alrededor del 0,05 % de la CPU y ~30 MB de memoria.

## Tests

```powershell
.\.venv\Scripts\python -m pytest -q                       # todos
.\.venv\Scripts\python -m pytest -q -m "not visual and not e2e"   # rápido: sin capturas ni la app entera
.\.venv\Scripts\python -m pytest -q --cov                 # con informe de cobertura
```

Algunos tests abren ventanas reales un momento (el botón arriba a la derecha, la ventana de
configuración, un icono en la bandeja) y pulsan atajos poco usados (Ctrl+Alt+Mayús+F22/F23/F24):
mejor no tocar el ratón ni el teclado mientras se ejecutan. `visual` compara capturas de
pantalla y `e2e` arranca la app entera con los controles multimedia simulados. Las capturas de referencia están en
`tests/visual/` (`UPDATE_VISUAL=1` las regenera si cambias el aspecto del botón a propósito).
