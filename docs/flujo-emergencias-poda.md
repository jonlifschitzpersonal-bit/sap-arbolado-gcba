# Flujo EMERGENCIAS DE PODA — GCBA Arbolado

> Flujo **de aceptación**: crea la orden y la deja aceptada (REOK). Solapa `EMERGENCIAS PODA`.
> No mezclar con poda lineal (solapa `PODA`, una orden por cuadra) ni con puntuales.
> Fuente: videollamada con Alexis del **15/12/2026** (`transcripcion-videollamada-guido.md`,
> "Videollamada 5"), valores leídos de las capturas.

| Archivo | Rol |
|---|---|
| `emergencias_poda_client.py` | Lee la solapa por header, filtra, escribe por contenido |
| `sap_emergencias_poda.py` | IW31 (ARRE) + IW36 (ARME aceptado) + relectura en IW33 |
| `main_emergencias_poda.py` | Orquestador, memoria anti-duplicado, historial |
| `test_emergencias_poda.py` | `py test_emergencias_poda.py` |
| `skip_emergencias_poda.txt` | `row:N` o la dirección (opcional) |
| `emergencias_poda.log` · `emergencias_poda_ordenes.json` | log y memoria anti-duplicado (no van a git) |

**Horario: L-V 11:30**, tarea `ArboladoGCBA_EmergenciasPoda_Diaria` (`run_emergencias_poda.bat`,
log `scheduler_emergencias_poda.log`), Jonathan 15/12/2026. Alexis: *"lo que es para cargar aparece
más a fin de mes"*: el resto del mes da 0 pendientes y no toca SAP. Cableado como poda lineal
(watchdog, semáforo, turno de SAP, verificar Sheet, pendientes, resumen y reportes diario/mensual).

## Qué se carga

Una fila = un árbol = **una orden**. Candidata: `Mes de Liquidación` (V) con un mes, **de cualquier
mes** (el anterior también), sin ARRE ni ARME y con `Estado SAP` vacío.

No se carga y va al PDF de Guido (siempre con la dirección):

| Caso | Por qué |
|---|---|
| Nº de reclamo en Chapa / Ubicación (filas 11–12 al 15/12) | Guido: van desde el aviso (IW22); ese camino no está hecho |
| ARRE sin ARME (que no dejó este flujo) | ídem |
| ARRE + ARME con Estado ≠ REOK | puede no estar aceptado; revisar |
| Estado SAP lleno sin ARRE | cargada a mano sin anotar: una orden de más se paga |
| Mes que no es un mes · clave W o X vacía / `#N/A` / `-` | no se adivina |
| Altura o DAP que no son número | SAP no deja salir de la Ampliación |

Especie, altura o DAP **vacíos sí cargan** (*"la orden siempre carga"*).

## Columnas (fila 2, por nombre)

`Calle` · `Chapa` · `Ubicación` · `ARRE` · `ARME` · `Estado SAP` · `Especie` · `Altura` · `DAP` ·
`Mes de Liquidación` · `Clave modelo RP` · y **`clave modelo` anclada a la izquierda de `Clave modelo
RP`**: hay otra `Clave Modelo` en la Z (bloque MANTELECTRIC) que normaliza igual. Si la W no dice
`clave modelo`, el flujo frena (`EstructuraCambiada`).

## SAP

| Paso | Valor |
|---|---|
| IW31 | `ARRE`, ubicación técnica `B-VP` |
| Título | `Calle Chapa Ubicación` + ` - EME PODA` (tope 40: cede la base, no el sufijo) |
| Cabecera | `AR1` · `C14-0001` · Cl.actv.PM `EME` · fechas = 1º y último día del **mes de liquidación** |
| Oper | 0010 = col W (poda), 0020 = col X (retiro), duración 1 |
| Ampliación 0010 | `ARB-DG` + Especie (`USR00`) / Altura copa (`USR05`) / DAP (`USR04`), recortados al MaxLength y releídos |
| Emplaz. | `0022` · `C14` · campo clasif. `MM/AAAA` del mes de liquidación |
| Status ARRE | VERI → PROG |
| IW36 ARME | superior = modelo = ARRE · `AR3` · `AR-MA-14` · `EME` · INIC → EJEC → TFIN → ACEP · liberar · grabar |
| Verificación | IW33 de las dos: clase, título, EME, grupo, responsable, fechas, emplaz., operaciones, ACEP |
| Drive | col ARRE, col ARME, `Estado SAP` = `REOK` |

La memoria anti-duplicado (`emergencias_poda_ordenes.json`) se marca **antes** de IW31: si una
corrida se corta grabando, la siguiente no crea otra ARRE. Una ARRE propia que quedó sin ARME se
completa sola (busca si el ARME se grabó; si no, lo crea).

## Uso

```sh
py main_emergencias_poda.py --dry-run
py main_emergencias_poda.py --no-guardar-sap   # arma la 1ª en IW31 y sale sin grabar
py main_emergencias_poda.py --fila 37
```

Antes de correr a mano: semáforo en verde (`py ..\_alertas\entorno.py`) y sin corrida inminente.
