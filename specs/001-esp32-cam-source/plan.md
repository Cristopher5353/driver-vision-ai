# 001 — Plan técnico

**Spec:** [spec.md](spec.md) · **Estado:** Aprobado (2026-11-04)

## Resumen

OpenCV puede abrir el stream MJPEG directamente (`cv2.VideoCapture("http://IP:81/stream")`, backend FFMPEG incluido en `opencv-python`). Pero leerlo desde el bucle principal tendría tres problemas:

1. **Bloqueo:** `read()` y la reapertura pueden esperar segundos ante un corte de Wi-Fi → el bucle se congela (viola P2 y CA4).
2. **Latencia acumulada:** si MediaPipe procesa más lento de lo que llegan los fotogramas, estos se encolan en el buffer y se analiza video cada vez más viejo (CA5).
3. **Cortes:** hoy un fallo de `read()` hace `break` y el programa termina (CA3).

Por eso la lectura pasa a un **hilo dedicado** que conserva solo el último fotograma, y el bucle principal lo consume sin bloquearse.

## Diseño

### Configuración — constantes en `vision-ia/main.py`

Junto a `VEHICLE_ID`/`DRIVER_ID`, en la sección "CONFIGURACIÓN DEL SISTEMA":

```python
VIDEO_SOURCE = 0               # int → webcam; str → URL, p. ej. "http://192.168.1.50:81/stream"
FLIP_FRAME = True
STALE_FRAME_SECONDS = 2.0
RECONNECT_MAX_SECONDS = 10
```

Sin variables de entorno, sin archivo de configuración y sin validación: se cambian editando el código.

### `vision-ia/video_source.py` (nuevo)

```python
class VideoSource:
    def __init__(self, source, reconnect_max_seconds, capture_factory=cv2.VideoCapture): ...
    def start(self) -> None        # lanza el hilo lector (daemon)
    def read(self) -> tuple[frame | None, int, float]   # (último frame, frame_id, timestamp); no bloquea
    @property
    def is_connected(self) -> bool
    def stop(self) -> None         # detiene el hilo y libera la captura
```

Hilo lector:

```
loop mientras no se pida stop:
    si no hay captura abierta:
        abrir capture_factory(source) con timeouts
        si falla → is_connected = False, esperar backoff (1, 2, 4… ≤ max), continuar
        si abre → backoff = 1, is_connected = True, log "Cámara conectada"
    ok, frame = cap.read()
    si ok → bajo lock: guardar frame, frame_id += 1, timestamp = time.monotonic()
    si no → log "Señal perdida", liberar captura, is_connected = False
```

Detalles:
- **Último fotograma solamente:** el hilo lee a la velocidad del stream y sobrescribe; el buffer interno de OpenCV no llega a acumularse porque se vacía de forma continua. Si el backend lo permite, también `CAP_PROP_BUFFERSIZE = 1`.
- **Timeouts:** en fuentes URL se pasan `CAP_PROP_OPEN_TIMEOUT_MSEC` y `CAP_PROP_READ_TIMEOUT_MSEC` (≈ 5000 / 3000 ms) como parámetros de apertura con `cv2.CAP_FFMPEG`. Así, un `read()` colgado devuelve fallo y dispara la reconexión en vez de quedarse esperando indefinidamente.
- **Espera de backoff interrumpible:** se usa `threading.Event.wait(timeout)` en vez de `time.sleep`, para que `stop()` responda de inmediato (CA4).
- **Inyección de `capture_factory`:** desacopla la clase de `cv2.VideoCapture` (p. ej. para el plan B del parser MJPEG).
- **Webcam:** con `source` entero se usa la misma clase sin timeouts. El comportamiento por defecto no cambia (CA1).
- **Logs:** se imprimen en consola solo las transiciones (conectada / señal perdida / reintento en N s), no cada intento fallido de lectura.

### `vision-ia/main.py` (modificado)

| Hoy | Después |
|-----|---------|
| `cap = cv2.VideoCapture(0)` | `source = VideoSource(VIDEO_SOURCE, RECONNECT_MAX_SECONDS); source.start()` |
| `while cap.isOpened():` + `if not success: break` | `while True:` + `frame, frame_id, ts = source.read()` |
| Siempre `cv2.flip(frame, 1)` | Solo si `FLIP_FRAME` |
| — | **Sin señal** = `frame is None` o `time.monotonic() - ts > STALE_FRAME_SECONDS`: dibujar "SIN SEÑAL" (rojo) sobre el último fotograma mostrado o sobre un `np.zeros((480, 640, 3))`, reiniciar `COUNTER_START_TIME` y `ALERT_TRIGGERED`, `imshow`, `waitKey`, `continue`. |
| — | **Mismo fotograma**: si `frame_id == last_frame_id`, no se vuelve a llamar a MediaPipe; se repite `waitKey(1)`, para no gastar CPU ni recalcular el EAR sobre el mismo fotograma. |
| `cap.release()` en `finally` | `source.stop()` en `finally` |

Sin cambios: `calculate_ear`, los índices de los ojos, `EAR_THRESHOLD`, `TIME_THRESHOLD`, la máquina de estados del incidente, `play_alarm_beep`, el armado del payload, `send_drowsiness_event` y `start_sync_worker`.

> El temporizador del episodio usa `time.time()` (reloj de pared), así que un FPS menor con la ESP32-CAM no altera el umbral de 1.5 s; solo baja la resolución temporal (~5–15 FPS típicos en VGA).

### Verificación

Esta feature no incluye tests automatizados (decisión explícita). Se valida con la prueba manual de los criterios de aceptación (T4 en `tasks.md`). No se agregan dependencias de desarrollo.

## Chequeo de constitución (v1.1)

| Principio | Impacto | Cumplimiento |
|-----------|---------|--------------|
| P1 Contrato del payload | Ninguno | El payload no se toca (CA6). |
| P2 Detección no bloqueante | **Directo** | La lectura y la reconexión van en el hilo de `VideoSource`; `read()` no bloquea; la espera es interrumpible. Motivó la enmienda v1.1. |
| P3 Offline-first | Ninguno | `api_client.py` y `database.py` no cambian. |
| P4 Un evento por incidente | Indirecto | La pérdida de señal reinicia el latch igual que la falta de cara; no genera eventos extra. |
| P5 Alarma local sin red | Ninguno | La alarma sigue dependiendo solo de la detección local. Sin señal no hay detección y, por tanto, no hay alarma (documentado en la spec). |

## Riesgos

| Riesgo | Mitigación |
|--------|------------|
| La build de OpenCV ignora los timeouts de FFMPEG en algunas versiones. | El hilo dedicado igual protege al bucle (P2). Solo se retrasa la detección del corte, y `STALE_FRAME_SECONDS` lo cubre en la UI. Se verifica en T4. |
| FFMPEG no reconoce el MJPEG de la ESP32 en alguna combinación de versiones. | Prueba temprana en T0 con `cv2.VideoCapture(url).read()`. Plan B: parser MJPEG propio con `requests` (`stream=True`, buscar los marcadores `\xff\xd8`…`\xff\xd9` y decodificar con `cv2.imdecode`), detrás de la misma interfaz `VideoSource`. |
| El navegador con la página de la cámara abierta ocupa el único cliente de stream. | Documentado en la spec y en `CLAUDE.md`; el log de reconexión lo hace evidente. |
| Hay `winsound.Beep` (bloqueante ~300 ms) con un FPS bajo. | Sin cambios respecto a la baseline (BL-14); queda fuera de alcance. |

## Documentación a actualizar al cerrar

- `CLAUDE.md`: cómo ejecutar con la ESP32-CAM (constantes en `main.py`, limitación de un cliente).
- `specs/000-baseline/edge.md`: pipeline y parámetros, marcados como "actualizado por 001".
- `specs/000-baseline/spec.md`: nota en BL-06 (resuelta en parte).
