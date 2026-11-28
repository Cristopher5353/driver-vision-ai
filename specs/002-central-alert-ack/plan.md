# 002 — Plan técnico

**Spec:** [spec.md](spec.md)

## Resumen

Todo el cambio está en `vision-frontend/src/App.jsx`. Se reemplaza la alarma de 60 repeticiones por un "ding" de un ciclo, con anti-ráfaga, recordatorio mientras haya pendientes y reconocimiento local.

## Diseño

### Constantes (módulo)
- `CHIME_DEDUP_MS = 2000`: ventana en la que no se repite el sonido.
- `CHIME_REMINDER_MS = 30000`: intervalo del recordatorio.

### Audio
- `audioCtxRef` (`useRef`) guarda un único `AudioContext`. `getAudioContext()` lo crea de forma perezosa y lo reanuda si está suspendido.
- Un listener `pointerdown` en `document` (en un `useEffect`) desbloquea el contexto en cada clic hasta que queda `running`; el estado `audioReady` controla el aviso "🔇 Haz clic para activar el sonido".
- `playChime({ force })`: un ciclo de los dos tonos actuales (800 Hz en t=0, 550 Hz en t=0.15 s, 120 ms cada uno). Si `!force` y sonó hace < `CHIME_DEDUP_MS`, no hace nada (`lastChimeRef`).

### Pendientes
- Estado `pendingIds` (array de `id`). El handler STOMP agrega el `id` del evento nuevo (o una clave de respaldo si no hay `id`).
- `acknowledge(id)` y `acknowledgeAll()` quitan pendientes.
- `useEffect([hasPending])` crea un `setInterval(playChime, CHIME_REMINDER_MS)` y lo limpia en el cleanup.

### Closures
- `getAudioContext` y `playChime` son estables (`useCallback` que solo usa refs), así el handler de `subscribe`, registrado una sola vez, nunca usa una versión vieja.

### UI
- Banner: último evento, "N sin atender", botones "Atender" (último) y "Atender todas"; "Cerrar" oculta el banner. `animate-pulse` solo con pendientes (se quita el `animate-bounce`).
- Tabla: badge "SIN ATENDER" y botón "Atender" en filas pendientes.
- Botón de prueba: "🔔 Probar sonido" → `playChime({ force: true })`.

### Verificación
`npm run lint`, `npm run build` y las pruebas manuales de [tasks.md](tasks.md).

## Chequeo de constitución (v1.1)

| Principio | Estado |
|-----------|--------|
| P1 Contrato | Sin cambios en los campos; el frontend solo lee `id` (ya existente en la respuesta del backend). |
| P2 Red no bloquea detección | No afectado (solo frontend). |
| P3 Offline-first | No afectado. |
| P4 Un evento por incidente | No afectado; el anti-ráfaga es solo sonoro, todos los eventos se muestran. |
| P5 Alarma local | No afectado; la alarma de cabina sigue igual. |

## Riesgos

- Los navegadores pueden seguir bloqueando audio hasta el primer gesto: mitigado con el aviso visible.
- En pestañas ocultas, Chrome retrasa los timers: el recordatorio puede llegar más tarde (aceptable).

## Documentación a actualizar al cerrar

`specs/000-baseline/frontend.md` (sección Alarma, "actualizado por 002") y BL-09 en `specs/000-baseline/spec.md`.
