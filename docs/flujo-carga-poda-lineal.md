# Flujo Carga de órdenes de poda lineal

El **relevamiento** de la poda lineal: la empresa tiene que ir a podar con un número de orden, así que
la orden se crea **antes** de ejecutar y queda en `OPER`, sin aceptar. Cuando la cuadra se ejecuta y
tiene mes de liquidación, la acepta el otro flujo (**Aceptación · Poda lineal**,
`flujo-poda-lineal.md`, rama "la orden ya existe").

Fuente: videollamada con Alexis del 22/12/2026 (`transcripcion-videollamada-guido.md`, videollamada 7;
Granola `not_7xuq46wya25lva`). Orden de ejemplo grabada en la reunión: **Bullrich 20, ARRE
`408411226`, ARME `408411228`** (filas 882–888).

Nombre de cara al cliente: **Carga de órdenes · Poda lineal** (ID interno `carga_poda_lineal`; clave
corta de los scripts de `_alertas`: "Carga de poda lineal").

| Pieza | Archivo |
|---|---|
| Orquestador | `main_carga_poda_lineal.py` (`--dry-run`, `--no-guardar-sap`, `--limit`, `--fila`, `--seguir-en-error`, `--disparador X` sólo para probar) |
| Drive | `carga_poda_lineal_client.py` (reusa `resolver_columnas`, `FilaPoda`, `OrdenPoda` y `escribir` de `poda_lineal_client.py`) |
| Motor SAP | `sap_poda_lineal.py`: `crear_arre` (el mismo de la aceptación) + `crear_arme(..., aceptar=False)` |
| Log / skip / memoria | `carga_poda_lineal.log` · `skip_carga_poda_lineal.txt` · `carga_poda_lineal_ordenes.json` |
| Historial | `..\reportes\carga_poda_lineal_historial_YYYY-MM-DD.json` |
| Tests | `test_carga_poda_lineal.py` · `..\_alertas\test_canal_poda_lineal_existentes.py` |
| Horario | L-V **11:00** (`ArboladoGCBA_CargaPodaLineal_Diaria` → `run_carga_poda_lineal.bat`, log `scheduler_carga_poda_lineal.log`), desde el 23/12/2026. Corre sin cargar nada hasta que Alexis confirme el disparador |

## Qué se carga

Solapa `PODA`, headers en la fila 2 por nombre (los mismos que la aceptación).

- **Una orden = un bloque**: Alexis deja un renglón en blanco entre cuadra y cuadra (*"la agrupación eso
  se lo organizás vos"* — *"sí, correcto"*). El bloque tiene que ser **una calle + una cuadra**
  (centena), como en la aceptación.
- **Fila candidata**: tiene el **disparador** en Estado SAP, **no** tiene mes de liquidación (con mes
  la crea y la acepta directo la aceptación) y no tiene ARRE / ARME.
- **Disparador SIN DEFINIR** (`carga_poda_lineal_client.DISPARADOR = None`): el audio quedó ilegible
  (*"pongamos por el estado S…"*). Mientras sea `None`, el flujo no carga nada y lo dice en el log.
  Para probar: `--dry-run --disparador INIC`.
- **Mes de la orden = el de la carga** (fechas, campo clasif. y Cl.actv.PM), como la del ejemplo
  (01.12–31.12.2026, `12/2026`).

Va al **PDF de Guido**, sin cargar, y **el bloque entero espera**: fila sin chapa numérica (va de
destinatario), sin AE o sin AF, con un reclamo en la col A, bloque que mezcla cuadras, la misma cuadra
en dos bloques, y cuadra que ya tiene una orden abierta (ARRE en `OPER` sin mes).

## SAP

**IW31 (ARRE)**: idéntica a la aceptación (`sap_poda_lineal.crear_arre`): `ARRE`, `B-VP`, título calle +
cuadra + ` - PODA LINEAL`, `AR1`, `C14-0001` (Alexis usa `CUADC14`: *"es el mismo"*), Cl.actv.PM del
mes, Oper AE + AF con Dur. 1 y destinatario = chapa en las de poda, ampliación `ARB-DG` en las de
poda, Emplaz. `0022` / `C14` / `MM/AAAA`, VERI → PROG.

**IW36 (ARME)**: **`ARC`** ("Contratistas DGARB"), `AR-MA-14`, Cl.actv.PM del mes, INIC → **`EJEC`**
sólo, **liberar**, grabar. Se verifica en IW33: `ARC`, `EJEC` y status de sistema `LIB.`.

**Drive**: ARRE, ARME y Estado SAP = **`OPER`** en todas las filas del bloque (Alexis pone la ARRE sólo
en la primera; el flujo la escribe en todas, como la aceptación).

**Cl.actv.PM** (`sap_poda_lineal.CL_ACTV_PM_POR_MES`): `V26` en 2026; `V27` de enero a abril de 2027.
El invierno es `P27`, pero no se dijo desde qué mes: un mes que no está en la tabla **frena**.

## Guardas

Las de la aceptación (`flujo-poda-lineal.md`): tabla Oper con scroll, salir sin grabar sin el 'Sí'
ciego, relectura en IW33 antes de escribir al Drive. **Memoria anti-duplicado** con la marca antes de
IW31, clave `carga :: calle :: cuadra :: MM/AAAA`; una ARRE incierta de la misma cuadra en otro mes
(corte grabando el 31, reintento el 1º) también traba la orden. ARRE anotada sin ARME → ERROR en cada
corrida hasta que alguien lo cree.

## Preguntas abiertas (para Alexis)

1. ¿Qué marca pone en la col G para que la IA cree la orden de una cuadra? (¿`INIC`?)
2. ¿Desde qué mes de 2027 pasa de `V27` a `P27`, y cuándo vuelve?
3. Fila de la cuadra sin chapa (el ejemplo Bullrich: sólo la 882 tiene `20`): ¿destinatario = la de la
   primera fila, o se completa?
