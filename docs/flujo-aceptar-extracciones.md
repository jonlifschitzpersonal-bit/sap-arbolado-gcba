# Flujo ACEPTACIÓN DE EXTRACCIONES — GCBA Arbolado

> Flujo **de aceptación**, aparte de la carga de extracciones (`main_extracciones.py`). No crea
> órdenes: acepta el ARME que dejó la carga, con lo **ejecutado**. Solapa `EXTRACCIONES`.
> Fuente: videollamada con Alexis del **15/12/2026** ("Videollamada 5" de
> `transcripcion-videollamada-guido.md`). Alexis pidió que vaya aparte "por las dudas".

| Archivo | Rol |
|---|---|
| `aceptar_extracciones_client.py` | Lee la solapa por header (bloque de ejecución anclado), filtra, escribe REOK |
| `sap_aceptar_extracciones.py` | IW32 sobre el ARME: compara, AR3, cantidades, campo clasif., TFIN → ACEP; relee en IW33 |
| `main_aceptar_extracciones.py` | Orquestador, historial |
| `test_aceptar_extracciones.py` | `py test_aceptar_extracciones.py` |
| `skip_aceptar_extracciones.txt` | `row:N`, nº de ARME o dirección (opcional) |

**Horario: L-V 15:45**, tarea `ArboladoGCBA_AceptarExtracciones_Diaria` (`run_aceptar_extracciones.bat`,
log `scheduler_aceptar_extracciones.log`), Jonathan 15/12/2026. Mismo cableado que emergencias de poda.

**La orden queda IGUAL a la ejecución** (Guido, WhatsApp 15/12/2026): hormigón y cordón con
AR-RV36 / AR-CC01; lo que la orden tiene y la ejecución no, **se borra**; sin vereda en la
ejecución, queda sólo la extracción.

**Corte de raíz** es "exactamente igual, cambian las columnas" (Alexis): lo mostró el 16/12/2026 y
vive en su proyecto, portado de éste: `..\..\corte-raiz\docs\flujo-aceptar.md`. Ahí Alexis **borró una
posición vaciando su `Clv.mod`** (sin botón): si se confirma en IW33 que eso alcanza, es el camino para
el `BTN_BORRAR_OPERACION` sin calibrar de acá.

## Qué se acepta

Candidata: `Mes de Liquidación` (AB) con un mes + `Estado SAP` `OPER` + ARRE y ARME anotados.
`Cancelado` en AB, `REOK`, `CANC` o AB vacío: no es candidata y no se avisa.

Operaciones = lo **ejecutado** (bloque EJECUCION COMUNA 14), no el relevamiento:

| Columna | Clave |
|---|---|
| `m lineal (AR-RV37)` (AG) | `AR-RV37` — la `Clave modelo` de AH, si está, tiene que coincidir |
| `m² mosaico (AR-RV35)` (AI) | `AR-RV35` — ídem con la AL |
| `m² hormigón (AR-RV36)` (AJ) · `m cordon (AR-CC01)` (AK) | `AR-RV36` / `AR-CC01` (no tienen `Clave modelo` al lado; Guido) |

Las columnas se ubican **ancladas a `Clave modelo ext`** (AF, único): `m² Mosaico (AR-RV35)` y `m
cordon (AR-CC01)` existen también en el relevamiento y `Clave modelo` está dos veces. Si el bloque no
está como se espera, el flujo frena.

No se acepta y va al PDF de Guido (con dirección + aviso): sin `Clave modelo ext`; cantidad que no
es número; `Clave modelo` cruzada; mes que no es mes; mes de liquidación con la orden sin crear.

## SAP (ARME `408372036` en la videollamada)

1. **IW32** sobre el ARME. Se lee clase, status y Oper **antes de tocar nada**.
   - Ya en `ACEP`: no se toca; si coincide con la ejecución → `REOK`, si no → PDF.
   - Status que no sea EJEC/TFIN → PDF.
   - `plan_cambios`: clave repetida, o la orden no tiene la `Clave modelo ext` → **no se acepta**,
     se sale sin grabar y va al PDF. La de extracción no se cambia sola: lleva el ARB-DG.
2. Grupo plan → `AR3`.
3. Oper, en este orden: clave que ya está → la cantidad ejecutada en **Dur.**; posición que la
   ejecución no trae → **se borra** (`BTN_BORRAR_OPERACION`, a calibrar: mientras sea `None` esas
   órdenes no se tocan); clave que no está → se agrega al final. La de extracción no se toca.
4. Emplaz.: campo clasif. = `MM/AAAA` del mes de liquidación (se corrige si tiene otro).
5. Status → TFIN → ACEP. Grabar (ya está liberado). Barra E/A → error.
6. **IW33**: ACEP, AR3, campo clasif. y cada cantidad = ejecución. Recién ahí `Estado SAP` = `REOK`.

Es idempotente: si una corrida se corta, la siguiente encuentra el ARME en ACEP y sólo verifica.

## Uso

```sh
py main_aceptar_extracciones.py --dry-run
py main_aceptar_extracciones.py --fila 19
```

Antes de correr a mano: semáforo en verde (`py ..\_alertas\entorno.py`).
