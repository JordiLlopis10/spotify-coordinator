# Spotify ↔ vídeo de clase

Vigila las sesiones multimedia de Windows (SMTC). Cuando el vídeo del navegador
lleva `wait_seconds` pausado/detenido, muestra un botón flotante **▶ Reanudar Spotify**
(abajo a la derecha, siempre visible). Al pulsarlo reanuda Spotify; con la **✕** se
descarta sin reproducir; si el vídeo vuelve a sonar, el botón se cierra y Spotify
se pausa solo.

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

## Configuración (`config.json`)

| Clave | Por defecto | Significado |
|---|---|---|
| `wait_seconds` | 1 (en config.json) | segundos de pausa antes de mostrar el botón |
| `debounce_seconds` | 1 | cambios de estado más cortos se ignoran |
| `button_timeout_seconds` | 60 | autocierre del botón sin interacción (mover el ratón por encima lo reinicia) |
| `poll_seconds` | 1 | sondeo de respaldo (el trabajo real lo hacen los eventos) |
| `video_apps` | chrome, msedge, firefox | apps que cuentan como "vídeo" (nombre o app id completo) |
| `spotify_app` | spotify | nombre de la app de Spotify |
| `button_text` | ▶ Reanudar Spotify | texto del botón |

Las sesiones detectadas se listan en el log al arrancar. Se compara con el nombre
de la app, no con un trozo: `msedge` reconoce a Edge pero no a `msedgewebview2.exe` (lo usan
Widgets, Outlook...). Firefox instalado con el instalador normal se presenta con un código
(p. ej. `308046B0AF4A39CB`) que se lee del registro, así que `firefox` basta. Para otra app,
copia a `video_apps` su nombre (`vlc`) o el app id tal como sale en el log.

## Notas

- Con varias pestañas reproduciendo, se usa la sesión "actual" que indica Windows.
- Si no hay sesión de Spotify abierta, no se muestra el botón.
- Si al arrancar suenan vídeo y Spotify a la vez, se pausa Spotify.
- Tests de la lógica: `.\.venv\Scripts\python -m pip install pytest; .\.venv\Scripts\python -m pytest`
