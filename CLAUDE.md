# Proyecto — GCBA Arbolado Público

Automatización de carga diaria de órdenes en SAP para el área de arbolado del Gobierno de la Ciudad de Buenos Aires.

## Leer al inicio de cada sesión — OBLIGATORIO

> **Antes de hacer cualquier cosa, leer TODO lo que sigue, completo, sin saltear nada.**
> El objetivo es que arranques cada sesión siendo un **experto del proyecto**: que conozcas el
> negocio, el flujo técnico, el estado actual del código, los IDs de SAP ya calibrados y **todo
> lo que pasó en cada sesión anterior** (qué se hizo, qué falló, qué se descubrió, en qué estado
> quedó SAP). No asumas ni adivines: si la respuesta está en estos docs, ya la tenés. Si no está,
> preguntarle a Guido.

1. `Flujo_Completo_Arbolado_Puntuales.md` — flujo técnico completo: acceso a sistemas, columnas del Drive, reglas de negocio, pasos exactos de IW22 e IW36
2. `docs/contexto.md` — contexto del cliente, qué automatiza el agente, sistemas involucrados
3. `docs/progreso.md` — estado actual del proyecto, historial de sesiones y tareas pendientes
4. `docs/proximos-pasos.md` — pasos concretos para dejar el proyecto operativo
5. `docs/roadmap.md` — fases del proyecto
6. `docs/transcripcion-videollamada-guido.md` — transcripción de la videollamada de relevamiento con Guido. Fuente de verdad del proceso de negocio: consultar acá ante dudas del flujo. Si algo no está, preguntarle a Guido.
7. `docs/sesiones/` — bitácora por sesión. **Leer TODOS los archivos de esta carpeta, del más antiguo al más reciente, completos.** Cada uno cuenta qué se hizo, qué se descubrió y en qué estado quedó SAP. No leas solo el último: el contexto se construye con toda la historia. Al cerrar cada sesión, crear/actualizar el archivo de esa sesión.
8. `docs/ids-sap-calibrados.md` — referencia técnica de los IDs reales de la SAP Scripting API ya calibrados.
9. **El código fuente del flujo principal**: `main.py`, `drive_client.py`, `sap_client.py`, `report_pdf.py` (PDF diario) y los helpers `sap_inspector.py`, `sap_calibrar.py`. Leerlos para saber exactamente qué hace el script hoy, no solo lo que dicen los docs.
10. `skip_avisos.txt` — lista de números de aviso que `main.py` saltea en cada corrida (avisos en estado raro en SAP). Uno por línea, soporta comentarios con `#`. Cuando Guido los repare, removerlos.
11. `reportes/` — PDFs diarios autogenerados (`reporte_YYYY-MM-DD.pdf`) + `historial_YYYY-MM-DD.json` con las corridas del día. Se acumulan corridas del mismo día en el mismo PDF.
12. **Scripts auxiliares** (prefijo `_`, NO se usan en la corrida diaria): `_inspect_avisos.py`, `_inspect_ordenes.py`, `_inspect_oper_iw32.py` (diagnóstico read-only), `_audit_incompletas.py` (audita Drive), `_reparar_avisos.py` (crea ARME para orden ARRE existente — casos hardcodeados), `_completar_ordenes.py` (agrega posiciones a órdenes incompletas), `_reparar_408327409.py` (reparación puntual sesión 8), **`_cancelar_denegados.py` (cancela avisos col O=denegado/cancelado en IW22 + marca col E=CANC en Drive — sesión 9)**. Ver `docs/proximos-pasos.md` sección 6g/6h para cuándo usar cada uno.
13. **Flujo PLANTACIONES — NO mezclar con puntuales ni con campaña.** Es un flujo aparte, dedicado a la solapa `PLANTACIONES` del Drive (apertura y cierre de plantera). Cuando el usuario diga "corrida de plantaciones" usar **únicamente** `main_plantaciones.py` (orquestador) + `plantaciones_client.py` (Drive) + `sap_plantaciones.py` (SAP, cubre IW31/IW22/IW36 según sub-caso) + `report_plantaciones_pdf.py` (PDF separado en `reportes/plantaciones_reporte_YYYY-MM-DD.pdf`) + `skip_plantaciones.txt`. La especificación completa está en `docs/flujo-plantaciones.md` (filtro: col L = hoy + col F ∈ {INIC, PROG, ""}; sub-casos A/B/C; constantes MT1/AR1/ARC/AR-MA-14/B-VP; estado final = `OPER`). Confirmado con Guido 05/06/2026.
14. **Flujo EEVV (Arbolado dentro de Espacios Verdes) — NO mezclar con los demás.** Solapa `EEVV` del mismo Drive. Cuando el usuario diga "corrida de arbolado eevv" usar **únicamente** `main_eevv.py` (orquestador) + `eevv_drive.py` (Drive) + `skip_eevv.txt`. El motor SAP **se reusa** desde `C:\Users\GCBA\Desktop\claude\espacios verdes\` (`cargar_caso.vbs` + helpers Python de `procesar_caso.py`) porque Guido confirmó que el flujo SAP es 100% idéntico al de "espacios verdes" (IW31 EVRE + IW32 anexa PDF + IW36 EVME, valores fijos EC0/ECH/EVZ14C14/B-EV/COM). Filtro: col P = "pendiente de ejecucion" + col T vacía + col L con PDF; al terminar OK, el nº de IW36 se vuelca en col T. Spec completa en `docs/flujo-eevv.md`. Confirmado con Guido 07/06/2026.
15. **Scheduler operativo + keep-alive SAP + cronograma compartido (sesión 16).** Tareas activas en Windows Task Scheduler (Lun-Vie): **`ArboladoGCBA_Diaria` 13:00** (puntuales + cancelados), **`ArboladoGCBA_Plantaciones_Diaria` 16:00**, **`EspaciosVerdesGCBA_Diaria` 11:00**, **`ArboladoGCBA_EEVV_Diaria` 14:30** (corre desde la carpeta de espacios verdes). Además, **`_sap_keepalive.py`** corre continuamente desde el login (shortcut en carpeta `Startup` de Windows, `ArboladoGCBA_KeepAlive.lnk` → `run_sap_keepalive.bat`): cada 7 min hace un `sendVKey 0` inofensivo si SAP está en menú principal o en una transacción whitelisteada (`ZAVISOSFULL`); si está en otra pantalla NO toca nada. Resuelve `WSAECONNRESET` por inactividad. Cronograma fuente de verdad en Google Sheet `demo` (ID `1uJpFrkMZOtKkhruo-HidNpOfEoDOYxiN4xQcyt1eXwk`), solapa `SAP`, slots cada 15 min, mantenido por `_actualizar_cronograma_sheet.py` (lista `CORRIDAS` editable). Antes de programar una corrida nueva chequear ese cronograma para no superponer con buffers existentes.
17. **Flujo EXTRACCIONES (sesión 17, 10/06/2026) — NO mezclar con los demás.** Solapa `EXTRACCIONES` del mismo Drive. Cuando el usuario diga "corrida de extracciones" usar **únicamente** `main_extracciones.py` + `extracciones_drive.py` + `sap_extracciones.py` + `report_extracciones_pdf.py` + `skip_extracciones.txt`. Filtro: col Z contiene mes en curso + col E ∈ {INIC, PROG} + col L ≠ denegado/cancelado (se aceptan vacío y `SOS`). Flujo: IW22 con aviso (caso normal) o IW31 sin aviso (raro). Delta clave vs `corte-raiz`: paso NUEVO de **Criticidad** en el aviso antes de grabar (campo Riesgo = col Q normalizada — quita prefijo `muy `, lowercase → `bajo`/`medio`/`alto`/`extremo`). Oper: una sola fila con clave de col **AF**, duración 1. Ampliación `ARB-DG` con cols **invertidas** vs corte-raíz: Especie=N, DAP=O, Altura=P. ARRE: AR1/B-VP/C14-0001/MT1, status INIC→VERI→PROG. ARME: título + ` EXT`, MT1/ARC/AR-MA-14, status EJEC + liberar. Estado final col E = `OPER`. Spec completa en `docs/flujo-extracciones.md`. **Calibrado el 11/06/2026** contra aviso S00647762/26: tab `tabsTAB_GROUP_10/tabp10\TAB09`, combo `cmbQMEL-ZZRIESGO` con keys literales `'Riesgo Bajo/Medio/Alto/Extremo'`. `_setear_criticidad` es idempotente (lee valor actual antes de escribir; SAP devuelve el display en MAYÚSCULAS para campos read-only). **Primera carga real OK** ese día: fila 78 → ARRE 408334934 + ARME 408334935. Confirmado con Guido 10/06/2026. **Corrida masiva del resto de junio (sesión 19, 11/06/2026): 8/10 OK** (filas 73/75/79/81/82/83/84/86). Quedaron 2 abortadas por desincronización Drive↔SAP (fila 34 = aviso ya OPER; fila 40 = criticidad Alto/Extremo en conflicto) + 2 incompletas que Ale debe completar (85/91). Antes de la masiva se **portó al flujo la defensa anti-desfase de filas de la sesión 18** (`_localizar_fila_para_escribir` en `extracciones_drive.py`) — la escritura al Drive ya no confía ciegamente en el `row_index`. **Pendiente:** `skip_extracciones.txt` NO está wireado en `main_extracciones.py` todavía, y el flujo sigue sin commitear en git.
18. **Pendiente: flujo "cambiar prestación a extracciones" (sesión 16).** Cuando aparezca un aviso con col O = `cambiar prestacion a extracciones`, codear `_cambiar_prestacion_a_extracciones.py` clonando `_campana_a_poda.py`. Diferencias respecto a campaña: el cambio en SAP NO es la cabecera (`VIQMEL-INGRP`), es la pestaña **Prestaciones** del aviso (TAB11, tabla `tblSAPLIQS0MASSNAHMEN_VIEWER`, campo `ctxtVIQMSM-MNCOD[2,0]`): borrar `6.06` y escribir `6.11` → Enter → manejar popup de opciones → grabar; solapa destino Drive = `EXTRACCIONES` (no `PODA`). IDs ya documentados en `docs/ids-sap-calibrados.md` (sección "IW22 — Pestaña Prestaciones"). Auxiliar `_dump_prestaciones.py` queda en disco para re-calibrar el popup contra el primer aviso real.

**Importante:** ejecutar Python con `py` (no `python`, que en la compu del cliente abre la Microsoft Store).

**Ejecución de comandos:** Claude corre en la compu del cliente (la que tiene SAP + VPN). Por pedido de Guido, **Claude ejecuta SIEMPRE los scripts por sí mismo** (tests, inspector, dry-runs) — no se los dicta a Guido para que los tipee a mano.

## Stack técnico

- **Python 3.x** con `pyautogui` para automatizar SAP GUI (control de mouse/teclado)
- **gspread + google-auth** para leer/escribir Google Drive
- **python-dotenv** para credenciales
- Módulos a desarrollar: `drive_client.py`, `sap_client.py`, `main.py`

## Contexto clave

- El script corre en la **computadora del cliente** (la que tiene SAP instalado), no en la Mac de Jonathan
- La automatización es diaria a las **8:30 AM** vía Windows Task Scheduler
- Credenciales y flujo completo están en `Flujo_Completo_Arbolado_Puntuales.md`
