# Roadmap — GCBA Arbolado Público

## Fase 1 — Relevamiento y documentación ✅
- [x] Videollamada de relevamiento con el cliente
- [x] Mapeo completo del flujo IW22 + IW36
- [x] Resolución de todas las dudas técnicas con el cliente
- [x] PDF de plan para aprobación del cliente
- [x] Documento técnico exportable (PDF + Markdown)

## Fase 2 — Aprobación y setup inicial
- [ ] Cliente aprueba el PDF del plan
- [ ] Acordar pricing (setup + mensual)
- [ ] Acceso a la computadora con SAP instalado
- [ ] Instalar Python y dependencias en la compu con SAP
- [ ] Configurar acceso a Google Drive API (service account o OAuth)
- [ ] Configurar credenciales en archivo `.env`

## Fase 3 — Desarrollo del script
- [ ] `drive_client.py`: leer solapa puntuales, filtrar INIC, agrupar por aviso
- [ ] `sap_client.py`: automatizar IW22 (orden completa con Oper, Ampliación, Emplazamiento)
- [ ] `sap_client.py`: automatizar IW36 (ARME completo)
- [ ] `drive_client.py`: escribir resultados en cols C, D, E
- [ ] `main.py`: orquestador completo con manejo de errores y logging
- [ ] Modo dry-run para verificar sin tocar SAP

## Fase 4 — Testing
- [ ] Dry-run: verificar lectura del Drive sin tocar SAP
- [ ] Test con una sola fila (la más antigua con estado INIC)
- [ ] Verificar en SAP que todos los campos de la orden son correctos
- [ ] Verificar en Drive que cols C, D, E se actualizaron correctamente
- [ ] Test con aviso de múltiples posiciones
- [ ] Test completo con todas las filas INIC del día

## Fase 5 — Puesta en producción
- [ ] Configurar scheduler (Windows Task Scheduler) para 8:30 AM diarios
- [ ] Definir manejo de errores: log de filas fallidas, notificación al equipo
- [ ] Validación en producción durante primera semana
- [ ] Entrega y cierre

## Fase 6 — Mejoras futuras (post-lanzamiento)
- [ ] Extender automatización a otras prestaciones: corte de raíces, excepciones, plantaciones, poda lineal, emergencias
- [ ] Dashboard de monitoreo: filas procesadas, errores, tiempos
- [ ] Notificación automática por email/WhatsApp al terminar la carga diaria
- [ ] Manejo automático de reintentos en caso de error de SAP o VPN
- [ ] Soporte para otras solapas del Drive (además de puntuales)
