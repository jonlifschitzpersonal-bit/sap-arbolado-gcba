# Roadmap — GCBA Arbolado Público

> **Histórico. No refleja el estado actual.** Las fases 5 y 6 figuran como pendientes pero el
> scheduler, el manejo de errores y las notificaciones están en producción desde junio, y el
> proyecto se extendió a 7 flujos. Estado real en [`estado.md`](estado.md).

## Fase 1 — Relevamiento y documentación ✅
- [x] Videollamada de relevamiento con el cliente
- [x] Mapeo completo del flujo IW22 + IW36
- [x] Resolución de todas las dudas técnicas con el cliente
- [x] PDF de plan para aprobación del cliente
- [x] Documento técnico exportable (PDF + Markdown)

## Fase 2 — Aprobación y setup inicial ✅
- [x] Cliente aprueba el PDF del plan (29/05/2026)
- [ ] Acordar pricing (setup + mensual)
- [x] Acceso a la computadora con SAP instalado
- [x] Instalar Python 3.11.9 y dependencias
- [x] Configurar Google Drive API (service account + credentials.json)
- [x] Dry-run exitoso: 141 avisos INIC detectados

## Fase 3 — Desarrollo del script ✅
- [x] `drive_client.py`: leer PUNTUALES, filtrar INIC, agrupar por aviso, escribir C/D/E
- [x] `main.py`: orquestador con logging, dry-run y flag --aviso
- [x] `sap_client.py`: reescrito con SAP Scripting API (win32com)
- [x] IDs SAP mapeados para IW22 completo (aviso, orden, Oper, Ampliación, Emplazamiento, estados)
- [x] IDs de IW36 (acceso + detalle)
- [x] Clarificar avisos con múltiples números en col B — Guido los vincula en SAP, siempre llega un número por celda

## Fase 4 — Testing ✅
- [x] **IW22 + IW36 + Drive end-to-end** completos.
- [x] Drive (cols C, D, E) actualizándose ✅
- [x] Fix Duración (`DAUNO[13]`), popup texto estándar = Sí, liberación ARME por menú.
- [x] Respuestas de Guido aplicadas (Cl.actv.PM=PPU, Gpo.plan=ARC, Resp.pto.tr=AR-MA-14, emplazamiento OK, NO hay QA).
- [x] **Primeras corridas masivas (29/05, sesión 7)**: 2 lotes de 10.
- [x] **Corrida masiva completa (30/05, sesión 8)**: 116/118 OK en 4h. 117 órdenes totales del día.
- [x] **Fix bug filtro sin tildes** (sesión 8) + reparación automática de 35 órdenes que habían quedado incompletas.
- [x] Test con aviso de múltiples posiciones (muchos en la corrida masiva).
- [x] Reporte PDF por día + skip list + scripts auxiliares de mantenimiento.

## Fase 5 — Puesta en producción
- [ ] Configurar scheduler (Windows Task Scheduler) para 8:30 AM diarios
- [ ] Definir manejo de errores y notificaciones
- [ ] Validación en producción durante primera semana
- [ ] Entrega y cierre

## Fase 6 — Mejoras futuras (post-lanzamiento)
- [ ] Extender a otras prestaciones: corte de raíces, extracciones, plantaciones, poda lineal, emergencias
- [ ] Dashboard de monitoreo: filas procesadas, errores, tiempos
- [ ] Notificación automática por email/WhatsApp al terminar la carga diaria
- [ ] Reintentos automáticos ante errores de SAP o VPN
- [ ] Soporte para otras solapas del Drive
