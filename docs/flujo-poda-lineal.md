# Flujo Poda lineal — Aceptación de órdenes de poda lineal

Podas planificadas por corredor (no por reclamo). Solapa `PODA` del Drive `seguimiento arbolado 2026`.
Estacional: fuerte en invierno, desde ~abril. Fuera de temporada da 0 pendientes y no toca SAP.

Nombre de cara al cliente: **Aceptación · Poda lineal** ("aceptación de órdenes de poda lineal",
Jonathan, 22/12/2026). La orden del **relevamiento**, antes de ejecutar, la crea otro flujo:
**Carga de órdenes · Poda lineal** (`flujo-carga-poda-lineal.md`). Este hace dos pasadas:

1. **Cuadra con mes de liquidación y sin orden** → crea ARRE + ARME aceptado (lo de abajo, desde el
   11/12/2026).
2. **Cuadra que ya tiene orden** (la carga la dejó en `OPER`) y cuyos árboles ya tienen el mes →
   acepta ese ARME en **IW32** con lo ejecutado (sección "La orden ya existe", 22/12/2026).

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
- **Ampliación: no se carga** (`CARGAR_AMPLIACION = False`; Alexis, 23/12/2026: *"eso no hay que cargarlo
  en poda lineal"*; ninguna orden manual la tiene). Hasta ese día iba la clave de campo `ARB-DG` en las de
  poda, sin especie, como en el video del 11/12. La mecánica quedó calibrada: se recorren con *Primera operación* (`btn[38]`) / *Operación siguiente* (`btn[40]`) verificando la clave del detalle,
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
- **Scrollear un ARME aceptado en IW33 abre ventanas** (ficha de la operación externa + "Error" por el
  grupo de artículos) que traban la tabla: `_cerrar_fichas_de_operacion` las cierra (18/12/2026).
- **Una lectura a medias no es una orden incompleta** (18/12/2026): si la tabla no scrollea, se reintenta y
  se reabre la orden; si tampoco, el error dice "no se pudieron releer". Una orden con ARRE y ARME pero sin
  Estado SAP se vuelve a verificar en cada corrida (`reverificar_sin_estado`) y se marca REOK si está bien.
- **Nunca el 'Sí' ciego al salir sin grabar** (`salir_sin_grabar`): lee el popup y sólo aprieta
  'No/No grabar', o 'Sí' si la pregunta es salir perdiendo datos; si no lo entiende, F12 y corta.
- **Memoria anti-duplicado** (`poda_lineal_ordenes.json`), igual que puntuales sin aviso: la marca va
  antes de IW31; ARRE incierta ⇒ la orden se traba hasta que alguien mire; ARRE sin ARME ⇒ se completa
  sola en la corrida siguiente.
- **Cl.actv.PM por mes** (`CL_ACTV_PM_POR_MES`): `V26` en 2026, `V27` de enero a abril de 2027 (Alexis,
  22/12/2026). El invierno es `P27`, desde cuándo lo avisa Alexis: un mes que no está **frena**.

## La orden ya existe (2ª pasada, 22/12/2026)

Alexis: *"todos estos hay que aceptarlos, nada más que en este caso ya la orden la tiene generada"*.
Paso a paso en la videollamada 7 (ARME `408386253` y `408388048` en pantalla).

**Cómo está en el Drive** (leído el 22/12/2026): la carga deja una **fila cabecera** por cuadra (`Zabala
| 2.300,00 | 2400` = del 2300 al 2400, clave `-` o vacía, sin mes) con ARRE + ARME + `OPER` — hay 88
así. Las **filas de árboles** de la ejecución se agregan después, con el ARME y el mes.

- **Se agrupa por ARME, sólo con las filas de árboles** (`poda_lineal_client.agrupar_existentes`). La
  cabecera (`es_cabecera`: sin clave de poda y sin mes) no da operaciones ni se toca. La ARRE muchas
  veces está sólo en la primera fila.
- **Una orden por cuadra** (`ordenes_de_su_cuadra`; Alexis, 23/12/2026: *"poda lineal es por cuadra …
  tenga o no tenga la orden en el renglón"*): el árbol con mes y sin nº entra en el ARME de su cuadra —el
  de los árboles de ese mes o el de la cabecera de la carga— y **nunca se le crea otra orden**. Al aceptar
  se le anota el ARME. La cuadra de la cabecera se lee también de `2.300,00` y `5600 5700`.
- **Fila sin chapa**: destinatario = la de la primera fila de la orden.
- **Entra** cuando todos los árboles del ARME tienen el mismo mes. **El Estado SAP del Drive no decide**:
  Zabala 2300 decía `REOK` en el Drive con el ARME en `EJEC` en SAP. Lo decide SAP al abrirlo: `ACEP` →
  se comparan sus claves con las del Drive (`diferencia_claves`, cantidad por cantidad; Alexis: *"verificar
  que coincidan todas las claves modelos volcadas con el mes"*). Iguales: se anota en
  `poda_lineal_aceptadas.json` (`claves_ok`) y no se vuelve a abrir (`ya_aceptadas` en el historial, no
  cuenta como orden). Distintas: PDF, con qué falta y qué sobra, y no se toca nada.
- **Espera y va al PDF**: árboles con y sin mes, meses distintos, Estado SAP que no es
  `OPER`/`INIC`/`REOK`/vacío, AE / AF / chapa faltantes, y árboles sin nº cuya cuadra tiene **más de una
  orden** (no se sabe en cuál van) o una **ya aceptada** (no admite cambios).

**IW32 sobre el ARME** (`sap_poda_lineal_aceptar.py`, portado de aceptación de extracciones): status
`ACEP` → no se toca; fuera de `EJEC`/`TFIN` → PDF. Grupo plan → `AR3`; Oper **igual a la ejecución**
(AE en orden de fila, después AF, Dur. 1, destinatario = chapa en las de poda y vacío en las de retiro;
lo que sobra **se borra**, de abajo hacia arriba) y se relee **antes** de grabar; campo clasif. = mes de
liquidación; TFIN → ACEP; liberar si no está; grabar; releer en IW33. Drive: `REOK` en las filas de
árboles, y el ARME en las que no lo tenían.

**Hasta el OK de Jonathan la pasada sólo lee** (`main_poda_lineal.ACEPTAR_EXISTENTES_HABILITADO =
False`): verifica en IW33 cuáles ya están aceptados y deja esperando el resto sin tocar SAP. La primera real: `--fila N --primera-real`.
**Borrar operaciones en IW32** usa `sap_aceptar_extracciones.BTN_BORRAR_OPERACION`, el mismo botón que
aceptación de extracciones: mientras no esté calibrado, un ARME con operaciones de más no se toca
(falla nuestra, Telegram).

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

- (22/12) ¿Desde qué mes de 2027 va `P27`? Alexis avisa.
- Filas con aviso (~10 %): ¿IW31 igual, o desde el aviso (IW22) como corte de raíz?
- ¿El robot escribe también el ARRE en la fila "cabecera de cuadra" (clave `-`)? En las manuales está.
