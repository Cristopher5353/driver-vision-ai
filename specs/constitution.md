# Constitución de FleetSafety Monitor

**Versión:** 1.1 · **Fecha:** 2026-11-04

Este documento reúne los principios no negociables del sistema. Toda spec, plan y cambio de código debe respetarlos. Si una feature necesita romper alguno, primero se enmienda la constitución (ver [Gobernanza](#gobernanza)).

Los principios de esta versión **no son aspiracionales**: describen garantías que el código ya cumple hoy. Cada uno indica dónde se cumple actualmente.

---

## P1 — El contrato del payload es la fuente de verdad

**Enunciado.** Los tres componentes (edge, backend y frontend) comparten un único contrato de evento:

| Campo             | Tipo     | Formato                          |
|-------------------|----------|----------------------------------|
| `vehicleId`       | string   | identificador del vehículo       |
| `driverId`        | string   | identificador del conductor      |
| `earValue`        | number   | EAR promedio, 3 decimales        |
| `durationSeconds` | number   | segundos con ojos cerrados, 2 decimales |
| `timestamp`       | string   | UTC ISO-8601 terminado en `Z`    |

La definición detallada vive en [000-baseline/contracts.md](000-baseline/contracts.md).

**Justificación.** Los componentes están desacoplados y no hay un esquema compartido ni generación de código. Un cambio en un solo lado rompe el flujo en silencio.

**Cómo se verifica.** Todo cambio en un campo debe:
1. documentarse antes en `contracts.md` (o en el `contracts.md` de la spec de la feature), y
2. aplicarse en el mismo cambio a [main.py](../vision-ia/main.py) (construcción del `payload`), [DrowsinessEventRequest.java](../vision-backend/src/main/java/com/fleetsafety/fleetsafety/dto/DrowsinessEventRequest.java), [DrowsinessEvent.java](../vision-backend/src/main/java/com/fleetsafety/fleetsafety/domain/DrowsinessEvent.java) y [App.jsx](../vision-frontend/src/App.jsx).

**Lo violaría:** renombrar, quitar o cambiar el tipo o el formato de un campo en un componente sin hacerlo en los demás; enviar `timestamp` en hora local.

**Dónde se cumple hoy:** `main.py:99-105`, DTO y entidad Java, render de la tabla y el banner en `App.jsx`.

---

## P2 — La detección nunca se bloquea por la red

**Enunciado.** Ni el envío de eventos al backend ni la lectura de una fuente de video remota (p. ej. una cámara IP) bloquean el bucle de detección. Ambos ocurren en hilos dedicados; el bucle solo consume resultados ya disponibles.

**Justificación.** Si el bucle se bloquea (timeout de red, backend caído, cámara Wi-Fi sin señal), se dejan de analizar fotogramas, la ventana deja de responder y un conductor dormido puede pasar inadvertido.

**Cómo se verifica.** Dentro del bucle principal de `main.py` no hay llamadas a `requests` ni lecturas bloqueantes de una fuente remota (`VideoCapture.read()` sobre una URL). El bucle solo invoca funciones que delegan en `threading.Thread` o que devuelven al instante el último dato disponible.

**Lo violaría:** llamar a `requests.post` directamente desde el bucle; esperar (`join`) a un hilo de red; leer o reconectar una cámara IP desde el bucle; agregar llamadas síncronas a servicios externos.

**Dónde se cumple hoy:** `send_drowsiness_event` en [api_client.py](../vision-ia/api_client.py) lanza un hilo daemon por evento; `sync_worker` corre en su propio hilo. Las fuentes remotas de video se rigen por la feature [001](001-esp32-cam-source/spec.md).

---

## P3 — Offline-first: un evento detectado no se descarta

**Enunciado.** Si el envío de un evento falla (sin conexión, timeout o respuesta distinta de 200/201), el evento se guarda en la cola local SQLite. Un evento solo se elimina de la cola tras una confirmación 200/201 del backend.

**Justificación.** Los vehículos operan con conectividad intermitente. Un incidente de somnolencia es un dato de seguridad y no puede perderse por un corte de red.

**Cómo se verifica.** Cualquier ruta de error del envío termina en `save_event_locally`; `delete_event` solo se llama tras un 200/201.

**Lo violaría:** descartar eventos al fallar el envío; borrar de la cola antes de confirmar; limitar la cola descartando eventos sin una regla explícita aprobada en una spec.

**Dónde se cumple hoy:** `_send` y `sync_worker` en [api_client.py](../vision-ia/api_client.py); cola en [database.py](../vision-ia/database.py). Límite conocido: un evento que está en vuelo cuando el proceso termina puede perderse (ver BL-13 en la spec base).

---

## P4 — Un evento por incidente

**Enunciado.** Un episodio continuo de ojos cerrados genera **un único** evento hacia el backend, aunque la alarma local siga sonando mientras dure.

**Justificación.** Evita inundar el backend y el dashboard con eventos duplicados y mantiene las métricas (total de incidentes) con significado.

**Cómo se verifica.** El envío está protegido por un latch que solo se rearma cuando el episodio termina (EAR ≥ umbral o no se detecta cara).

**Lo violaría:** enviar un evento por fotograma o por segundo mientras dura el episodio; rearmar el latch con un temporizador.

**Dónde se cumple hoy:** latch `ALERT_TRIGGERED` en `main.py:98-113`.

---

## P5 — La alarma local no depende de la red

**Enunciado.** La alarma sonora en el vehículo se activa únicamente a partir de la detección local, sin depender del backend, de la red ni del dashboard.

**Justificación.** El objetivo primario es despertar al conductor. La alerta a la torre de control es secundaria.

**Cómo se verifica.** `play_alarm_beep()` se invoca antes y de forma independiente al envío del evento; no hay condición sobre el estado de la red.

**Lo violaría:** condicionar la alarma a una respuesta del backend; mover la decisión de alarmar al servidor.

**Dónde se cumple hoy:** `main.py:92-95`.

---

## Gobernanza

- **Jerarquía:** constitución > spec (`spec.md`) > plan (`plan.md`) > tareas (`tasks.md`) > código. Ante un conflicto, prevalece el documento de nivel superior.
- **Enmiendas:** un principio solo se agrega, cambia o elimina con un cambio explícito a este archivo que incluya la nueva versión, la fecha, el motivo y la spec que lo motivó (en el [Historial](#historial)).
- **Versionado:** la versión mayor sube cuando se elimina o redefine un principio; la menor, cuando se agrega o aclara uno.
- **Revisión:** cada `plan.md` debe incluir una sección "Chequeo de constitución" que confirme el cumplimiento de P1–P5 o enlace la enmienda correspondiente.

## Historial

| Versión | Fecha      | Cambio                                         |
|---------|------------|------------------------------------------------|
| 1.0     | 2026-11-04 | Versión inicial, derivada del código existente. |
| 1.1     | 2026-11-04 | P2 se amplía a la lectura de fuentes de video remotas. Motivo: [001-esp32-cam-source](001-esp32-cam-source/spec.md). |
