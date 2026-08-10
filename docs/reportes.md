# Reportes — GCBA Arbolado

Cuatro reportes, todos **read-only**: leen historiales JSON y logs locales, **no tocan SAP ni
Drive** y no modifican ningún flujo de producción. Salen a `C:\Users\GCBA\Desktop\claude\reportes\`
(carpeta a nivel `claude\`, fuera de `arbolado\`).

| Reporte | Script | Cuándo | Salida |
|---|---|---|---|
| Diario consolidado | `generar_reporte_diario.py` | 17:30, **todos los días** (`ArboladoGCBA_ReporteDiario`) | `reporte_consolidado_YYYY-MM-DD.pdf` |
| Mensual | `generar_reporte_mensual.py` | día 1, 08:00 (`ArboladoGCBA_ReporteMensual`) | `reporte_mensual_YYYY-MM.pdf` |
| Semanal para Guido | `..\_alertas\reporte_semanal.py` | lunes 09:00 (`ArboladoGCBA_ReporteSemanal`) | `reporte_semanal_YYYY-MM-DD.pdf` |
| Acumulado histórico | `generar_reporte_historico.py` | a pedido, sin programar | `reporte_junio_YYYY-MM-DD.pdf` |

Además, cada flujo de carga genera su **propio PDF diario** en `arbolado\reportes\`
(`reporte_*.pdf`, `plantaciones_reporte_*.pdf`, etc.) junto a su `*_historial_YYYY-MM-DD.json`.
Las corridas del mismo día se acumulan en el mismo PDF.

---

## Diario consolidado (sesión 26, 24/06/2026)

Junta en **un** PDF el resultado del día de **todos** los flujos (Arbolado + Espacios Verdes). Por
cada flujo muestra si corrió, cuántas órdenes se cargaron OK (con sus números ARRE/ARME o
IW31/IW36) y los errores con su motivo.

**Fuentes:**

- Los `*_historial_YYYY-MM-DD.json` de los 4 flujos que cargan órdenes (puntuales, extracciones,
  agrandar plantera, plantaciones).
- `arbolado.log` parseado para cancelados (`OK: {aviso} cancelado`) y para EEVV
  (`Presupuesto …: OK — IW31=… IW36=…`).
- `extracciones.log` para las cancelaciones de extracciones (marca
  `OK: {aviso} cancelado (extracciones)`), que se muestran como "Cancelados extracciones".
- `..\espacios verdes\ultima_corrida.json` para Rubro B.

Uso manual: `py generar_reporte_diario.py [--fecha YYYY-MM-DD]`.
Wrapper: `run_reporte_diario.bat` (log en `scheduler_reporte.log`).

---

## Mensual (sesión 30, 25/06/2026)

Reporta **un mes calendario**; por defecto el **mes anterior** (`_mes_anterior`), o `--mes YYYY-MM`.

A diferencia del histórico, **filtra TODO por fecha**: los historiales JSON por su `inicio` o por el
nombre del archivo; los cancelados y EEVV desde `arbolado.log` por la fecha de la línea. Y **no usa
el total acumulado del Drive** (que no tiene fecha), por eso refleja sólo lo del mes.

**EEVV** es el único flujo sin historial JSON, y además cambió de formato de log: se cuenta por
**IW36 únicos** de las 2 variantes de línea de éxito (`Presupuesto …: OK — … IW36=` y
`status=OK  IW36=`), deduplicando por número de orden. Las corridas se cuentan por las líneas
`ARBOLADO EEVV — inicio` del mes.

Wrapper `run_reporte_mensual.bat` (log `scheduler_reporte_mensual.log`; sin argumentos = mes
anterior). Tarea registrada con `schtasks /SC MONTHLY /D 1 /ST 08:00 /RL LIMITED /IT` +
`StartWhenAvailable=True`, así corre apenas se prende la máquina si el día 1 estaba apagada.

---

## Semanal para Guido (sesión 40, 03-04/08/2026)

Lo manda el bot de Telegram los **lunes 09:00** con todas las cargas que **no se pudieron hacer**
de lunes a viernes de la semana anterior, por flujo y con el motivo, en castellano. El PDF se
guarda siempre, aunque falle el envío.

Es el **canal B** del sistema de alertas: dato mal cargado → PDF de Guido. Las fallas técnicas van
por el canal A (Telegram instantáneo a Jonathan) y **no** entran acá. La clasificación la decide
`..\_alertas\incidencias.py`. Detalle completo en `..\_alertas\README.md`.

**Dos cosas que no hay que romper al tocarlo:**

1. **Agrupa por identificador, no por motivo.** Una falla deja 2-3 líneas (error de SAP + resumen
   del main + cascada); agrupadas quedan como un caso con varios motivos.
2. **Deduplica la semana.** Un caso sin resolver aparece en *cada* corrida (~25 veces por semana) y
   se muestra una sola vez con "N veces, del dd/mm al dd/mm". `_descartar_redundantes` además saca
   los "sin identificar" que ya están cubiertos por un caso con fila o aviso.

**Gotcha de fechas:** los logs no comparten formato y `extracciones.log` escribe **sin fecha**
(`HH:MM:SS ...`), así que se arrastra la última fecha vista desde el timestamp ISO, el encabezado de
corrida (`corrida 2026-08-04T...`) o la marca del `.bat`.

Lee **los logs de los propios flujos** (`watcher.FUENTES`), no los del scheduler, así entran también
las corridas manuales.

---

## Acumulado histórico (a pedido)

`generar_reporte_historico.py` recorre todos los historiales desde la primera corrida (29/05/2026).
El archivo conserva ese nombre pero el PDF se titula **"Reporte junio"**. Usa **matplotlib**.

- **Pág. 1:** KPIs + 2 tortas (órdenes por flujo, tasa de éxito).
- **Pág. 2:** beneficios e impacto — 4 cajas destacadas (incidencias gestionadas, 100% sin errores
  manuales, horas ahorradas calculadas como incidencias × 5 min, 7 flujos) + 8 beneficios
  cualitativos.
- **Pág. 3:** tabla por flujo con horario programado + agenda de horarios.
- **Pág. 4:** reuniones de relevamiento.

**Incluye los 7 flujos:** los 4 con historial JSON de `arbolado\reportes\`, **Corte de raíz**
(proyecto vecino, `corte-raiz\reportes\historial_*.json`), **Rubro B: Espacios Verdes**
(`espacios verdes\reportes\`), **Cancelar denegados** (del `arbolado.log`) y **Arbolado en espacios
verdes** (solapa EEVV; sin historial JSON → se cuentan las órdenes leyendo la col ORDEN SAP del
Drive, lo que requiere VPN y credenciales; corridas = "s/d").

Los horarios salen del **cronograma del cliente**, no del Task Scheduler de Windows (que tiene menos
tareas).

---

## Cómo se cuenta cada cosa

- Los **flujos de cancelación** NO computan en el total de "órdenes cargadas" ni en la tasa de
  éxito: van a `total_cancel` (en mensual e histórico, vía el set `LABELS_CANCEL`).
- Puntuales y extracciones se cuentan como **dos flujos de cancelación distintos**. El de
  extracciones tiene color propio `#B4876B`.
- Los nombres que aparecen en los PDFs son los **de cara al cliente** ("Agrandar plantera",
  "Plantaciones", "Arbolado en espacios verdes", "Reposiciones ejecutadas", "Rubro B: Espacios
  Verdes"), no los de archivo. **Reposiciones ejecutadas** = `main_reposiciones.py` /
  `reposiciones_historial_*.json`: fue una corrida única (177 órdenes el 10/08/2026), aparece en los
  tres reportes y en el resto de los días simplemente no figura, como cualquier flujo sin historial.
- **Un caso que falló en una corrida y cargó en otra del mismo día NO cuenta como error.** Los tres
  reportes cruzan los errores contra los exitosos del día (`_ident_caso`) y descuentan los que
  terminaron cargados. Sin eso, una caída de SAP a mitad de un lote deja decenas de "errores" que ya
  se resolvieron solos al relanzar, y el PDF le muestra a Guido casos para revisar que no tienen
  nada que revisar (pasó el 10/08: 111 errores falsos). Ojo: esto **bajó los números de error de
  todos los flujos** respecto de los PDFs generados antes del 10/08/2026 — los reportes viejos
  contaban los reintentos como fallas.
