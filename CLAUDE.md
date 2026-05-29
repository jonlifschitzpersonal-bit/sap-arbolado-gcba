# Proyecto — GCBA Arbolado Público

Automatización de carga diaria de órdenes en SAP para el área de arbolado del Gobierno de la Ciudad de Buenos Aires.

## Leer al inicio de cada sesión

1. `Flujo_Completo_Arbolado_Puntuales.md` — flujo técnico completo: acceso a sistemas, columnas del Drive, reglas de negocio, pasos exactos de IW22 e IW36
2. `docs/contexto.md` — contexto del cliente, qué automatiza el agente, sistemas involucrados
3. `docs/progreso.md` — estado actual del proyecto y tareas pendientes
4. `docs/proximos-pasos.md` — pasos concretos para dejar el proyecto operativo
5. `docs/roadmap.md` — fases del proyecto
6. `docs/transcripcion-videollamada-guido.md` — transcripción de la videollamada de relevamiento con Guido. Fuente de verdad del proceso de negocio: consultar acá ante dudas del flujo. Si algo no está, preguntarle a Guido.
7. `docs/sesiones/` — bitácora por sesión (una nueva por cada sesión de trabajo). **Leer el archivo más reciente al iniciar**, para saber qué se hizo, qué se descubrió y en qué estado quedó SAP. Al cerrar cada sesión, crear/actualizar el archivo de esa sesión.
8. `docs/ids-sap-calibrados.md` — referencia técnica de los IDs reales de la SAP Scripting API ya calibrados.

## Stack técnico

- **Python 3.x** con `pyautogui` para automatizar SAP GUI (control de mouse/teclado)
- **gspread + google-auth** para leer/escribir Google Drive
- **python-dotenv** para credenciales
- Módulos a desarrollar: `drive_client.py`, `sap_client.py`, `main.py`

## Contexto clave

- El script corre en la **computadora del cliente** (la que tiene SAP instalado), no en la Mac de Jonathan
- La automatización es diaria a las **8:30 AM** vía Windows Task Scheduler
- Credenciales y flujo completo están en `Flujo_Completo_Arbolado_Puntuales.md`
