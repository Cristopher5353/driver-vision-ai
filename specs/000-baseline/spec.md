# 000 — Spec base: el sistema tal como existe

**Estado:** Descriptiva (refleja el código al 2026-11-04, commit `2ac0775`) · **Constitución:** v1.0

Esta spec **no propone cambios**: documenta el comportamiento actual para que las specs futuras (`001-*`, `002-*`, …) tengan un punto de partida explícito. Si el código y este documento difieren, se trata como un bug de documentación y se corrige aquí.

## Índice

| Documento                      | Contenido                                                   |
|--------------------------------|-------------------------------------------------------------|
| [spec.md](spec.md)             | Propósito, actores, flujo end-to-end, historias, brechas    |
| [contracts.md](contracts.md)   | Payload, API REST, WebSocket, esquema MongoDB, cola SQLite  |
| [edge.md](edge.md)             | `vision-ia`: detección, alarma local, envío y cola offline  |
| [backend.md](backend.md)       | `vision-backend`: API, persistencia, broadcast              |
| [frontend.md](frontend.md)     | `vision-frontend`: dashboard en tiempo real                 |

## Propósito

Detectar somnolencia en conductores de flotas mediante visión por computadora en el vehículo, alertar al conductor en el acto y notificar en tiempo real a una torre de control web que conserva el historial de incidentes.

## Actores

| Actor                   | Rol                                                                 |
|-------------------------|---------------------------------------------------------------------|
| Conductor               | Persona monitoreada por la cámara; recibe la alarma local.          |
| Unidad edge             | Equipo en el vehículo que ejecuta `vision-ia` con una webcam.       |
| Backend central         | Recibe, persiste y difunde los eventos.                             |
| Operador de la torre    | Persona que observa el dashboard y recibe la alarma web.            |

## Flujo end-to-end

```
 Webcam ──► vision-ia (EAR < 0.21 durante ≥ 1.5 s)
              │  ├─► pitido local (siempre)
              │  └─► 1 evento por incidente
              │
              ├─ POST /api/v1/events/drowsiness ──► vision-backend
              │      (hilo aparte, timeout 3 s)          │
              │                                          ├─► MongoDB drowsiness_events
              └─ si falla ──► SQLite pending_events      │      (status = CRITICAL)
                    └─ sync_worker reintenta c/15 s      │
                                                         └─► STOMP /topic/alerts
                                                                 │
                       vision-frontend ◄─────────────────────────┘
                       (GET historial al abrir + suscripción en vivo + alarma Web Audio)
```

1. **Detección (edge).** Por cada fotograma, MediaPipe obtiene landmarks faciales y se calcula el EAR promedio de ambos ojos. Si se mantiene por debajo de 0.21 durante al menos 1.5 s, se dispara la alarma local y, una sola vez por episodio, se genera un evento.
2. **Envío (edge).** El evento se envía por HTTP en un hilo aparte. Si falla, se encola en SQLite y un worker lo reintenta cada 15 s.
3. **Persistencia y difusión (backend).** El backend guarda el evento con `status = "CRITICAL"` y lo publica en `/topic/alerts`.
4. **Visualización (frontend).** El dashboard carga el historial por REST al abrirse, recibe los eventos nuevos por WebSocket, los antepone a la tabla, muestra un banner y hace sonar una alarma.

## Comportamiento observable (historias de usuario)

**H1 — Alarma al conductor.** Cuando el conductor mantiene los ojos cerrados (EAR < 0.21) durante al menos 1.5 s, la unidad edge emite un pitido y muestra "¡ALERTA! CONDUCTOR DORMIDO" sobre el video, y sigue haciéndolo en cada fotograma mientras los ojos sigan cerrados.

**H2 — Un solo reporte por episodio.** Mientras dure el mismo episodio se envía un único evento al backend. Al abrir los ojos (o al dejar de detectarse la cara), el episodio termina y el siguiente generará un evento nuevo.

**H3 — Funcionamiento sin conexión.** Si el backend no responde, la detección y la alarma local siguen funcionando con normalidad, y el evento queda guardado en `offline_events.db` hasta que se sincroniza.

**H4 — Alerta en la torre de control.** Cuando el backend recibe un evento, todos los dashboards conectados lo reciben al instante, suena una alarma y aparece un banner con el vehículo, el conductor, el EAR y la duración, hasta que el operador lo cierra.

**H5 — Historial.** Al abrir el dashboard, el operador ve los 50 eventos más recientes ordenados del más nuevo al más antiguo, con su estado, vehículo, conductor, EAR, duración y fecha/hora local.

**H6 — Estado de conexión.** El dashboard muestra "EN VIVO" o "DESCONECTADO" según el estado del WebSocket, y se reconecta solo cada 5 s.

## Fuera de alcance actual

Autenticación y autorización; gestión de vehículos y conductores; flujo de revisión o cierre de incidentes; múltiples cámaras por proceso; despliegue fuera de localhost.

## Brechas conocidas

Son comportamientos actuales que podrían motivar futuras specs. **Se documentan, no se corrigen aquí.** Cada spec que resuelva una brecha debe referenciar su ID.

| ID    | Componente | Descripción |
|-------|------------|-------------|
| BL-01 | edge       | Si se pierde la cara (p. ej. la cabeza cae hacia adelante), el contador y el latch se reinician (`main.py:111-113`) y el incidente no se reporta. Es posiblemente el caso más peligroso. |
| BL-02 | edge/back  | No hay idempotencia. Si el POST llega pero la respuesta se pierde (timeout), el evento se encola y el reintento lo duplica en MongoDB. |
| BL-03 | backend    | El POST no valida la entrada; acepta campos nulos o ausentes y los persiste igual. |
| BL-04 | backend    | `GET ?vehicleId=` no tiene límite de resultados, mientras que sin filtro se devuelve el top 50. El frontend no usa el filtro. |
| BL-05 | backend    | Los datos de ejemplo usan los estados `REVIEWED` y `RESOLVED`, pero ningún endpoint los asigna; el backend siempre fuerza `CRITICAL`. |
| BL-06 | edge/front | `VEHICLE_ID`, `DRIVER_ID`, los umbrales y las URLs del backend están hardcodeados (`main.py`, `api_client.py`, `App.jsx`). |
| BL-07 | backend    | No hay autenticación. CORS y WebSocket aceptan cualquier origen (`allowedOriginPatterns("*")` junto con `allowCredentials(true)`). |
| BL-08 | edge       | La columna `status` de `pending_events` nunca cambia de `PENDING`. `datetime.utcnow()` está deprecado. En `sync_worker`, una respuesta no-2xx no corta el ciclo ni se registra. |
| BL-09 | frontend   | El KPI "Última Sincronización" es estático. La alarma web se repite 60 veces (~21 s) por evento, sin opción de silenciarla. |
| BL-10 | datos      | En `registries.json.txt`, `_class` es `com.fleetsafety.domain.DrowsinessEvent`, pero el paquete real es `com.fleetsafety.fleetsafety.domain`. |
| BL-11 | docs       | El README tiene nombres y versiones desactualizados (`vision-edge`, `fleet-backend`, `detector.py`, React 18). |
| BL-12 | todos      | El único test es de carga de contexto en el backend; no hay tests en edge ni en frontend. |
| BL-13 | edge       | Un evento en vuelo (hilo daemon de `_send`) se pierde si el proceso termina antes de que el POST falle y se encole. |
| BL-14 | edge       | `play_alarm_beep()` con `winsound.Beep(2500, 300)` bloquea el bucle unos 300 ms por fotograma mientras dura la alerta, lo que baja los FPS durante el episodio. |
| BL-15 | repo       | `offline_events.db` y `__pycache__/` están versionados en git. |
