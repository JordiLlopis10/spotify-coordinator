# Guía de Implementación para Claude Code

## Contexto del Proyecto
- **Proyecto**: Spotify Coordinator (Python 3.12)
- **Ubicación**: c:\Users\llopi\OneDrive\Escriptori\Master_desarrollo_ia\pruebas\spotify-coordinator
- **Arquitectura actual**: Controller (lógica), MediaWatcher (SMTC), UI (tkinter), Main (asyncio)

## Archivos de Especificación
- **Design**: .kiro/specs/enhanced-features-pack/design.md
- **Requirements**: .kiro/specs/enhanced-features-pack/requirements.md  
- **Tasks**: .kiro/specs/enhanced-features-pack/tasks.md

## Plan de Implementación

### FASE 1: Setup y Core Models (Tareas 1-2)

**Tarea 1**: Setup estructura y dependencias
1. Crear módulos: `system_tray.py`, `dnd_manager.py`, `animation_manager.py`, `statistics_manager.py`, `config_gui.py`
2. Actualizar `requirements.txt`:
   ```
   pystray==0.19.5
   pytest-mock==3.12.0
   hypothesis==6.98.0
   ```
3. Instalar: `.venv\Scripts\pip install -r requirements.txt`

**Tarea 2.1**: Extender Config en `config.py`
- Agregar dataclasses: `AnimationSettings`, `StatisticsSettings`, `UISettings`
- Actualizar `Config` con nuevos campos
- Mantener backward compatibility

**Tarea 2.2**: Tests property-based para Config
- En `tests/test_config.py`
- Usar hypothesis para round-trip test

**Tarea 2.3**: Crear DoNotDisturbState
- Nuevo archivo: `dnd_state.py`
- Enum `DoNotDisturbMode`
- Dataclass `DoNotDisturbState`

**Tarea 2.4**: Property tests para DND
- En `tests/test_dnd_manager.py`

---

### FASE 2: Core Managers (Tareas 3-5)

**Tarea 3**: DoNotDisturbManager
- Archivo: `dnd_manager.py`
- Implementar: enable(), disable(), is_active(), save_state(), load_state()
- Persistencia en `dnd_state.json`
- Tests unitarios completos

**Tarea 4**: AnimationManager  
- Archivo: `animation_manager.py`
- Implementar: animate_show(), animate_hide() con fade/slide/combinado
- 60 FPS, easing function, cancelación
- Property tests para interpolación

**Tarea 5**: StatisticsManager
- Archivo: `statistics_manager.py`
- Event logging a JSON Lines
- Agregación a SQLite
- Exportar CSV y HTML dashboard
- Property tests para agregación

**CHECKPOINT 1** (Tarea 6): Verificar que core funciona

---

### FASE 3: UI Components (Tareas 7-8)

**Tarea 7**: SystemTrayIcon
- Archivo: `system_tray.py`
- Usar pystray
- 3 estados de icono (verde/amarillo/rojo)
- Menú contextual
- Thread-safe

**Tarea 8**: ConfigGUI
- Archivo: `config_gui.py`
- 6 tabs con ttk
- Validación completa
- Preview de animaciones
- Save/Cancel/Apply/Restore

---

### FASE 4: Integration (Tareas 9-12)

**Tarea 9**: Integrar DND con Controller y ButtonUI
- Modificar `controller.py`: check DND antes de mostrar botón
- Modificar `ui.py`: agregar menú contextual DND

**Tarea 10**: Integrar AnimationManager con ButtonUI
- Modificar `ui.py`: usar animate_show/hide
- Soporte para 4 posiciones

**Tarea 11**: Integrar StatisticsManager
- Modificar `controller.py`: log eventos
- Modificar `media.py`: log video events  
- Modificar `dnd_manager.py`: log DND events

**CHECKPOINT 2** (Tarea 12): Verificar integración

---

### FASE 5: Main Application (Tareas 13-15)

**Tarea 13**: Integrar SystemTrayIcon en main.py
- Crear y arrancar tray icon
- Callbacks para config y stats
- Graceful shutdown

**Tarea 14**: ConfigGUI en main.py
- Función show_config_gui()
- Hot-reload de config

**Tarea 15**: Visualización de estadísticas
- Función show_statistics()
- Integrar exportación CSV/HTML

---

### FASE 6: Error Handling (Tareas 16-17)

**Tarea 16**: Manejo de errores robusto
- System tray failures
- Config corruption  
- Database issues
- Animation timeouts
- Tests para cada escenario

**CHECKPOINT 3** (Tarea 17)

---

### FASE 7: Testing (Tarea 18)

**Tarea 18**: Testing Infrastructure completo
- MockSMTC para MediaWatcher
- UITestHarness para visual tests
- Todas las property tests
- Coverage 95%+ core, 85%+ UI

---

### FASE 8: Quality (Tareas 19-22)

**Tarea 19**: Thread safety
- Verificar queues, locks
- Tests de concurrencia

**Tarea 20**: Performance
- Lazy loading
- Caching de iconos
- Verificar targets de CPU/memoria

**Tarea 21**: Security y Privacy
- Validación de inputs
- Data local only

**Tarea 22**: Backward compatibility
- Tests con config antigua

---

### FASE 9: Final (Tareas 23-24)

**Tarea 23**: End-to-end testing
- Flujos completos de usuario
- Testing manual

**Tarea 24**: Documentación final
- Actualizar README.md
- Coverage report

---

## Comandos Útiles

```bash
# Instalar dependencias
.venv\Scripts\pip install -r requirements.txt

# Ejecutar tests
.venv\Scripts\python -m pytest tests/ -v

# Ejecutar tests con coverage
.venv\Scripts\python -m pytest tests/ --cov=. --cov-report=html

# Ejecutar aplicación
.\run.bat

# Ejecutar en modo debug
.\run.bat --debug
```

## Archivos a Crear

Nuevos módulos:
- `dnd_state.py` - Data models DND
- `dnd_manager.py` - DND Manager
- `animation_manager.py` - Animation Manager
- `statistics_manager.py` - Statistics Manager
- `system_tray.py` - System Tray Icon
- `config_gui.py` - Configuration GUI

Nuevos archivos de tests:
- `tests/test_dnd_manager.py`
- `tests/test_animation_manager.py`
- `tests/test_statistics_manager.py`
- `tests/test_system_tray.py`
- `tests/test_config_gui.py`
- `tests/test_integration.py`

Archivos a Modificar:
- `config.py` - Extender Config dataclass
- `controller.py` - Integrar DND y Statistics
- `ui.py` - Integrar AnimationManager y DND menu
- `media.py` - Log video events
- `main.py` - Integrar todos los componentes
- `requirements.txt` - Agregar nuevas dependencias

## Notas Importantes

1. **Mantener separación de responsabilidades**: Cada manager debe ser independiente
2. **Thread safety**: Usar queues para cross-thread communication
3. **Backward compatibility**: Config antigua debe seguir funcionando
4. **Type hints**: Usar type hints en todo el código nuevo
5. **Tests**: Escribir tests para cada componente antes de integrar
6. **Checkpoints**: Validar en cada checkpoint antes de continuar

## Estrategia de Git

Crear branches para cada fase:
```bash
git checkout -b feature/core-models
git checkout -b feature/managers
git checkout -b feature/ui-components
git checkout -b feature/integration
git checkout -b feature/final
```

Commit pequeños y frecuentes con mensajes descriptivos.

---

**Inicio recomendado para Claude Code:**

"Hola Claude, vamos a implementar mejoras al proyecto Spotify Coordinator.

Lee estos archivos para contexto completo:
- .kiro/specs/enhanced-features-pack/tasks.md (plan detallado)
- .kiro/specs/enhanced-features-pack/design.md (arquitectura)
- .kiro/specs/enhanced-features-pack/requirements.md (requisitos)

Comencemos con la FASE 1 (Tareas 1-2): Setup y Core Models.

Por favor:
1. Actualiza requirements.txt con las nuevas dependencias
2. Extiende config.py con los nuevos dataclasses
3. Crea dnd_state.py con los modelos de DND

Después de completar cada subtarea, espera mi confirmación antes de continuar."