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

## Fase 3 — Desarrollo del script ✅ (pendiente calibración)
- [x] `drive_client.py`: leer PUNTUALES, filtrar INIC, agrupar por aviso, escribir C/D/E
- [x] `main.py`: orquestador con logging, dry-run y flag --aviso
- [x] `sap_client.py`: reescrito con SAP Scripting API (win32com)
- [x] IDs SAP mapeados para pantalla principal IW22
- [ ] Calibrar IDs de popups: Crear orden, Oper, Ampliación, Emplazamiento
- [ ] Calibrar IDs de IW36
- [ ] Clarificar y manejar avisos con múltiples números en col B (esperando respuesta de Guido)

## Fase 4 — Testing ← EN CURSO
- [ ] Test con aviso único (fila 19: S00449390/26) — calibra todos los IDs faltantes
- [ ] Verificar orden en SAP (todos los campos correctos)
- [ ] Verificar Drive (cols C, D, E actualizadas)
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
