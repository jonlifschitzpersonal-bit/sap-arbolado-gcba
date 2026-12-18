# Flujo Poda lineal

Podas planificadas por corredor (no por reclamo). Solapa `PODA` del Drive `seguimiento arbolado 2026`.
Estacional: fuerte en invierno, desde ~abril. Fuera de temporada da 0 pendientes y no toca SAP.

Fuente: videollamada con Guido y Alexis del 11/12/2026 (`transcripcion-videollamada-guido.md`, "Poda
lineal") + el video que grabó Jonathan + las órdenes manuales leídas en IW33 el 13/12/2026
(`408404550`/`408404554`, `408386191`, `408386185`, `408384536`).

Guido: *"se va a hacer de la misma manera que el de corte de raíz cuando no tiene aviso; lo único que
va a cambiar es el grupo planificador y esas cosas"*.

| Pieza | Archivo |
|---|---|
| Orquestador | `main_poda_lineal.py` (`--dry-run`, `--no-guardar-sap`, `--limit`, `--fila`, `--seguir-en-error`) |
| Drive | `poda_lineal_client.py` |
| Motor SAP | `sap_poda_lineal.py` |
| Wrapper | `run_poda_lineal.bat` → `scheduler_poda_lineal.log` · tarea `ArboladoGCBA_PodaLineal_Diaria`, **L-V 16:30** (cronograma del cliente, 14/12/2026) |
| Log / skip / memoria | `poda_lineal.log` · `skip_poda_lineal.txt` · `poda_lineal_ordenes.json` |
| Historial | `..\reportes\poda_lineal_historial_YYYY-MM-DD.json` |
| Tests | `test_poda_lineal.py` (no abre SAP ni el Sheet) |

## Solapa PODA

Headers en la **fila 2**, leídos **por nombre** (`resolver_columnas`; falta o repetido ⇒ frena):
`aviso` · `Calle` · `Chapa` · `ARRE` · `ARME` · `Estado SAP` · `Mes de Liquidación` · `clave modelo`
(poda, col AE) · `Clave modelo RP` (retiro, col AF). Una fila = un árbol.

- **Fila lista**: tiene mes de liquidación (cualquier mes: Alexis filtra al liquidar), clave de poda,
  clave de retiro, sin ARRE/ARME y sin aviso.
- **Clave de poda `-`**: la fórmula de Ale para un árbol que no se poda (y las filas "cabecera de
  cuadra"). No es candidata y no se avisa.
- **Una orden = calle + cuadra** (centena de la chapa) del mismo mes. Confirmado con el ejemplo del
  video: filas 1027–1046, Cnel. Díaz 1800–1899 = ARRE 408386191 (20 árboles).

Va al **PDF de Guido**, sin cargar: chapa que no es número, AE o AF vacía, mes ilegible, fila con aviso
(la rama con aviso no está calibrada) y cuadra que ya tiene orden de ese mes.

## SAP

**IW31 (ARRE)**: clase ARRE, `B-VP`. Título = calle + **cuadra de 100 en 100** + ` - PODA LINEAL` (`Zabala 2200`, no la chapa `2278`: Alexis, 17/12/2026). **Sin numeración** (la dirección ya trae la altura, `Av. Costanera Rafael Obligado 1055`, y la chapa numera árboles 1, 2, 3…): cuadra, título y altura de cada poda salen de la dirección → `… Obligado 1000` (Alexis, 17/12/2026). Cl.actv.PM
`V26` ("PODA VERDE 2026"; en la transcripción "B-26"), grupo plan `AR1`, responsable `C14-0001`, fechas
del mes de liquidación.
- **Oper**: todas las AE en orden de fila y después todas las AF, duración 1. **Destinatario** (columna
  de la tabla Oper) = **chapa de la col C**, sólo en las de poda: "la altura" es la de la dirección, no
  la del árbol.
- **Ampliación**: se marcan sólo las de poda → clave de campo `ARB-DG`, sin especie. Se recorren con
  *Primera operación* (`btn[38]`) / *Operación siguiente* (`btn[40]`) verificando la clave del detalle,
  y se vuelve con *Operaciones* (`btn[17]`): **F3 descarta lo cargado**.
- **Emplaz.**: `0022` / `C14` / `MM/AAAA`.
- **Status**: VERI → PROG. SAP la pasa **sola** a `TFIN` al aceptar el ARME (408397018: PROG el 24/11,
  TFIN el 13/12).

**IW36 (ARME)**: `AR3`, `AR-MA-14`, `V26`, INIC → EJEC → TFIN → ACEP, liberar, grabar.

**Drive**: `ARRE` (col E), `ARME` (col F), `Estado SAP` = `REOK`.

## Guardas

- **La tabla Oper muestra 22 filas**: se escribe y se relee con scroll (`VerticalScrollbar.Position`).
  Una operación que no se escribe **corta la orden** (el motor de puntuales sólo deja un warning). La
  verificación relee **todas** las operaciones y sus destinatarios.
- **Una lectura a medias no es una orden incompleta** (18/12/2026): si la tabla no scrollea, se reintenta y
  se reabre la orden; si tampoco, el error dice "no se pudieron releer". Una orden con ARRE y ARME pero sin
  Estado SAP se vuelve a verificar en cada corrida (`reverificar_sin_estado`) y se marca REOK si está bien.
- **Nunca el 'Sí' ciego al salir sin grabar** (`salir_sin_grabar`): lee el popup y sólo aprieta
  'No/No grabar', o 'Sí' si la pregunta es salir perdiendo datos; si no lo entiende, F12 y corta.
- **Memoria anti-duplicado** (`poda_lineal_ordenes.json`), igual que puntuales sin aviso: la marca va
  antes de IW31; ARRE incierta ⇒ la orden se traba hasta que alguien mire; ARRE sin ARME ⇒ se completa
  sola en la corrida siguiente.
- **Cl.actv.PM por año**: un año que no está en `CL_ACTV_PM_POR_ANIO` frena. En 2027 preguntarle a Guido.

## Estado (13/12/2026)

- Calibrado en IW31 **sin grabar** con el ejemplo del video (Cnel. Díaz 1876, 20 árboles = 40
  operaciones): todo coincidió al releer.
- `.bat` probado a mano de punta a punta (0 pendientes).
- **Programado L-V 15:30** (13/12/2026); desde el 14/12/2026, **16:30** (cronograma del cliente:
  aceptaciones a la tarde). Fuera de temporada corre y da 0. Está en el watchdog, el cronograma del
  cliente, el diario, el mensual (KPI: 10 flujos automatizados) y el dashboard.
- **Primera orden**: cuando se cargue, sale un Telegram 🌳 a Jonathan con ARRE + ARME para que Guido
  la revise (`avisar_primera_orden`, una sola vez; marca `poda_lineal_primera_orden_avisada.txt`).

## Preguntas abiertas para Guido


- Ninguna orden manual tiene Destinatario ni `ARB-DG`, aunque los pidió en el video: ¿se exigen?
- Cl.actv.PM de 2027.
- Filas con aviso (~10 %): ¿IW31 igual, o desde el aviso (IW22) como corte de raíz?
- ¿El robot escribe también el ARRE en la fila "cabecera de cuadra" (clave `-`)? En las manuales está.
