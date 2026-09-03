"""
Reparación puntual del 03/09/2026 — fila 220, orden 408365559 (S00921673/26,
CARRANZA, ANGEL JUSTINIANO 2045).

    py _reparar_completar_2026-09-03.py

Qué pasó. En la corrida de las 15:00, `_completar_ordenes.py` agregó la posición
faltante y la GRABÓ (15:08:55, "orden 408365559: guardada con posiciones
agregadas"). Al reabrir la orden para verificar, la pestaña Oper. no apareció
(error 619) y `verificar_posiciones_agregadas` cortó con RuntimeError, así que
`_marcar_filas_prog` NUNCA corrió y la fila quedó sin marcar.

Eso está bien: es "verificar releyendo", y ante la duda no se ensucia el Drive.
El problema es lo que viene después: la fila 220 sigue detectándose como faltante,
`_completar_ordenes.py` corre en CADA corrida de puntuales (13/15/17) y
`completar_orden()` escribe a partir de `fila = existentes` sin chequear si la
posición ya está. Sin esta reparación, a las 17:00 se le agrega la posición POR
SEGUNDA VEZ y la orden se liquida con trabajo duplicado.

Verificado a mano en IW33 (read-only) el 03/09/2026 15:2x: la orden 408365559
tiene 6 operaciones —0010/0020 AR-PP01, 0030/0040 AR-RP01 (las viejas) y
0050 AR-PP01 + 0060 AR-RP01 (las de esta fila)— o sea que la grabación SÍ
funcionó y lo único que falló fue la verificación. `antes`=4 + 2*1 posición = 6,
que es exactamente lo que esperaba `_completar_ordenes`.

Esto escribe lo mismo que habría escrito `_marcar_filas_prog`: C, D y E=PROG.
Identifica el caso por aviso + dirección, nunca por nº de fila solo, y aborta si
algo no coincide o si alguien ya cargó la col C.
"""
from __future__ import annotations

import sys

import drive_client as dc
import _completar_ordenes as co

FILA = 220
AVISO = "S00921673/26"
DIRECCION = "CARRANZA, ANGEL JUSTINIANO 2045"
ORDEN = "408365559"
ARME = "408365560"   # el de la fila hermana 221, mismo reclamo


def main() -> int:
    sheet = dc._get_sheet()

    problemas = dc.verificar_estructura(sheet)
    if problemas:
        print(f"ABORTO: los headers del Sheet cambiaron -> {problemas}")
        return 1

    fila = sheet.get_all_values()[FILA - 1]
    aviso = fila[dc.COL_B].strip()
    direccion = fila[dc.COL_A].strip()
    orden_actual = fila[dc.COL_C].strip()
    estado = fila[dc.COL_E].strip()

    print(f"fila {FILA}: aviso='{aviso}' dir='{direccion}' "
          f"C='{orden_actual}' E='{estado}'")

    if aviso != AVISO or direccion != DIRECCION:
        print(f"ABORTO: la fila {FILA} ya no es {AVISO} / {DIRECCION} — "
              "alguien movió filas. No escribo nada.")
        return 1
    if orden_actual:
        print(f"ABORTO: la col C ya tiene '{orden_actual}' — ya la cargaron. "
              "No piso nada.")
        return 1
    if estado not in co.ESTADOS_PISABLES:
        print(f"ABORTO: la col E dice '{estado}', que no está en "
              f"{co.ESTADOS_PISABLES} — no se retrocede un estado más avanzado.")
        return 1

    co._marcar_filas_prog(sheet, [{"row": FILA, "estado": estado}], ORDEN, ARME)

    # Verificar releyendo: el "OK" del log no es evidencia.
    rele = sheet.get_all_values()[FILA - 1]
    print(f"RELECTURA fila {FILA}: aviso='{rele[dc.COL_B].strip()}' "
          f"dir='{rele[dc.COL_A].strip()}' C='{rele[dc.COL_C].strip()}' "
          f"D='{rele[dc.COL_D].strip()}' E='{rele[dc.COL_E].strip()}'")

    ok = (rele[dc.COL_C].strip() == ORDEN
          and rele[dc.COL_D].strip() == ARME
          and rele[dc.COL_E].strip() == "PROG")
    print("OK — la corrida de las 17:00 ya no la ve como faltante." if ok
          else "*** La relectura NO coincide con lo que se quiso escribir. Revisar a mano. ***")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
