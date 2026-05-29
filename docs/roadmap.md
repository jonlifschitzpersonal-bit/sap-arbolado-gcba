# Roadmap — GCBA Arbolado Público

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

## Fase 4 — Testing ← EN CURSO
- [x] **IW22 end-to-end** validado en avisos frescos (S00460626, S00462133): orden + Drive OK
- [x] Verificar Drive (cols C, D, E actualizadas) ✅
- [ ] **IW36/ARME**: flaky por Cl.actv.PM rechazada (`PPU`→`'?'`) — bloqueado por duda a Guido
- [ ] Confirmar con Guido: Cl.actv del ARME, popup "Tomar texto estándar", limpieza de órdenes de prueba, entorno QA
- [ ] Test con aviso de múltiples posiciones
- [ ] Test completo con todas las filas INIC del día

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
