"""
Read-only: identifica órdenes ARRE que quedaron con menos posiciones de las que el
aviso tenía relevadas.

Nació por el bug del filtro sin tildes (sesión 8, 35 órdenes incompletas) y desde el
25/08/2026 comparte la detección con el flujo: usa
`drive_client.detectar_posiciones_huerfanas`, la misma que informa el caso al PDF de
Guido durante la corrida. Antes tenía criterio propio —fila en `PROG` + hermana en
`INIC`, y la col B entera como nº de aviso— y por eso no veía las hermanas con la
**col E vacía**, que son justamente las de 2ª/3ª posición: 11 al 25/08/2026.

Uso:  py _audit_incompletas.py
"""
import logging
import re
from collections import defaultdict

from drive_client import (
    _get_sheet, _primer_aviso, _normalizar, detectar_posiciones_huerfanas,
    leer_filas_blancas, condicion_canonica, ESTADOS_VALIDOS, COL_B, COL_C, COL_D, COL_O,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
logger = logging.getLogger(__name__)

RE_FILA = re.compile(r"^Fila (\d+) ")


def main():
    sheet = _get_sheet()
    todas = sheet.get_all_values()
    rows = todas[1:]  # skip header

    blancas = leer_filas_blancas(sheet, len(todas))
    if blancas is None:
        print("No se pudo leer el color de fondo de la solapa — sin él no se puede")
        print("distinguir una posicion que falta de una ya resuelta. Se corta.")
        return
    huerfanas = detectar_posiciones_huerfanas(rows, blancas)

    # Contexto: cuántos avisos multi-posición hay y cuántos están completos.
    por_aviso = defaultdict(list)
    for i, row in enumerate(rows):
        def col(idx):
            return row[idx].strip() if idx < len(row) else ""
        aviso = _primer_aviso(col(COL_B))
        if not aviso or condicion_canonica(_normalizar(col(COL_O))) not in ESTADOS_VALIDOS:
            continue
        por_aviso[aviso].append({"row": i + 2, "condicion": col(COL_O),
                                 "orden": col(COL_C), "arme": col(COL_D)})

    filas_huerfanas = {int(m.group(1)) for m in
                       (RE_FILA.match(h) for h in huerfanas) if m}
    multi = {a: p for a, p in por_aviso.items() if len(p) > 1}
    completos = [a for a, p in multi.items()
                 if not any(x["row"] in filas_huerfanas for x in p)]

    print()
    print("=" * 100)
    print(f"POSICIONES QUE LE FALTAN A UNA ORDEN YA CREADA: {len(huerfanas)}")
    print("=" * 100)
    if not huerfanas:
        print("\n  (ninguna)")
    for h in huerfanas:
        print(f"\n  {h}")

    print()
    print("=" * 100)
    print(f"Avisos multi-posicion en la solapa : {len(multi)}")
    print(f"  de esos, cargados COMPLETOS      : {len(completos)}")
    print(f"  con alguna posicion sin cargar   : {len(multi) - len(completos)}")
    print()
    print("Las que faltan NO se cargan solas: crear una orden nueva la duplicaria.")
    print("Se completan con `py _completar_ordenes.py`, fuera de la ventana de corridas.")


if __name__ == "__main__":
    main()
