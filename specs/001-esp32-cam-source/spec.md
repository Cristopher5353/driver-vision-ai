# 001 — ESP32-CAM como fuente de video del edge

**Estado:** Aprobada (2026-11-04) · **Fecha:** 2026-11-04 · **Constitución:** v1.1 · **Componente:** `vision-ia`

## Problema

Hoy el edge solo puede leer la webcam local (`cv2.VideoCapture(0)` en `main.py`). En un vehículo real la cámara es un dispositivo separado. Se quiere usar una **ESP32-CAM** con el sketch de ejemplo **CameraWebServer** de Arduino, que publica un stream MJPEG en la red local, y mantener exactamente el mismo flujo de detección, alarma y reporte.

Además, hoy cualquier fallo de lectura cierra el programa (`break`). Con una cámara Wi-Fi los cortes son esperables, así que ese comportamiento deja de ser aceptable.

## Objetivo

Que la fuente de video del edge sea configurable (ESP32-CAM por URL o webcam por índice) y que el edge tolere los cortes de señal sin cerrarse ni congelarse, sin cambiar nada del resto del sistema.

## Historias de usuario

**H1 — Usar la ESP32-CAM.** Como responsable de la unidad edge, quiero indicar la URL del stream de la ESP32-CAM en el código del edge, para que la detección de somnolencia funcione con esa cámara igual que con la webcam.

**H2 — Seguir usando la webcam.** Como desarrollador, quiero que, si no configuro nada, el edge use la webcam de la laptop como hasta ahora, para poder probar sin la placa.

**H3 — Tolerar cortes.** Como responsable de la unidad edge, quiero que, si la ESP32-CAM pierde Wi-Fi o se reinicia, el programa siga abierto, muestre claramente "SIN SEÑAL" y se reconecte solo cuando la cámara vuelva.

**H4 — Video en tiempo real.** Como conductor monitoreado, quiero que el sistema analice siempre la imagen más reciente, para que la alarma suene a tiempo y no con segundos de retraso.

## Criterios de aceptación

| ID  | Criterio | Principio |
|-----|----------|-----------|
| CA1 | Con `VIDEO_SOURCE = 0` (valor por defecto), el edge abre la webcam 0, la espeja y se comporta igual que en la [baseline](../000-baseline/edge.md) (regresión). | — |
| CA2 | Con `VIDEO_SOURCE = "http://<IP>:81/stream"`, cerrar los ojos ≥ 1.5 s produce el pitido local, el texto de alerta y **un único** evento visible en el dashboard. | P4, P5 |
| CA3 | Si se apaga o desconecta la ESP32-CAM, el programa **no se cierra**: muestra "SIN SEÑAL", lo registra en consola y no genera eventos. Al volver la señal, la detección se reanuda sola, sin reiniciar el programa. | P3 |
| CA4 | Durante un corte o una reconexión, la ventana sigue respondiendo: la tecla `q` cierra el programa en menos de 1 s. | P2 |
| CA5 | Tras 5 minutos de ejecución con la ESP32-CAM, el retraso entre un movimiento real y su aparición en la ventana no crece con respecto al primer minuto. | P2 |
| CA6 | El payload enviado al backend es idéntico en campos, tipos y formato al de la baseline. | P1 |
| CA7 | Si `VIDEO_SOURCE` no es accesible al arrancar, el programa no termina con error: arranca en estado "SIN SEÑAL" y reintenta. | — |

## Comportamiento ante pérdida de señal

- Se considera **sin señal** cuando la fuente está desconectada o cuando no llega un fotograma nuevo en `STALE_FRAME_SECONDS` (por defecto 2 s).
- Mientras no haya señal: se muestra "SIN SEÑAL" sobre el último fotograma conocido (o sobre un fondo negro si nunca hubo uno), y el episodio en curso se reinicia (`COUNTER_START_TIME` y `ALERT_TRIGGERED`), igual que hoy cuando no se detecta una cara.
- **No** se envían eventos ni suena la alarma por la pérdida de señal (decisión explícita de esta spec).
- La reconexión usa una espera creciente de 1, 2, 4… segundos, con tope en `RECONNECT_MAX_SECONDS` (por defecto 10 s).

> Nota de seguridad: durante un corte no hay detección. Igual que con BL-01 (cara no detectada), un incidente que ocurra en ese lapso no se reporta. Alertar o reportar la pérdida de señal queda como posible feature futura.

## Configuración

Constantes fijas al inicio de `vision-ia/main.py`, igual que `VEHICLE_ID` y `DRIVER_ID` (sin variables de entorno ni archivo de configuración). Los valores por defecto reproducen el comportamiento actual.

| Variable                | Default | Descripción |
|-------------------------|---------|-------------|
| `VIDEO_SOURCE`          | `0`     | Un `int` se trata como índice de webcam; un `str`, como URL (p. ej. `http://192.168.1.50:81/stream`). |
| `FLIP_FRAME`            | `True`  | `True` espeja la imagen horizontalmente (como hoy); `False` no la espeja. |
| `STALE_FRAME_SECONDS`   | `2.0`   | Segundos sin fotogramas nuevos antes de pasar a "SIN SEÑAL". |
| `RECONNECT_MAX_SECONDS` | `10`    | Tope de la espera entre reintentos de conexión. |

Ejemplo: editar `main.py` con `VIDEO_SOURCE = "http://192.168.1.50:81/stream"` y `FLIP_FRAME = False`, y ejecutar `python main.py`.

## Fuera de alcance

- Cambios en el backend, el frontend o el contrato del payload.
- Externalizar `VEHICLE_ID`, `DRIVER_ID`, los umbrales o `BACKEND_URL` (el resto de BL-06).
- Modificar el sketch de Arduino o versionarlo en este repo.
- Reportar o alarmar la pérdida de señal.
- Varias cámaras por proceso, autenticación del stream, HTTPS o RTSP.

## Requisitos y recomendaciones del lado ESP32-CAM

No son código del repo, pero condicionan que se cumplan los criterios:

- **Sketch:** CameraWebServer (stream MJPEG en `http://<IP>:81/stream`).
- **Un solo cliente:** el servidor de stream atiende a **un cliente a la vez**. Con la página de la cámara abierta en el navegador, Python no podrá conectarse, y viceversa.
- **Resolución:** VGA (640×480) o SVGA (800×600). En QVGA o menos, los landmarks de los ojos pierden precisión y el EAR se vuelve ruidoso.
- **Red:** IP fija o reserva DHCP en el router, para que `VIDEO_SOURCE` no cambie. La placa y la laptop deben estar en la misma red.
- **Alimentación:** 5 V con al menos 2 A. Con alimentación insuficiente la placa se reinicia (*brownout*), lo que se ve como cortes frecuentes.
- **Orientación:** si la imagen sale invertida, se corrige con `vflip`/`hmirror` en la página de la cámara (o en el sketch) o con `FLIP_FRAME`.
- **Iluminación:** el sensor OV2640 no tiene IR; con poca luz la detección pierde fiabilidad.

## Relación con la baseline

- Cambia: [edge.md](../000-baseline/edge.md) (sección "Pipeline por fotograma" y "Parámetros actuales").
- Resuelve parcialmente: **BL-06** (la fuente de video deja de estar hardcodeada).
- No resuelve: **BL-12** (sin tests en el edge); esta feature se valida solo manualmente.
- No resuelve: **BL-01** (sin cara → se reinicia el episodio), que sigue vigente y se extiende a "sin señal".
