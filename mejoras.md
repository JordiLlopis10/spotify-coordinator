# Propuestas de Mejoras - Spotify Coordinator 
 
## Prioridad Alta 
 
### 1. Icono en System Tray 
**Problema**: No hay forma facil de controlar la aplicacion sin abrir consola 
 

**Descripción**: Agregar icono en la bandeja del sistema (system tray) para control rápido.

**Funcionalidades**:
- Activar/Pausar monitoreo
- Ver estado actual (video/Spotify)
- Salir de la aplicación
- Abrir configuración
- Ver logs recientes

**Beneficios**:
- Control sin abrir consola
- Feedback visual del estado
- Fácil cierre de la aplicación

**Implementación**:
- Librería: `pystray` o `infi.systray`
- Menú contextual con opciones
- Icono cambia según estado (activo/pausado)

**Estimación**: 4-6 horas

---

### 2. Modo "No Molestar"

**Problema**: A veces el usuario no quiere que aparezca el botón temporalmente.

**Descripción**: Permitir silenciar el botón por un tiempo determinado o hasta que termine el video.

**Opciones**:
1. Click en X con modificador (Shift+Click) = silenciar por sesión de video
2. Click derecho en botón = menú con opciones de silencio
3. Opción en system tray: "No molestar por 30 min"

**Configuraciones posibles**:
- Silenciar hasta que termine el video actual
- Silenciar por N minutos
- Silenciar hasta cierta hora

**Estimación**: 3-4 horas

---

### 3. Tests para MediaWatcher y UI

**Problema**: Solo Controller tiene tests. Otros módulos no están cubiertos.

**Descripción**: Agregar tests de integración y visuales.

**MediaWatcher**:
- Tests de integración con SMTC simulado
- Mocks para sesiones Windows
- Validación de detección de apps

**UI**:
- Tests de rendering (imágenes generadas)
- Tests de posicionamiento
- Tests de interacción (clicks, hover)

**Framework**: pytest + pytest-mock + Pillow para comparación visual

**Estimación**: 6-8 horas

---

## Prioridad Media

### 4. Soporte para Spotify Web

**Problema**: Solo funciona con app de escritorio, no con Spotify en navegador.

**Descripción**: Detectar Spotify Web como fuente de música alternativa.

**Desafío**: Spotify Web puede reportarse como sesión de navegador, difícil distinguirlo.

**Solución propuesta**:
- Detectar metadata: si navegador reporta artista+canción = probablemente Spotify Web
- Opción de configuración para habilitar/deshabilitar
- Detección por URL si SMTC lo proporciona

**Estimación**: 4-6 horas

---

### 5. Animaciones Suaves

**Problema**: El botón aparece/desaparece abruptamente.

**Descripción**: Agregar transiciones suaves de entrada y salida.

**Animaciones**:
- Fade in/out (opacidad)
- Slide desde el borde
- Escala suave

**Implementación**:
- Usar `root.attributes("-alpha", value)` para fade
- Timer para interpolación
- Configurable en config.json

**Estimación**: 2-3 horas

---

### 6. Configuración Visual (GUI)

**Problema**: Editar `config.json` manualmente es poco intuitivo.

**Descripción**: Ventana de configuración con controles visuales.

**Opciones a configurar**:
- Tiempos (wait, debounce, timeout)
- Apps de video personalizadas
- Texto del botón personalizado
- Posición del botón (esquinas)
- Activar/desactivar animaciones

**Framework**: tkinter (consistente con UI actual)

**Estimación**: 5-7 horas

---

### 7. Múltiples Fuentes de Música

**Problema**: Solo soporta Spotify.

**Descripción**: Soportar otras apps de música (Apple Music, YouTube Music, etc.)

**Implementación**:
- Configuración de múltiples `music_apps`
- Lógica para priorizar si múltiples están activas
- Botón muestra qué app va a reanudar

**Estimación**: 3-4 horas

---

## Prioridad Baja

### 8. Estadísticas de Uso

**Descripción**: Registrar estadísticas sobre uso.

**Métricas**:
- Cuántas veces se mostró el botón
- Cuántas veces se aceptó vs se descartó
- Tiempo total de coordinación activa
- Apps de video más usadas

**Visualización**:
- Log estructurado (JSON)
- Dashboard simple HTML
- Comando para ver stats

**Estimación**: 4-5 horas

---

### 9. Perfiles de Configuración

**Descripción**: Múltiples configuraciones para diferentes escenarios.

**Casos de uso**:
- Perfil "Clase": wait_seconds=1, siempre mostrar
- Perfil "Trabajo": wait_seconds=5, modo no molestar activo
- Perfil "Casa": diferentes apps de video

**Implementación**:
- Archivos config_profile.json
- Cambio rápido desde system tray
- Detección automática por horario/contexto

**Estimación**: 5-6 horas

---

### 10. Atajos de Teclado Globales

**Descripción**: Controlar sin interactuar con UI.

**Atajos propuestos**:
- `Ctrl+Alt+S`: Pausar/Reanudar Spotify
- `Ctrl+Alt+M`: Activar/desactivar monitoreo
- `Ctrl+Alt+N`: Modo no molestar
- Configurables en config.json

**Implementación**:
- Librería: `keyboard` o `pynput`
- Requiere permisos elevados potencialmente
- Debe ser opt-in

**Estimación**: 3-4 horas

---

### 11. Notificaciones del Sistema

**Descripción**: Notificaciones Windows cuando ocurren eventos importantes.

**Eventos**:
- Spotify pausado automáticamente
- Botón auto-cerrado por timeout
- Error al detectar sesiones

**Implementación**:
- Windows Toast Notifications
- Librería: `win10toast` o `winotify`
- Configurable (on/off)

**Estimación**: 2-3 horas

---

### 12. Soporte Multi-Monitor

**Problema**: En configuraciones multi-monitor, el botón podría aparecer en monitor incorrecto.

**Descripción**: Opciones para controlar en qué monitor aparece el botón.

**Opciones**:
- Siempre en monitor principal
- En monitor donde está la ventana de video
- En monitor específico (configurable)
- Recordar última posición si usuario mueve el botón

**Estimación**: 3-4 horas

---

## Mejoras de Código

### 13. Type Checking Estricto

**Descripción**: Agregar mypy para validación de tipos.

**Pasos**:
1. Crear `mypy.ini` con configuración estricta
2. Agregar tipos faltantes
3. Agregar mypy a CI/CD (si existe)

**Estimación**: 2-3 horas

---

### 14. Logging Estructurado

**Descripción**: Migrar a logging estructurado (JSON).

**Beneficios**:
- Más fácil parsear logs
- Mejor para análisis
- Integración con herramientas de monitoreo

**Implementación**:
- Usar `structlog` o `python-json-logger`
- Mantener compatibilidad con logs actuales
- Configurable en config.json

**Estimación**: 3-4 horas

---

### 15. Documentación API

**Descripción**: Documentar todas las funciones públicas.

**Herramienta**: Sphinx + autodoc

**Incluir**:
- Docstrings completas
- Ejemplos de uso
- Diagramas de flujo
- Generar HTML

**Estimación**: 4-5 horas

---

## Experimentos / Investigación

### 16. Machine Learning para Predicción

**Idea**: Predecir cuándo el usuario va a querer reanudar Spotify.

**Datos**:
- Historial de aceptar/descartar
- Duración de pausas de video
- Hora del día
- Tipo de contenido (si se puede detectar)

**Acción**: Ajustar `wait_seconds` dinámicamente o pre-cargar metadata.

**Estimación**: 15-20 horas (investigación incluida)

---

### 17. Integración con Spotify API

**Idea**: Usar Spotify Web API para funcionalidades avanzadas.

**Funcionalidades**:
- Mostrar carátula del álbum en el botón
- Ver cola de reproducción
- Control más fino (siguiente canción, volumen)
- Recomendaciones basadas en lo que estás viendo

**Requiere**: Autenticación OAuth del usuario.

**Estimación**: 10-15 horas

---

### 18. Detección de Contenido del Video

**Idea**: Detectar tipo de contenido para comportamiento personalizado.

**Ejemplos**:
- Video de música = no pausar Spotify (ambos suenan)
- Clase/Tutorial = pausar inmediatamente
- Entretenimiento = wait_seconds más largo

**Implementación**:
- Metadata de SMTC (título)
- Heurísticas simples
- Lista de palabras clave configurables

**Estimación**: 5-7 horas

---

## Resumen de Prioridades

| Prioridad | Mejoras | Tiempo Total Estimado |
|-----------|---------|----------------------|
| Alta      | 1-3     | 13-18 horas          |
| Media     | 4-7     | 23-31 horas          |
| Baja      | 8-12    | 26-35 horas          |
| Código    | 13-15   | 9-12 horas           |
| Experimental | 16-18 | 30-42 horas       |

**Total**: ~100-138 horas de desarrollo

---

**Última actualización**: Diciembre 2024