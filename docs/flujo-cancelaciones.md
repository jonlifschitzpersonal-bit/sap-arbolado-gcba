# Flujo CANCELAR DENEGADOS — GCBA Arbolado

Cancela en SAP (IW22) los avisos cuyo relevamiento quedó marcado como **denegado / cancelado** y
deja la fila del Drive en `CANC`. Es un flujo **separado** del de carga: la carga nunca cancela,
sólo saltea esas filas.

Hay **dos variantes**, una por solapa, más una tercera en el proyecto vecino de corte de raíz.
Comparten la mecánica SAP y los helpers, pero **no son intercambiables**.

| Variante | Script | Solapa | Columna de motivo | Corre como |
|---|---|---|---|---|
| Puntuales | `_cancelar_denegados.py` | `PUNTUALES` | col O | paso 4 de `run_main.bat` (13:00 / 15:00 / 17:00) |
| Extracciones | `_cancelar_denegados_extracciones.py` | `EXTRACCIONES` | col L | paso 4 de `run_extracciones.bat` (10:00) |
| Corte de raíz | `..\corte-raiz\_cancelar_denegados.py` | (su Drive) | col L | paso 4 de su `run_main.bat` (09:30) |

Las tres escriben en el **mismo log** que la carga de su proyecto y se distinguen por el header de
corrida. Eso importa para las alertas: ver `..\_alertas\README.md`.

---

## Puntuales — `_cancelar_denegados.py`

**Filtro:** col O contiene `denegado` o `cancelado`.
**Resultado:** aviso en `CANC` en SAP + col E = `CANC` en el Drive.

**Pasos SAP:** abrir el aviso en IW22 → escribir el motivo en el texto largo → status `PLAN` →
status `CANC` → grabar → **verificar** releyendo.

Si la fila no tiene aviso (col B vacía), sólo marca `CANC` en el Drive.

### Historia

**Sesión 9 (01/06/2026)** — se codeó el flujo completo y se corrieron **33 cancelaciones en
producción**.

**Sesión 20 (11/06/2026) — el falso positivo.** El script daba OK sin que SAP hubiera quedado
realmente en `CANC`. Se le agregaron dos cosas:

1. **Verificación post-grabado**: relee el estado del aviso después de grabar y sólo entonces
   escribe `CANC` en el Drive. Sin esto, el Drive decía `CANC` y SAP no.
2. **Parche `INGRP` → `ARP` antes de grabar**: SUACI a veces manda `ARS` y SAP abre el popup de
   Prestaciones / Grp. Planif., que trababa el grabado.

Auditoría de lo ya cancelado: **`_audit_cancelados_sap.py`** (read-only) compara las filas con
Drive = `CANC` contra el estado real en SAP. Encontró **7 falsos positivos**, que se re-cancelaron
con `_recancelar_falsos_positivos.py` (script puntual de esa sesión).

> Regla que dejó esta sesión, y que vale para todo el proyecto: **el "OK" del log no es evidencia.**
> Después de grabar en SAP hay que releer antes de escribir al Drive.

---

## Extracciones — `_cancelar_denegados_extracciones.py`

Ver `flujo-extracciones.md`, sección "Cancelación de extracciones (sesión 35)". En resumen: reusa
los helpers ya calibrados de la variante de puntuales (editor de texto largo, popup de status,
verificación anti-falso-positivo), filtra col E == `INIC` + col L con `denegado`/`cancelado`, y
**no fuerza** el grupo planificador a `ARP` porque extracciones no lo necesita. Si algún aviso
llegara a disparar el popup, existe `--forzar-grupo <COD>`.

Corrida masiva del 17/07/2026: 18/18 avisos cancelados (filas 91–129).

---

## En los reportes

Las cancelaciones **no** cuentan como "órdenes cargadas" ni entran en la tasa de éxito: van a
`total_cancel`, con su propia etiqueta y su color. Puntuales y extracciones se cuentan **por
separado**. Detalle en `reportes.md`.
