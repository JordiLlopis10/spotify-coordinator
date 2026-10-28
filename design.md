# Design Document - Spotify Coordinator

## Visión General

Spotify Coordinator es una utilidad Windows que coordina automáticamente la reproducción entre videos del navegador (Chrome, Edge, Firefox) y la aplicación de escritorio de Spotify, usando Windows System Media Transport Controls (SMTC).

**Objetivo**: Permitir ver clases grabadas sin que la música de fondo interfiera con el audio del video, y facilitar reanudar la música al pausar el video.

## Arquitectura del Sistema

### Principios de Diseño

1. **Separación de Responsabilidades**: Lógica pura (controller), integración sistema (media), interfaz (ui), y orquestación (main)
2. **Testabilidad**: La lógica core no depende de librerías externas y usa inyección de tiempo
3. **Event-Driven**: Reacciona a eventos del sistema operativo (SMTC) con polling de respaldo
4. **Single Instance**: Solo una instancia puede ejecutarse simultáneamente
5. **No Intrusivo**: Interfaz mínima, solo aparece cuando es relevante

### Componentes Principales

#### 1. Controller (`controller.py`)
**Propósito**: Lógica pura de coordinación sin dependencias externas.

**Responsabilidades**:
- Gestión de estados del video y Spotify (PLAYING, PAUSED, NONE)
- Debouncing: filtrar cambios rápidos de estado (parpadeos)
- Temporización: esperas configurables antes de mostrar el botón
- Autocierre del botón por timeout
- Control del ciclo de vida del botón (mostrar/ocultar)

**Estados**:
```python
PLAYING = "playing"  # Reproduciendo activamente
PAUSED = "paused"    # Pausado, detenido o cerrado
NONE = "none"        # Sin sesión activa
```

**Snapshot**: Representa el estado actual del sistema
```python
@dataclass(frozen=True)
class Snapshot:
    video: str    # Estado del video
    spotify: str  # Estado de Spotify
```

**Flujo de Decisión**:
1. Video pasa a PAUSED → iniciar contador `wait_seconds`
2. Si pasan `wait_seconds` y Spotify está PAUSED → mostrar botón
3. Usuario interactúa con botón o video vuelve a PLAYING → ocultar botón
4. Sin interacción por `button_timeout_seconds` → ocultar botón automáticamente
5. Video pasa a PLAYING mientras Spotify suena → pausar Spotify

**Debounce**: Filtra cambios de estado que duran menos de `debounce_seconds` (1s por defecto).

#### 2. Media Watcher (`media.py`)
**Propósito**: Integración con Windows Media Transport Controls.

**Responsabilidades**:
- Suscripción a eventos SMTC del sistema
- Identificación de sesiones de video vs Spotify
- Control de reproducción (play/pause) de Spotify
- Obtención de metadata de la canción actual
- Polling de respaldo cada `poll_seconds`

**Eventos Monitoreados**:
- `sessions_changed`: Nueva sesión de media o sesión cerrada
- `current_session_changed`: Cambio en sesión activa
- `playback_info_changed`: Cambio en estado de reproducción

**APIs Críticas**:
```python
pause_spotify() -> None  # Pausa Spotify vía SMTC
play_spotify() -> None   # Reanuda Spotify vía SMTC
spotify_track() -> str   # Obtiene "Artista — Canción"
```

**Clasificación de Apps**:
- Video apps: definidas en `config.video_apps` (chrome, msedge, firefox)
- Spotify: definido en `config.spotify_app`

#### 3. UI (`ui.py`)
**Propósito**: Botón flotante no intrusivo con tkinter.

**Características**:
- **Thread-safe**: Ejecuta en hilo propio con cola de comandos
- **Topmost**: Siempre visible sobre otras ventanas
- **Transparente**: Esquinas redondeadas con `-transparentcolor`
- **DPI-Aware**: Escala correctamente en pantallas de alta resolución
- **Posicionamiento**: Esquina inferior izquierda (actualizado Dec 2024)

**Mejoras Visuales (Diciembre 2024)**:
- Super-sampling 8x (antes 4x) para bordes perfectamente suaves
- Formato RGBA con antialiasing mejorado
- Filtro LANCZOS para máxima calidad
- Rendering en dos pasos: RGBA → resize → RGB

**Estructura Visual**:
```
┌───────────────────────────────────┐
│ 🟢 ▶ Reanudar Spotify        │ ✕ │
│   Artista — Canción (opcional)    │
└───────────────────────────────────┘
```

**Zonas Interactivas**:
- **Zona principal**: Click → reproduce Spotify y cierra botón
- **Zona ✕**: Click → descarta sin reproducir (no vuelve a ofrecerse en esta pausa)
- **Hover**: Reinicia contador de timeout

**Callbacks**:
```python
on_click: () -> None       # Click en zona principal
on_close: () -> None       # Click en X
on_interaction: () -> None # Cualquier interacción (hover)
```

#### 4. Main (`main.py`)
**Propósito**: Orquestación y ciclo de vida de la aplicación.

**Responsabilidades**:
- Setup de logging (archivo o consola según modo)
- Instancia única (mutex Windows)
- Loop asyncio principal
- Coordinación entre componentes
- Tick periódico al controller (0.25s)

**Flujo de Arranque**:
1. Configurar logging
2. Verificar instancia única
3. Cargar configuración
4. Crear componentes (UI, MediaWatcher, Controller)
5. Iniciar hilos y watchers
6. Loop principal con ticks cada 0.25s

**Thread Safety**:
- Eventos WinRT → `call_soon_threadsafe` → loop asyncio
- UI en thread propio con cola de comandos

#### 5. Configuration (`config.py`, `config.json`)
**Propósito**: Configuración centralizada y validada.

**Parámetros**:
```json
{
  "wait_seconds": 1,              // Espera antes de mostrar botón
  "debounce_seconds": 1,          // Filtro anti-parpadeo
  "button_timeout_seconds": 60,   // Autocierre sin interacción
  "poll_seconds": 1,              // Frecuencia polling SMTC
  "video_apps": [...],            // Apps consideradas video
  "spotify_app": "spotify",       // ID app Spotify
  "button_text": "▶ Reanudar Spotify"
}
```

**Comportamiento**:
- Si falta `config.json` → usa valores por defecto
- Claves desconocidas → advertencia en log
- Valores inválidos → usa valor por defecto para esa clave

## Flujo de Datos

```
┌─────────────────────────────────────────────────────────┐
│ Windows SMTC Events                                     │
│ (sessions_changed, playback_info_changed, etc.)         │
└────────────────┬────────────────────────────────────────┘
                 │
                 ▼
┌─────────────────────────────────────────────────────────┐
│ MediaWatcher (media.py)                                 │
│ - Clasifica sesiones (video/spotify)                    │
│ - Extrae estados actuales                               │
└────────────────┬────────────────────────────────────────┘
                 │ Snapshot(video, spotify)
                 ▼
┌─────────────────────────────────────────────────────────┐
│ Controller (controller.py)                              │
│ - Aplica debounce                                       │
│ - Gestiona temporizadores                               │
│ - Decide acciones                                       │
└────────────────┬────────────────────────────────────────┘
                 │ Actions
                 ▼
┌─────────────────────────────────────────────────────────┐
│ Actions                                                 │
│ - show_button() → UI                                    │
│ - hide_button() → UI                                    │
│ - pause_spotify() → MediaWatcher → SMTC                 │
│ - play_spotify() → MediaWatcher → SMTC                  │
└─────────────────────────────────────────────────────────┘
```

## Máquina de Estados

### Estado del Botón

```
                    ┌─────────┐
                    │ HIDDEN  │ (inicial)
                    └────┬────┘
                         │ video pausado + wait_seconds
                         ▼
                    ┌─────────┐
           ┌───────▶│  SHOWN  │◀────────┐
           │        └────┬────┘         │
           │             │              │
           │   click/    │   video      │ hover/
           │   timeout   │   resume     │ interaction
           │             │              │
           │        ┌────▼────┐         │
           └────────┤ HIDDEN  ├─────────┘
                    └─────────┘
```

### Estados Coordinados

| Video     | Spotify   | Acción                                    |
|-----------|-----------|-------------------------------------------|
| PLAYING   | PLAYING   | Pausar Spotify                            |
| PLAYING   | PAUSED    | (nada)                                    |
| PAUSED    | PAUSED    | Esperar → Mostrar botón                   |
| PAUSED    | PLAYING   | No mostrar botón (ya suena)               |
| NONE      | any       | Log advertencia (sin sesión video)        |

## Decisiones de Diseño

### 1. ¿Por qué lógica pura en Controller?
- **Testabilidad**: 15 tests deterministas sin mocks complejos
- **Debugging**: Más fácil razonar sobre comportamiento
- **Portabilidad**: Fácil adaptar a otros sistemas de eventos

### 2. ¿Por qué tkinter y no WinUI3/Qt?
- **Zero dependencies**: Solo stdlib + winrt + Pillow
- **Suficiente**: Botón simple no necesita framework complejo
- **Rápido**: Arranque instantáneo

### 3. ¿Por qué super-sampling en lugar de GPU rendering?
- **Compatibilidad**: Funciona en cualquier GPU
- **Simplicidad**: No requiere contextos GL/DirectX
- **Calidad**: 8x super-sampling con LANCZOS es visualmente perfecto

### 4. ¿Por qué polling de respaldo además de eventos?
- **Confiabilidad**: Eventos SMTC a veces se pierden
- **Recovery**: Sistema se auto-corrige cada `poll_seconds`
- **Testing**: Fácil simular sin eventos reales

### 5. ¿Por qué no icono en system tray?
- **No intrusivo**: El objetivo es ser invisible cuando no se necesita
- **Pendiente**: En roadmap (ver mejoras.md)

## Tecnologías y Dependencias

### Runtime
- **Python**: 3.12+ (f-strings, dataclasses, annotations)
- **OS**: Windows 10/11 (API SMTC)

### Librerías
```
winrt-runtime>=3.2,<4                    # Windows Runtime access
winrt-Windows.Foundation>=3.2,<4         # WinRT foundations
winrt-Windows.Foundation.Collections>=3.2,<4
winrt-Windows.Media.Control>=3.2,<4      # SMTC API
Pillow>=10,<12                           # Rendering del botón
```

### Standard Library
- `asyncio`: Loop principal
- `tkinter`: UI del botón
- `ctypes`: DPI awareness, mutex
- `logging`: Diagnóstico
- `dataclasses`: Estructuras de datos
- `pathlib`: Manejo de archivos
- `json`: Configuración

## Testing

### Cobertura Actual
- **controller.py**: 15 tests pytest
- **Otros módulos**: Sin tests (dependen de sistema)

### Estrategia de Testing
1. **Controller**: Tests unitarios deterministas
2. **MediaWatcher**: Tests de integración (requieren SMTC real)
3. **UI**: Tests visuales manuales
4. **End-to-end**: Validación manual con Chrome + Spotify

### Comando
```bash
.venv\Scripts\python -m pytest tests/ -v
```

## Deployment

### Instalación
1. Clonar repositorio
2. Crear `.venv` con Python 3.12+
3. `pip install -r requirements.txt`
4. Configurar `config.json` (opcional)

### Ejecución
```bash
run.bat              # Con consola (desarrollo)
run.bat --debug      # Logs detallados
run_silent.bat       # Sin consola (producción)
```

### Startup Automático
```bash
python install_startup.py         # Agregar a inicio Windows
python install_startup.py --remove # Quitar del inicio
```

Crea acceso directo en:
`%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup`

### Detener Instancia
```powershell
Get-Process pythonw | Stop-Process  # Si se lanzó con run_silent.bat
Get-Process python | Stop-Process   # Si se lanzó con run.bat
```

## Limitaciones Conocidas

1. **Solo Windows 10/11**: Requiere API SMTC
2. **Apps de escritorio**: Versión web de Spotify no soportada
3. **Firefox**: ID es un hash, debe copiarse del log
4. **Múltiples videos**: Comportamiento no verificado
5. **Resolución 4K+**: Botón puede verse pequeño (ajustar DPI)

## Logs y Diagnóstico

### Ubicación
- Con consola: stderr
- Sin consola: `spotify_coordinator.log` (max 500KB, 1 backup)

### Niveles
- `INFO`: Eventos normales (sesión detectada, botón mostrado)
- `WARNING`: Config incorrecta, sin sesión video
- `DEBUG`: Estados internos, snapshots (con `--debug`)
- `ERROR`: Fallos críticos

### Mensajes Clave
```
Vigilando sesiones multimedia (vídeo: chrome/msedge/firefox | música: spotify)
Video pausó; esperando 1.0 s para ver si sigue pausado...
Mostrar botón (Spotify pausado)
Usuario aceptó: reproducir Spotify
Video reanudó: ocultar botón
```

## Convenciones de Código

1. **Type hints**: Obligatorias en firmas públicas
2. **Docstrings**: Solo en módulos y clases complejas
3. **Imports**: `from __future__ import annotations` al inicio
4. **Naming**: snake_case para funciones/variables, PascalCase para clases
5. **Logging**: Usar logger por módulo, no print()
6. **Config**: Valores por defecto en código, config.json los sobrescribe

## Historial de Versiones

### v1.0 (Inicial)
- Coordinación básica video ↔ Spotify
- Botón flotante inferior derecha
- 15 tests controller
- Super-sampling 4x

### v1.1 (Diciembre 2024)
- **UI mejorada**: Super-sampling 8x, antialiasing RGBA
- **Posición**: Botón inferior izquierda (era derecha)
- **Calidad**: Bordes perfectamente suaves sin pixelación
- **Rendering**: Proceso en dos pasos con LANCZOS

## Recursos

- **Documentación SMTC**: [docs.microsoft.com/windows/uwp/audio-video-camera/](https://docs.microsoft.com/windows/uwp/audio-video-camera/)
- **WinRT Python**: [github.com/pywinrt/python-winsdk](https://github.com/pywinrt/python-winsdk)
- **Pillow**: [pillow.readthedocs.io](https://pillow.readthedocs.io)

---

**Última actualización**: Diciembre 2024