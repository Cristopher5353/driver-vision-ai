# 002 — Tareas

**Spec:** [spec.md](spec.md) · **Plan:** [plan.md](plan.md)

Se marcan con `[x]` al completarse. Cada tarea indica cómo verificarla.

## Implementación

- [x] **T1 — Audio estable y `playChime`.**
  `audioCtxRef`, desbloqueo por `pointerdown`, aviso de sonido, `playChime` con anti-ráfaga; eliminar `playIndustrialAlarm`.
  *Verifica:* el botón "Probar sonido" suena ~0.3 s.

- [x] **T2 — Pendientes y recordatorio.**
  `pendingIds`, `acknowledge`, `acknowledgeAll`, intervalo de recordatorio con cleanup, handler STOMP con `playChime` estable (`useCallback`).
  *Verifica:* `npm run lint` y `npm run build` sin errores.

- [x] **T3 — UI.**
  Banner con contador y botones, badge y botón por fila.

## Validación manual

- [ ] **T4 — Criterios de aceptación.** Con backend y `npm run dev`:
  - CA1: un POST → un ding, banner, fila "SIN ATENDER".
  - CA2: 5 POST seguidos → un ding, "5 sin atender".
  - CA3: esperar 30 s → recordatorio.
  - CA4: "Atender todas" → sin más recordatorios.
  - CA5: al abrir, aviso de sonido; tras un clic desaparece.
  - CA6: editar `App.jsx` con el dev server → no quedan sonidos.

## Cierre

- [ ] **T5 — Documentación.**
  `specs/000-baseline/frontend.md` y BL-09 en `specs/000-baseline/spec.md`. Cambiar el estado de la spec a "Implementada".
