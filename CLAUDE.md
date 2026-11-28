# CLAUDE.md

Este archivo orienta a Claude Code (claude.ai/code) cuando trabaja con el código de este repositorio.

## Visión general

FleetSafety Monitor: un pipeline de detección de somnolencia del conductor compuesto por tres subproyectos independientes que se comunican por HTTP/WebSocket en localhost. Ver [README.md](README.md) para la descripción del producto; ojo, los nombres de directorios que menciona (`vision-edge`, `fleet-backend`, `detector.py`) están desactualizados — los reales son estos:

```
vision-ia/        Script edge en Python (OpenCV + MediaPipe FaceLandmarker)
vision-backend/   Spring Boot 3.3.2 / Java 17 / Gradle, MongoDB, STOMP WebSocket
vision-frontend/  Dashboard en React 19 + Vite 8 + Tailwind 4
registries.json.txt   Documentos de ejemplo de drowsiness_events para importar en MongoDB
```

## Desarrollo guiado por especificaciones (SDD)

Este proyecto sigue Spec-Driven Development. Las specs viven en `specs/`:

- `specs/constitution.md` — principios no negociables que toda feature debe respetar.
- `specs/000-baseline/` — descripción del sistema tal como existe hoy.
- `specs/NNN-<feature>/` — una carpeta por feature con `spec.md` (qué y por qué), `plan.md` (cómo) y `tasks.md` (pasos verificables).

Reglas:
- Antes de implementar una feature, leer (o crear) su spec. No escribir código sin `spec.md` y `plan.md` aprobados.
- Implementar tarea por tarea según `tasks.md`, marcando cada una al completarla.
- Si la implementación obliga a desviarse de la spec, actualizar primero la spec y avisar.
- Las specs se escriben en español; los identificadores, nombres de campos y fragmentos de código, en inglés.

## Flujo de datos

1. `vision-ia/main.py` lee la webcam y calcula el Eye Aspect Ratio (EAR) a partir de los landmarks de MediaPipe; si EAR < `EAR_THRESHOLD` (0.21) durante ≥ `TIME_THRESHOLD` (1.5 s), emite un pitido local y dispara **un solo** evento por incidente (latch `ALERT_TRIGGERED`). `VEHICLE_ID`/`DRIVER_ID` son constantes hardcodeadas en `main.py`.
2. `vision-ia/api_client.py` hace POST del payload JSON a `http://localhost:8080/api/v1/events/drowsiness` en un hilo en segundo plano (para no bloquear los FPS de OpenCV). Si falla o la respuesta no es 2xx, guarda el payload en la cola SQLite local (`vision-ia/database.py`, archivo `offline_events.db`); un hilo daemon `sync_worker` reintenta los registros pendientes cada 15 s y los borra al recibir 200/201.
3. `DrowsinessEventController` (POST) guarda el evento vía `DrowsinessEventService` en MongoDB (`fleet_safety_db`, fuerza `status = "CRITICAL"`, el timestamp por defecto es el momento actual) y luego publica el evento guardado en el tópico STOMP `/topic/alerts`.
4. `vision-frontend/src/App.jsx` (app de un solo componente) carga el historial con `GET /api/v1/events/drowsiness[?vehicleId=]` (los 50 más recientes por timestamp desc), se suscribe a `/topic/alerts` mediante el endpoint SockJS `/ws-fleet`, reproduce una alarma con Web Audio y antepone el nuevo evento a la lista. Las URLs del backend (`http://localhost:8080`) están hardcodeadas en `App.jsx`.

Contrato del payload (Python → backend → frontend): `vehicleId`, `driverId`, `earValue`, `durationSeconds`, `timestamp` (UTC ISO-8601 `...Z`). Cambiar un campo exige actualizar `main.py`, `DrowsinessEventRequest`/`DrowsinessEvent` (Java) y `App.jsx`.

## Comandos

Requisitos previos: JDK 17, Node, Python con `opencv-python mediapipe numpy requests`, MongoDB en `localhost:27017`.

Backend (`cd vision-backend`):
- Ejecutar: `./gradlew bootRun` (puerto 8080)
- Tests: `./gradlew test`; un solo test: `./gradlew test --tests "com.fleetsafety.fleetsafety.FleetsafetyApplicationTests"` (el único test es de carga de contexto y necesita MongoDB corriendo)

Frontend (`cd vision-frontend`):
- `npm install`, `npm run dev` (http://localhost:5173), `npm run build`, `npm run lint`
- No hay test runner configurado. Los navegadores bloquean el audio hasta que haya un gesto del usuario — hacer clic una vez en el botón "🚨 Probar Alarma (1x)".

Edge (`cd vision-ia`):
- `python main.py` — debe ejecutarse desde `vision-ia/` porque `face_landmarker.task` y `offline_events.db` se resuelven relativos al directorio actual. Pulsar `q` en la ventana de video para salir. Usa `winsound` en Windows y la campana de la terminal en otros sistemas.

## Notas

- CORS se configura en `config/CorsConfig.java`; el WebSocket permite todos los orígenes (`setAllowedOriginPatterns("*")`).
- `offline_events.db` y `__pycache__` están actualmente versionados en git.
- El paquete Java es `com.fleetsafety.fleetsafety` (domain, dto, repository, service, controller, config); Lombok está disponible.
