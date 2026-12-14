# Flujo EEVV — Arbolado dentro de Espacios Verdes

> **Este flujo es exclusivo de la solapa EEVV del sheet de arbolado.
> NO mezclar con puntuales (`main.py`), plantaciones (`main_plantaciones.py`),
> cancelados (`_cancelar_denegados.py`), campaña (`_campana_a_poda.py`) ni
> con el proyecto vecino "espacios verdes" stand-alone.
> Cuando el usuario pida "corrida de arbolado eevv" → usar SOLO `main_eevv.py`.**

Documentado el **07/06/2026** (pedido del cliente). Reusa el motor SAP
calibrado del proyecto `C:\Users\GCBA\Desktop\claude\espacios verdes`
(transacciones IW31 + IW32 + IW36 con valores fijos EVRE/EVME/EC0/ECH/
EVZ14C14/B-EV/COM) — Guido confirmó que es 100% idéntico.

---

## Archivos del flujo

| Archivo | Rol |
|---|---|
| `eevv_drive.py` | Lectura/escritura solapa EEVV del Drive |
| `main_eevv.py`  | Orquestador — filtro, descarga PDF, corre VBS, escribe Drive |
| `skip_eevv.txt` | Skip list (formato `row:N`) |
| `docs/flujo-eevv.md` | Este archivo |
| — | Motor SAP: **se reusa** `cargar_caso.vbs` + helpers de `..\espacios verdes\` |

---

## Solapa Drive — estructura

| Fila | Contenido |
|---|---|
| 1 | Headers (FECHA DE CARGA / ESPACIO / REFERENCIA / INTERVENCION / ... / LINK PRESUPUESTO MANTELECTRIC / MONTO / ok ale / aprobacion sharon / ESTADO / FECHA DE APROBACION / ... / ORDEN SAP / Mes de Liquidacion / ...) |
| 2+ | Datos |

### Columnas usadas por el flujo

| Col | Header | Uso |
|---|---|---|
| B  | ESPACIO | nombre del espacio — va en el **título** de la orden + logging |
| K  | PRESUPUESTO MANTELECTRIC | nº de presupuesto (ej `20.013`) — **clave de agrupación** + va en el **título** |
| L  | LINK PRESUPUESTO MANTELECTRIC | URL al PDF en Drive (de ahí se parsea el `file_id`) |
| P  | ESTADO | driver del filtro (`pendiente de ejecucion`) |
| T  | ORDEN SAP | destino del nº de IW36 al terminar |

## Título de la orden (Guido 26/06/2026)

El título de la orden SAP se arma como **`ID + N° de presupuesto + nombre del
espacio`** (mismo criterio que Rubro B). Particularidad de EEVV: **el `ID` NO
está en el sheet** — vive **dentro del PDF** del presupuesto, en la línea
`ID: EV-14-076`. El flujo lo extrae con `_extraer_id_eevv()` (regex
`ID\s*:\s*(EV-..-...)`, confirmado en los 17 PDFs locales). El nº de presupuesto
sale de la **col K** y el nombre del espacio de la **col B**. Se reusa el helper
`armar_titulo()` de `procesar_caso.py` (une las partes no vacías, quita tildes,
trunca a 40 chars = límite del campo KTEXT de SAP; el espacio va último para que
el recorte caiga ahí y no en el ID/presupuesto). Si el PDF no trae el ID, se
arma el título sin él (presupuesto + espacio) y se loguea warning.

Ejemplo: `EV-14-076 20052 PARQUE TRES DE FEBRERO -`.

> **Antes** (hasta 25/06/2026) el título salía del nombre del espacio
> (`compactar_titulo`). Cambió a pedido de Guido para los dos flujos de espacios
> verdes (Rubro B y EEVV).

## Agrupación por presupuesto (sesión 21 — 11/06/2026)

Un mismo presupuesto suele venir **dividido en varias filas** (un ítem por fila:
distintas especies/intervenciones del mismo PDF). Guido confirmó: **mismo nº de
presupuesto (col K) = UNA sola orden**, y ese nº de orden se escribe en **todas**
las filas del presupuesto.

- `FilaEEVV.cluster_key()` agrupa por col K normalizada; si la col K está vacía,
  cae al `file_id` del PDF (mismo PDF = mismo presupuesto); último recurso, la
  propia fila (nunca fusiona filas desconocidas).
- `main_eevv.py` arma los clusters, procesa **una fila representante** por cluster
  (descarga el PDF, corre el VBS una vez) y escribe el mismo nº de orden en todas
  las filas del grupo. `--limit N` ahora limita **presupuestos** (órdenes), no filas.
- Si las filas de un mismo presupuesto apuntaran a PDFs distintos, se loguea
  warning y se usa el PDF de la fila representante (revisar el Drive).

> **Antes** (sesión 15): se creaba una orden por fila → para el presupuesto
> `20.013` (filas 25/26/27) quedaron 3 órdenes duplicadas (4699269/4699651/4699653)
> donde debía haber 1. Pendiente de consolidar a mano en SAP (decisión de Guido).

---

## Filtro

```
col P (ESTADO) normalizada ∈ {"pendiente de ejecucion", "realizado"}
AND col T (ORDEN SAP) vacía
AND col L (LINK PRESUPUESTO) no vacía
```

Otros valores comunes de col P: `presupuesto entregado` y `solicitado`,
que **NO se procesan**. Guido confirmó el **25/06/2026** que el filtro debe
tomar **siempre `pendiente de ejecucion` + `realizado`** (las órdenes que
faltaban cargar estaban en estado `realizado`). `presupuesto entregado` es
una etapa previa y queda deliberadamente afuera. Los estados procesables
viven en `ESTADOS_PROCESABLES` (set) en `eevv_drive.py`.

---

## Por qué reusamos el motor de espacios verdes

El flujo SAP es idéntico al de la prestación "espacios verdes":

| Campo | Valor |
|---|---|
| Clase de orden IW31 | `EVRE` |
| Clase de orden IW36 | `EVME` |
| Ubicación técnica   | `B-EV` |
| Clave actividad     | `COM` |
| Grupo plan IW31     | `EC0` |
| Grupo plan IW36     | `ECH` |
| Puesto responsable  | `EVZ14C14` |
| Emplazamiento       | `0022` |
| Área empresa        | `C14` |
| Estados IW31        | `INIC → VERI → PROG` |
| Estados IW36        | `INIC → EJEC` + liberar + grabar |
| Clasificación       | `MM/YYYY` del mes actual |

`main_eevv.py` solo lee de un sheet distinto y vuelca el resultado en una
columna distinta — toda la lógica SAP (más de 800 líneas de VBS calibradas
en producción + extracción de claves del PDF con pdfplumber) la hereda
intacta del proyecto vecino.

**Implicancia:** si Guido pide cambiar algo en el flujo SAP, se cambia
una vez en `..\espacios verdes\cargar_caso.vbs` y vale para los dos flujos.

---

## Uso

```sh
py main_eevv.py                  # corrida normal (procesa todos los pendientes)
py main_eevv.py --dry-run        # lista qué procesaría sin tocar nada
py main_eevv.py --limit 1        # lote acotado (recomendado para la 1ª corrida)
py main_eevv.py --fila 24        # solo la fila N
py main_eevv.py --continue-on-error
                                 # default: STOP al primer error (seguro).
                                 # con el flag continúa con los siguientes.
```

Prerrequisitos cada vez que se corre:

- VPN FortiClient conectada.
- SAP GUI abierto + sesión logueada (cualquier pantalla — el VBS navega con `/n`).
- Carpeta `C:\Users\GCBA\Desktop\claude\espacios verdes\` accesible (es donde
  vive el motor SAP que se reusa).

---

## Comportamiento ante errores

- Por default **stop al primer error** (mismo patrón que espacios verdes).
  Filas posteriores quedan sin tocar — se reintentan en la próxima corrida.
- En cada error: log en `arbolado.log`, fila queda con col T vacía → vuelve a
  aparecer en el filtro del próximo `main_eevv.py`.
- Skip list `skip_eevv.txt` para excluir filas crónicamente problemáticas
  (formato `row:N`, una por línea).

---

## Scheduler

Programado en **Windows Task Scheduler** como `ArboladoGCBA_EEVV_Diaria`,
Lun-Vie a las **14:00 ART** (cronograma del cliente del 14/12/2026, después de
Rubro B de las 13:45). Ejecuta `run_eevv.bat` que hace:

1. `_preflight.py` — verifica VPN + SAP GUI logueado + Drive accesible. Si
   falla aborta sin tocar SAP y deja alerta en el Escritorio.
2. `_reset_sap.py` — vuelve SAP al menú principal limpio.
3. `main_eevv.py --continue-on-error` — procesa todas las filas pendientes;
   si una falla, sigue con las siguientes.
4. `_alertar.py` — analiza el log final y deja `ALERTA_EEVV_FECHA.txt` o
   `ESTADO_EEVV.txt` en el Escritorio.

Logs en `scheduler_eevv.log`. Requisitos al ejecutarse:
- VPN FortiClient conectada.
- SAP GUI abierto + sesión iniciada (cualquier pantalla — el VBS navega
  con `StartTransaction`).

Para deshabilitar / habilitar / re-registrar:

```powershell
# Ver estado
Get-ScheduledTask -TaskName "ArboladoGCBA_EEVV_Diaria"

# Deshabilitar temporalmente
Disable-ScheduledTask -TaskName "ArboladoGCBA_EEVV_Diaria"

# Re-habilitar
Enable-ScheduledTask -TaskName "ArboladoGCBA_EEVV_Diaria"

# Ejecutar manualmente (independiente del horario)
Start-ScheduledTask -TaskName "ArboladoGCBA_EEVV_Diaria"
```

---

## Pendientes / a confirmar con Guido

- Si el filtro debe ampliarse a `realizado` (hoy solo `pendiente de ejecucion`).
- Si en algún momento la col L deja de ser hipervínculo y pasa a ser chip de
  Drive, agregar fallback con `chipRuns` (igual a `drive_helpers.obtener_file_id_pdf`
  de espacios verdes).
- Si se quiere integrar al scheduler diario (sugerencia: slot a definir,
  distinto a las 11:00 que ya usa `EspaciosVerdesGCBA_Diaria`).

---

## Historial consolidado (movido del CLAUDE.md el 06/08/2026)

Este bloque vivía en el `CLAUDE.md` del proyecto y se cargaba en todas las sesiones. Se movió acá,
que es donde corresponde: se lee cuando se toca este flujo.

### Motor SAP reusado
El motor SAP **se reusa** desde `C:\Users\GCBA\Desktop\claude\espacios verdes\` (`cargar_caso.vbs`
+ helpers Python de `procesar_caso.py`) porque Guido confirmó que el flujo SAP es 100% idéntico al
de "espacios verdes": IW31 EVRE + IW32 anexa PDF + IW36 EVME, valores fijos `EC0` / `ECH` /
`EVZ14C14` / `B-EV` / `COM`. Confirmado con Guido el 07/06/2026.

### Filtro
Col P ∈ {`pendiente de ejecucion`, `realizado`} + col T vacía + col L con PDF. Al terminar OK, el
nº de IW36 se vuelca en col T.

**Sesión 28 (25/06/2026):** Guido amplió el filtro para que tome SIEMPRE `pendiente de ejecucion`
**y** `realizado` — antes solo `pendiente de ejecucion`. **NO** incluye `presupuesto entregado`,
que es una etapa previa. Los estados procesables están en el set `ESTADOS_PROCESABLES` de
`eevv_drive.py`.

### Agrupación por presupuesto (sesión 21, 11/06/2026)
Varias filas con el mismo nº de presupuesto (col K = "PRESUPUESTO MANTELECTRIC") son **UNA sola
orden**. `main_eevv.py` procesa una fila representante por presupuesto y escribe el mismo nº de
orden en todas las filas del grupo (`FilaEEVV.cluster_key()`; fallback al `file_id` del PDF si la
col K está vacía). Antes creaba una orden por fila, con duplicados reales: el presupuesto 20.013
(filas 25/26/27) quedó con 3 órdenes, pendiente de consolidar a mano.

### Guarda anti-duplicado (sesión 39, 30/07/2026)
La fila 4 tenía el **mismo `file_id` de PDF** que las filas 83/85, ya cargadas como IW36 `4707449`,
y estaba a un reintento de crear una orden duplicada en producción. Dos causas:

1. `cluster_key()` usaba la col K y sólo caía al `file_id` si la col K estaba **vacía** — la fila 4
   trae el texto `PRESUPUESTANDO`, que no es un número. Ahora la col K sirve como clave **sólo si
   contiene algún dígito**.
2. Más de fondo: **el clustering no alcanza**, porque `leer_pendientes` descarta las filas que ya
   tienen col T *antes* de agrupar, así que la pendiente queda sola en su grupo igual. Por eso
   `leer_pendientes` arma ahora un mapa `file_id → (orden, filas)` con las filas **ya cargadas**
   (`ya_cargadas`) y **omite** toda pendiente cuyo PDF ya esté cargado, logueando el nº de orden y
   las filas de origen. El fallback de smart-chip se extendió a esas filas.

**NO escribe nada al Drive:** si el caso es legítimo, Guido/Ale copian el nº a mano.

### Smart-chip en la col L (sesión 34, 07/07/2026)
Si el link del preciario se pega como **chip de Drive** en vez de URL de texto, `get_all_values` no
ve la URL y el caso se saltea en silencio. El fix lee el chip vía Sheets API (`_leer_uris_col_L`).
Relacionado: ante un 404 del service account, revisar si el link de la col L quedó viejo — no
asumir que el archivo se borró.
