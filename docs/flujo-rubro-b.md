# Flujo RUBRO B ARBOLADO — GCBA Arbolado

> Flujo **de aceptación**: crea la orden **desde el aviso** y la deja aceptada (REOK). Solapa `RUBRO B`
> del Sheet de arbolado. Nombre de cara al cliente: **"Rubro B arbolado"** (Jonathan, 16/12/2026), para
> no confundirlo con "Rubro B: Espacios Verdes", que es el proyecto `..\espacios verdes\`.
> Fuente: videollamada con Alexis del **16/12/2026** ("Videollamada 6" de
> `transcripcion-videollamada-guido.md`), con los valores leídos de las capturas.
> *"Rubro B es igual a emergencia de poda. Lo único diferente es que acá sí tenés número de aviso."*

| Archivo | Rol |
|---|---|
| `rubro_b_client.py` | Lee la solapa por header (fila 1), filtra, escribe por contenido |
| `sap_rubro_b.py` | IW22 (aviso) → ARRE desde el aviso + IW36 (ARME aceptado) + relectura en IW33 |
| `main_rubro_b.py` | Orquestador, memoria anti-duplicado, historial (`..\reportes\rubro_b_historial_*.json`) |
| `test_rubro_b.py` | `py test_rubro_b.py` — no abre SAP ni el Sheet |
| `skip_rubro_b.txt` | `row:N`, el nº de reclamo o la dirección (opcional) |
| `rubro_b.log` · `rubro_b_ordenes.json` | log y memoria anti-duplicado (no van a git) |

**Horario: L-V 10:45** (Jonathan, 16/12/2026), tarea `ArboladoGCBA_RubroB_Diaria` (`run_rubro_b.bat`, copia de
`run_emergencias_poda.bat`; log `scheduler_rubro_b.log`). Cableado completo: watchdog, semáforo, turno de
SAP, verificar Sheet, pendientes, resumen, reportes diario/mensual y cronograma del cliente. Cae dentro
de la ventana de corte de raíz (10:30): si esa sigue corriendo, `turno_sap` lo hace esperar.

## Qué se carga

Una fila = **una orden con una operación**: `CLAVE MODELO` (N) con `CANT` (M) en Dur. (*"siempre va a
quedar una clave sola nada más, que es la de la columna N"*). Candidata: `liquidacion` (S) con un mes,
de cualquier mes como emergencias (pregunta 2), sin ARRE ni ARME y con `Estado SAP` vacío.

No se carga y va al PDF de Guido (con reclamo + dirección):

| Caso | Por qué |
|---|---|
| Sin nº de reclamo (filas 39 y 61 al 16/12) | Va por IW31, pero falta el título y la col A no tiene header (pregunta 3) |
| Dos candidatas con el mismo reclamo | En la solapa hay reclamos con varias filas y una orden (OLLEROS 2270, filas 44–47): no se mostró (pregunta 4) |
| ARRE sin ARME · ARME sin REOK · Estado SAP lleno sin ARRE | igual que emergencias |
| Mes que no es mes · clave vacía / `#N/A` / `-` · CANT que no es número · reclamo con otra forma | no se adivina |
| En SAP: el reclamo ya tiene orden, o no está en INIC/PLAN/VERI | no se le crea otra; se avisa con el nº de orden |
| En SAP: rechaza el grabado del reclamo (falta un campo) | causa conocida: es del área |

## Columnas (fila 1, por nombre)

`Aviso` · `ARRE` · `ARME` · `Estado SAP` · `Especie` · `DAP` · `ALTURA` · `INTERVENCION` · `CANT` ·
`CLAVE MODELO` · `liquidacion`. La **col A (dirección) no tiene header**: se toma la inmediatamente a la
izquierda de `Aviso` y se valida que su header esté vacío o diga `Dirección`. Sólo identifica el caso.

## SAP (fila 96 en la videollamada: aviso `S01338295/26`, ARRE `408407815`, ARME `408407816`)

| Paso | Valor |
|---|---|
| IW22, antes de tocar | si `VIQMEL-AUFNR` tiene orden o el status no es INIC/PLAN/VERI → al informe, sin tocar |
| Título del aviso | + ` - RUBRO B` (tope 40: cede la base, no el sufijo) |
| Status del aviso | INIC → PLAN → VERI |
| Criticidad | **sólo si la prestación es 6.11** (ARBOL: SOLICITUD DE EXTRACCIÓN): Riesgo = `Riesgo Bajo`. Las demás vienen del aviso |
| Grabar | barra E/A → al informe con el texto de SAP. Se relee: VERI + sufijo |
| Crear orden | popup `Abrir orden`: `ARRE` + `C14-0001` (otro popup o ninguno → se corta con lo que dice SAP) |
| Cabecera | `AR1` · `C14-0001` · Cl.actv.PM **`MT1`** · fechas = 1º y último del **mes de liquidación** |
| Oper | 0010 = col N, Dur. = col M. "Tomar texto estándar" → Sí |
| Ampliación | **no** (en el video no se cargó; pregunta 1) |
| Emplaz. | `0022` · `C14` · campo clasif. `MM/AAAA` |
| Status ARRE | VERI → PROG |
| IW36 ARME | superior = modelo = ARRE · `MT1` · `AR3` · `AR-MA-14` · INIC → EJEC → TFIN → ACEP · liberar · grabar |
| Verificación | IW33 de las dos: clase, título, MT1, grupo, responsable, fechas, emplaz., operación + duración, PROG / ACEP |
| Drive | col ARRE, col ARME, `Estado SAP` = `REOK` |

La memoria anti-duplicado se marca **antes** de tocar SAP. Se borra si no se llegó a grabar la orden (o
si el dato no deja). Una ARRE propia que quedó sin ARME se completa sola (busca si el ARME se grabó; si
no, lo crea).

Mecánica reusada (calibrada): IW22 de `sap_extracciones` (status del aviso, criticidad, Crear orden,
popups), lectura de prestaciones de `sap_intervencion`, título con sufijo de `sap_client`, orden y ARME
de emergencias de poda / "Plantaciones".

El camino IW22 es el que le falta a **emergencias con reclamo** (hoy van al PDF): posible reuso, sin
tocar emergencias hasta confirmarlo.

## Uso

```sh
py main_rubro_b.py --dry-run
py main_rubro_b.py --no-guardar-sap   # prepara el 1er reclamo en IW22 y sale sin grabar
py main_rubro_b.py --fila 97
```

Antes de correr a mano: semáforo en verde (`py ..\_alertas\entorno.py`) y sin corrida inminente.

## Preguntas abiertas (Guido / Alexis, 16/12/2026)

1. ¿Lleva Ampliación `ARB-DG` con especie, DAP y altura?
2. ¿Cualquier mes de liquidación, o sólo el en curso?
3. Sin reclamo (IW31): ¿qué título? ¿Le ponen header `Dirección` a la col A?
4. Varias filas con el mismo reclamo: ¿una orden con varias posiciones, u órdenes separadas?
