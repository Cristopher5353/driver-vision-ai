# 000 — Frontend (`vision-frontend`)

Dashboard web ("Torre de Control de Fatiga en Tiempo Real") que muestra el historial de incidentes y alerta al operador en tiempo real.

## Stack

React 19 · Vite 8 · Tailwind CSS 4 (`@tailwindcss/vite`) · `@stomp/stompjs` 7 · `sockjs-client` 1.6 · `lucide-react` (íconos) · ESLint 10. No hay router, gestor de estado, cliente HTTP ni test runner.

Toda la lógica vive en un único componente: `src/App.jsx`.

## Estado del componente

| Estado        | Uso                                                |
|---------------|----------------------------------------------------|
| `events`      | Lista mostrada en la tabla y base de los KPIs.     |
| `latestAlert` | Último evento recibido por WebSocket (banner).     |
| `isConnected` | Estado de la conexión STOMP.                       |

## Comportamiento

### Carga inicial
Al montar el componente, `fetch('http://localhost:8080/api/v1/events/drowsiness')` (sin filtro → top 50) reemplaza `events`. Si falla, solo se registra en la consola; la tabla queda vacía.

### Tiempo real
- Cliente STOMP sobre `SockJS('http://localhost:8080/ws-fleet')`, con `reconnectDelay: 5000`.
- Al conectar: `isConnected = true` y suscripción a `/topic/alerts`.
- Por cada mensaje:
  1. `playIndustrialAlarm(60)`.
  2. `latestAlert = evento`.
  3. El evento se antepone a `events` (la lista crece sin tope en memoria).
- Al desconectar: `isConnected = false`. Los errores STOMP se registran en la consola.
- Al desmontar: `stompClient.deactivate()`.

### Alarma (Web Audio API)
- `AudioContext` creado de forma perezosa y reanudado si está suspendido.
- Cada ciclo consta de dos pulsos senoidales: 800 Hz en t=0 y 550 Hz en t=0.15 s, de unos 120 ms cada uno, con envolvente de ganancia (pico 0.3).
- Los ciclos se repiten cada 350 ms: 60 por evento (~21 s), sin forma de silenciarlos (BL-09).
- Los navegadores bloquean el audio hasta que haya un gesto del usuario: el botón **"🚨 Probar Alarma (1x)"** inicializa el contexto y reproduce un ciclo.

## Interfaz

1. **Botón "Probar Alarma (1x)"** (arriba a la izquierda).
2. **Header:** título "FleetSafety Monitor", subtítulo e indicador de WebSocket: "EN VIVO" (verde) o "DESCONECTADO" (rojo).
3. **Banner de alerta** (solo si hay `latestAlert`): vehículo, conductor, EAR detectado y duración con ojos cerrados. Se cierra con "Cerrar Alerta"; un evento nuevo lo reemplaza.
4. **KPIs:**
   - *Total Incidentes:* `events.length`.
   - *Eventos Críticos:* cantidad de eventos con `status === 'CRITICAL'`.
   - *Última Sincronización:* texto fijo "Base de incidentes" (no se calcula; BL-09).
5. **Tabla "Historial de Eventos de Fatiga":** columnas Estado (rojo si es `CRITICAL`, ámbar si no), Vehículo, Conductor, Valor EAR, Ojos Cerrados (`{durationSeconds}s`) y Fecha y Hora (`toLocaleString()` del navegador o "N/A"). Si no hay eventos, muestra "No hay incidentes registrados." La key de cada fila es `id`, o el índice si no hay `id`.

## Configuración

URLs del backend hardcodeadas en `App.jsx` (`http://localhost:8080`); no se usan variables `VITE_*` (BL-06). El servidor de desarrollo corre en `http://localhost:5173`.

## Comandos

`npm install` · `npm run dev` · `npm run build` · `npm run lint` · `npm run preview`.

## Brechas relacionadas

BL-04, BL-06, BL-09, BL-12 (ver [spec.md](spec.md#brechas-conocidas)).
