# 000 — Edge (`vision-ia`)

Script Python que corre en el vehículo: detecta somnolencia, alarma al conductor y reporta eventos al backend con tolerancia a desconexión.

## Archivos

| Archivo              | Responsabilidad                                              |
|----------------------|--------------------------------------------------------------|
| `main.py`            | Captura, detección, cálculo de EAR, máquina de estados, alarma local, armado del payload. |
| `api_client.py`      | Envío HTTP en hilo aparte y worker de sincronización.         |
| `database.py`        | Cola offline en SQLite.                                      |
| `face_landmarker.task` | Modelo de MediaPipe FaceLandmarker (versionado en el repo). |

## Ejecución

- Dependencias: `opencv-python`, `mediapipe`, `numpy`, `requests`.
- Se ejecuta con `python main.py` **desde `vision-ia/`**, porque `face_landmarker.task` y `offline_events.db` se resuelven relativos al directorio actual. Si falta el modelo, se lanza `FileNotFoundError` al arrancar.
- Al iniciar: `init_db()` crea la tabla si no existe y `start_sync_worker()` lanza el worker.
- Se sale con la tecla `q` en la ventana de video, o cuando la cámara deja de entregar fotogramas. Al salir se liberan la cámara y las ventanas.

## Pipeline por fotograma

1. **Captura:** `cv2.VideoCapture(0)` (cámara por defecto), espejado horizontal (`cv2.flip(frame, 1)`).
2. **Detección:** se convierte a RGB y se llama a `FaceLandmarker.detect` en modo imagen (síncrono, por fotograma), con `num_faces=1` y sin blendshapes ni matrices.
3. **EAR:** con los landmarks de la primera cara:
   - Índices: `LEFT_EYE = [362, 385, 387, 263, 373, 380]`, `RIGHT_EYE = [33, 160, 158, 133, 153, 144]`.
   - Para los puntos p1…p6 (en píxeles): `EAR = (|p2−p6| + |p3−p5|) / (2·|p1−p4|)`; devuelve 0.0 si la distancia horizontal es 0.
   - `avg_ear` = promedio de ambos ojos. Se dibuja `EAR: x.xx` en verde.
4. **Máquina de estados:** ver la sección siguiente.
5. **Render:** ventana `Monitoring Unit - {VEHICLE_ID}`.

## Máquina de estados de un incidente

Variables: `COUNTER_START_TIME` (inicio del episodio o `None`) y `ALERT_TRIGGERED` (latch de envío).

| Condición del fotograma                         | Acción |
|-------------------------------------------------|--------|
| Cara detectada y `avg_ear < 0.21`, sin episodio | `COUNTER_START_TIME = now` |
| Cara detectada y `avg_ear < 0.21`, episodio < 1.5 s | Nada (sigue contando). |
| Cara detectada y `avg_ear < 0.21`, episodio ≥ 1.5 s | Texto rojo "¡ALERTA! CONDUCTOR DORMIDO" + `play_alarm_beep()`. Si `ALERT_TRIGGERED` es falso: arma el payload, llama a `send_drowsiness_event` y pone `ALERT_TRIGGERED = True`. |
| Cara detectada y `avg_ear ≥ 0.21`               | Reinicio: `COUNTER_START_TIME = None`, `ALERT_TRIGGERED = False`. |
| Sin cara detectada                              | Reinicio (igual que el anterior; ver BL-01). |

La alarma suena **en cada fotograma** mientras dura el episodio; el evento se envía **una sola vez** (P4).

## Alarma local

- Windows: `winsound.Beep(2500, 300)` (2500 Hz, 300 ms, bloqueante; ver BL-14).
- Otros sistemas: campana de la terminal (`'\a'`).
- No depende de la red (P5).

## Envío y cola offline

- **`send_drowsiness_event(event_data)`:** lanza un hilo daemon que hace `POST` a `BACKEND_URL` con `timeout=3`.
  - Si responde 200/201: lo registra en consola.
  - Si responde otro código o hay `RequestException`: `save_event_locally(event_data)`.
- **`sync_worker`** (hilo daemon, bucle infinito):
  - Cada 15 s lee las filas `PENDING`.
  - Las reenvía en orden de `id`; ante un 200/201 borra la fila.
  - Ante una `RequestException` corta el ciclo (`break`) hasta la siguiente vuelta.
  - Ante una respuesta no-2xx la fila queda pendiente y se sigue con la siguiente.
- **SQLite:** cada operación abre y cierra su propia conexión (no se comparten conexiones entre hilos). Esquema en [contracts.md §6](contracts.md#6-cola-offline-sqlite-edge).

## Parámetros actuales (hardcodeados)

| Constante        | Valor                                               | Archivo         |
|------------------|-----------------------------------------------------|-----------------|
| `EAR_THRESHOLD`  | `0.21`                                              | `main.py`       |
| `TIME_THRESHOLD` | `1.5` s                                             | `main.py`       |
| `VEHICLE_ID`     | `"BUS-104"`                                         | `main.py`       |
| `DRIVER_ID`      | `"DRIVER-882"`                                      | `main.py`       |
| `MODEL_PATH`     | `"face_landmarker.task"`                            | `main.py`       |
| `BACKEND_URL`    | `http://localhost:8080/api/v1/events/drowsiness`    | `api_client.py` |
| Timeout HTTP     | 3 s                                                 | `api_client.py` |
| Periodo de sync  | 15 s                                                | `api_client.py` |
| `DB_NAME`        | `"offline_events.db"`                               | `database.py`   |

## Brechas relacionadas

BL-01, BL-02, BL-06, BL-08, BL-12, BL-13, BL-14, BL-15 (ver [spec.md](spec.md#brechas-conocidas)).
