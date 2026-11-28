# 000 — Contratos

Contratos entre componentes tal como existen hoy. Cualquier cambio aquí está sujeto al principio **P1** de la [constitución](../constitution.md).

## 1. Payload de evento (edge → backend)

Lo construye `main.py` y lo recibe `DrowsinessEventRequest`.

| Campo             | JSON   | Java      | Regla actual                                              |
|-------------------|--------|-----------|-----------------------------------------------------------|
| `vehicleId`       | string | `String`  | Constante `VEHICLE_ID` en el edge.                        |
| `driverId`        | string | `String`  | Constante `DRIVER_ID` en el edge.                         |
| `earValue`        | number | `Double`  | `round(avg_ear, 3)`; siempre < 0.21 al momento del envío. |
| `durationSeconds` | number | `Double`  | `round(elapsed_time, 2)`; siempre ≥ 1.5 al momento del envío. Es la duración **al disparar**, no la duración total del episodio. |
| `timestamp`       | string | `Instant` | UTC, formato `%Y-%m-%dT%H:%M:%SZ` (sin milisegundos). Momento del disparo, no del envío. |

Ejemplo:

```json
{
  "vehicleId": "BUS-104",
  "driverId": "DRIVER-882",
  "earValue": 0.142,
  "durationSeconds": 1.52,
  "timestamp": "2026-08-02T03:15:22Z"
}
```

Los eventos reenviados desde la cola SQLite usan exactamente el mismo payload (con su `timestamp` original).

## 2. API REST

Base: `http://localhost:8080` · Controlador: `DrowsinessEventController`.

### `POST /api/v1/events/drowsiness`

- **Body:** payload de la sección 1 (`Content-Type: application/json`).
- **Validación:** ninguna (ver BL-03).
- **Reglas de servidor:**
  - `status` se fija siempre en `"CRITICAL"`.
  - Si `timestamp` es nulo, se usa `Instant.now()`.
  - Se genera `id` (ObjectId de MongoDB como string).
- **Respuesta:** `201 Created` con el evento guardado (sección 4).
- **Efecto secundario:** tras guardar, publica el mismo objeto en `/topic/alerts`.
- **Éxito para el edge:** cualquier código `200` o `201`.

### `GET /api/v1/events/drowsiness[?vehicleId={id}]`

- **Sin `vehicleId`** (o vacío/espacios): los 50 eventos más recientes, por `timestamp` descendente.
- **Con `vehicleId`:** todos los eventos de ese vehículo, por `timestamp` descendente, **sin límite** (ver BL-04).
- **Respuesta:** `200 OK` con un arreglo de eventos (sección 4).

## 3. WebSocket (STOMP sobre SockJS)

| Elemento               | Valor                                     |
|------------------------|-------------------------------------------|
| Endpoint de handshake  | `http://localhost:8080/ws-fleet` (SockJS) |
| Broker simple          | prefijo `/topic`                          |
| Prefijo de aplicación  | `/app` (sin `@MessageMapping` en uso)     |
| Orígenes permitidos    | `*`                                       |
| Tópico de alertas      | `/topic/alerts`                           |

**Mensaje en `/topic/alerts`:** un único evento serializado en JSON (sección 4), uno por cada POST exitoso. El servidor no envía ningún otro mensaje.

## 4. Evento persistido / respuesta (`DrowsinessEvent`)

Es la forma que devuelven el POST y el GET y que se difunde por WebSocket:

```json
{
  "id": "66ac1f…",
  "vehicleId": "BUS-104",
  "driverId": "DRIVER-882",
  "earValue": 0.142,
  "durationSeconds": 1.52,
  "timestamp": "2026-08-02T03:15:22Z",
  "status": "CRITICAL"
}
```

`timestamp` se serializa como cadena ISO-8601 (`write-dates-as-timestamps: false` en `application.yaml`).

**Valores de `status` observados:**

| Valor       | Origen                                              |
|-------------|-----------------------------------------------------|
| `CRITICAL`  | Asignado por el backend a todo evento nuevo.        |
| `REVIEWED`  | Solo en los datos de ejemplo (`registries.json.txt`). |
| `RESOLVED`  | Solo en los datos de ejemplo (`registries.json.txt`). |

El frontend muestra `CRITICAL` en rojo y cualquier otro valor en ámbar.

## 5. MongoDB

| Elemento     | Valor                                              |
|--------------|----------------------------------------------------|
| URI          | `mongodb://localhost:27017/fleet_safety_db`        |
| Colección    | `drowsiness_events`                                |
| Índices      | `vehicleId` (`@Indexed`), `timestamp` (`@Indexed`) |
| Campos       | `_id`, `vehicleId`, `driverId`, `earValue`, `durationSeconds`, `timestamp` (Date), `status`, `_class` |

Los datos de ejemplo están en `registries.json.txt` (formato Extended JSON, `timestamp` como `{"$date": …}`). Ver BL-10 sobre `_class`.

## 6. Cola offline (SQLite, edge)

| Elemento   | Valor                                                     |
|------------|-----------------------------------------------------------|
| Archivo    | `offline_events.db` (relativo al directorio actual, `vision-ia/`) |
| Tabla      | `pending_events`                                          |

| Columna      | Tipo    | Regla                                                |
|--------------|---------|------------------------------------------------------|
| `id`         | INTEGER | PK autoincremental.                                   |
| `payload`    | TEXT    | Payload de la sección 1 serializado con `json.dumps`. |
| `created_at` | TEXT    | Momento del encolado, `datetime.utcnow().isoformat()` (sin `Z`). |
| `status`     | TEXT    | Por defecto `'PENDING'`; nunca se actualiza (BL-08).  |

Ciclo de vida: `INSERT` al fallar el envío → `SELECT … WHERE status = 'PENDING'` cada 15 s → `DELETE` tras un 200/201.
