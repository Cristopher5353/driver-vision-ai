# 000 — Backend (`vision-backend`)

Servicio central que recibe los eventos del edge, los persiste en MongoDB y los difunde en tiempo real al dashboard.

## Stack

Java 17 · Spring Boot 3.3.2 · Gradle (wrapper incluido) · `spring-boot-starter-web`, `spring-boot-starter-data-mongodb` y `spring-boot-starter-websocket` · Lombok declarado pero no usado (las clases tienen getters y setters manuales).

Paquete raíz: `com.fleetsafety.fleetsafety`.

## Componentes

| Capa        | Clase                         | Responsabilidad |
|-------------|-------------------------------|-----------------|
| controller  | `DrowsinessEventController`   | Expone `POST` y `GET /api/v1/events/drowsiness`; tras guardar, publica en `/topic/alerts` con `SimpMessagingTemplate`. |
| service     | `DrowsinessEventService`      | Convierte el request en entidad, aplica las reglas de negocio y elige la consulta de historial. |
| repository  | `DrowsinessEventRepository`   | `MongoRepository` con `findTop50ByOrderByTimestampDesc()` y `findByVehicleIdOrderByTimestampDesc(vehicleId)`. |
| domain      | `DrowsinessEvent`             | Documento de `drowsiness_events` con índices en `vehicleId` y `timestamp`. |
| dto         | `DrowsinessEventRequest`      | Cuerpo del POST (sin `id` ni `status`). |
| config      | `CorsConfig`                  | CORS global: `/**`, orígenes `*`, métodos GET/POST/PUT/DELETE/OPTIONS, headers `*`, credenciales permitidas. |
| config      | `WebSocketConfig`             | STOMP: broker simple `/topic`, prefijo `/app`, endpoint `/ws-fleet` con SockJS y orígenes `*`. |

## Reglas de negocio

1. **Creación de un evento** (`processAndSaveEvent`):
   - Copia `vehicleId`, `driverId`, `earValue` y `durationSeconds` sin validar (BL-03).
   - `timestamp` = el del request o, si es nulo, `Instant.now()`.
   - `status` = `"CRITICAL"` siempre.
   - Guarda con `repository.save`.
2. **Difusión:** el controlador publica el evento **ya guardado** (con `id`) en `/topic/alerts`, de forma síncrona y antes de responder. Si el guardado falla, no se publica nada y la excepción produce una respuesta 500 por defecto de Spring.
3. **Consulta de historial** (`getRecentEvents`):
   - Con `vehicleId` no vacío: todos los eventos del vehículo, del más reciente al más antiguo.
   - Sin él: los 50 más recientes.
4. No hay endpoints para actualizar ni borrar eventos, ni para cambiar su `status`.

Los contratos detallados están en [contracts.md](contracts.md).

## Configuración (`application.yaml`)

| Clave                                          | Valor                                       |
|------------------------------------------------|---------------------------------------------|
| `spring.application.name`                      | `fleet-safety-backend`                      |
| `spring.data.mongodb.uri`                      | `mongodb://localhost:27017/fleet_safety_db` |
| `server.port`                                  | `8080`                                      |
| `spring.jackson.serialization.write-dates-as-timestamps` | `false` (fechas ISO-8601)         |
| `spring.jackson.date-format`                   | `StdDateFormat`                             |

No hay perfiles ni variables de entorno.

## Tests

`FleetsafetyApplicationTests.contextLoads()` es el único test: verifica que el contexto arranque y necesita MongoDB disponible en `localhost:27017`. No hay tests de controlador, de servicio ni de integración del WebSocket (BL-12).

## Ejecución

- `./gradlew bootRun` levanta el servicio en el puerto 8080.
- `./gradlew test` ejecuta los tests.

## Brechas relacionadas

BL-02, BL-03, BL-04, BL-05, BL-07, BL-10, BL-12 (ver [spec.md](spec.md#brechas-conocidas)).
