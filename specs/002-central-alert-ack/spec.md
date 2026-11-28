# 002 — Alerta de la central con reconocimiento

**Estado:** Aprobada (2026-11-05) · **Fecha:** 2026-11-05 · **Constitución:** v1.1 · **Componente:** `vision-frontend`

## Problema

Cada evento que llega por `/topic/alerts` dispara `playIndustrialAlarm(60)`: unos 21 s de pitido continuo. Además:

- Las alarmas se suman: si llegan varios eventos seguidos (por ejemplo, el `sync_worker` del edge vacía la cola offline de una vez), suenan varias superpuestas.
- No hay forma de silenciarlas ni de indicar que el operador ya está atendiendo el caso (BL-09).
- `globalAudioCtx` se declara dentro del componente y se reinicia en cada render: el botón de prueba desbloquea un `AudioContext` distinto del que usa la suscripción WebSocket.
- Los intervalos no se limpian al desmontar (con HMR pueden quedar sonidos huérfanos).

Un pitido largo en la central no despierta al conductor (eso lo hace la alarma de cabina, P5) y genera **fatiga de alarmas** en el operador.

## Objetivo

Que el dashboard avise al operador con un sonido corto, insista solo mientras haya eventos **sin atender**, y permita reconocerlos.

## Historias de usuario

**H1 — Aviso corto.** Como operador de la central, quiero un sonido breve al llegar un evento, para enterarme sin quedar aturdido.

**H2 — Recordatorio.** Como operador, quiero que el sonido se repita cada cierto tiempo mientras haya eventos sin atender, para no olvidar ninguno.

**H3 — Reconocer.** Como operador, quiero marcar un evento (o todos) como atendido, para que deje de sonar el recordatorio.

**H4 — Sin ráfagas.** Como operador, quiero que varios eventos que llegan juntos produzcan un solo aviso sonoro.

## Criterios de aceptación

| ID  | Criterio |
|-----|----------|
| CA1 | Un evento nuevo produce un solo ciclo de dos tonos (~0.3 s), muestra el banner y marca la fila como "SIN ATENDER". |
| CA2 | Cinco eventos en menos de 2 s producen un único sonido y el banner indica "5 sin atender". |
| CA3 | Con eventos sin atender, el sonido se repite cada 30 s. |
| CA4 | "Atender" en una fila o "Atender todas" en el banner quita la marca; sin pendientes, no hay más recordatorios. |
| CA5 | Tras el primer clic en la página, el `AudioContext` queda desbloqueado y es el mismo que usan las alertas del WebSocket. Mientras no lo esté, se muestra un aviso para activar el sonido. |
| CA6 | Al desmontar o recargar por HMR no quedan intervalos sonando. |
| CA7 | Sin cambios en el contrato del payload ni en backend o edge. |

## Fuera de alcance

- Persistir el reconocimiento en el backend (estados `NEW → ACKNOWLEDGED → RESOLVED`, BL-05). El reconocimiento es local al navegador y se pierde al recargar; los eventos del historial inicial no se marcan como pendientes.
- Severidad o escalado por patrón (varios eventos del mismo conductor).
- El KPI "Última Sincronización" (sigue en BL-09).
