# 001 — Tareas

**Spec:** [spec.md](spec.md) · **Plan:** [plan.md](plan.md)

Se marcan con `[x]` al completarse. Cada tarea indica cómo verificarla.

## Preparación

- [x] **T0 — Verificar el stream de la ESP32-CAM.**
  Con el navegador **cerrado**, ejecutar en Python `cv2.VideoCapture("http://<IP>:81/stream").read()` desde `vision-ia/` y confirmar que devuelve `True` y un fotograma con la resolución esperada.
  *Verifica:* que FFMPEG decodifica el stream (si no, se activa el plan B del plan). Anotar la IP, la resolución y los FPS aproximados.
  *Resultado (2026-11-04):* `http://192.168.1.71:81/stream` (el puerto 80 da 404 en `/stream`); FFMPEG decodifica sin plan B; 320×240 (QVGA) — subir a VGA en la página de la cámara.

## Implementación

- [x] **T1 — Constantes de configuración en `vision-ia/main.py`.**
  `VIDEO_SOURCE = 0`, `FLIP_FRAME = True`, `STALE_FRAME_SECONDS = 2.0` y `RECONNECT_MAX_SECONDS = 10`, junto a `VEHICLE_ID`/`DRIVER_ID`.
  *Verifica:* los valores por defecto reproducen la baseline (CA1).

- [x] **T2 — `vision-ia/video_source.py`.**
  Clase `VideoSource` con hilo lector, último fotograma bajo lock, `frame_id`, timeouts para URL, backoff interrumpible e inyección de `capture_factory`.
  *Verifica:* `python -c "import video_source"` desde `vision-ia/` sin errores; el comportamiento se valida en T4.

- [x] **T3 — Integrar en `vision-ia/main.py`.**
  Reemplazar la captura, el bucle `while True`, el estado "SIN SEÑAL" con el reinicio del episodio, el salto de fotogramas repetidos, el flip configurable y `source.stop()` en `finally`.
  *Verifica:* diff limitado a la captura y al bucle; `calculate_ear`, la máquina de estados del incidente y el payload sin cambios (CA6).

## Validación manual

- [ ] **T4 — Criterios de aceptación.** Con el backend y el frontend corriendo:
  - CA1: `python main.py` con los valores por defecto → webcam espejada, alerta y evento como antes.
  - CA2: con `VIDEO_SOURCE` = URL de la ESP32 → cerrar los ojos ≥ 1.5 s → pitido y **un** evento en el dashboard.
  - CA3: desenchufar la ESP32 → "SIN SEÑAL" sin cierre; volver a enchufarla → se reanuda sola.
  - CA4: durante el corte, `q` cierra en < 1 s.
  - CA5: 5 min corriendo → el retraso al mover la mano no aumenta.
  - CA6: comparar un documento en MongoDB con uno de la baseline (mismos campos y formatos).
  - CA7: arrancar con la ESP32 apagada → arranca en "SIN SEÑAL" y conecta al encenderla.

## Cierre

- [ ] **T5 — Documentación.**
  `CLAUDE.md` (ejecución con la ESP32), `specs/000-baseline/edge.md` ("actualizado por 001") y nota en BL-06 de `specs/000-baseline/spec.md`. Cambiar el estado de la spec a "Implementada".
