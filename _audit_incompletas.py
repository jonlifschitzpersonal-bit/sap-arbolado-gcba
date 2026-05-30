"""
Read-only: identifica órdenes ARRE que se cargaron incompletas por el bug del filtro
sin tildes (segunda/tercera posicion descartadas).

Para cada aviso en el Drive: agrupa todas sus filas, mira cuáles ya están en PROG
(cargadas) y cuáles quedaron INIC (no cargadas). Si hay filas INIC para un aviso
que ya tiene orden PROG, esa orden está INCOMPLETA.
"""
import logging
from collections import defaultdict

from drive_client import _get_sheet, COL_B, COL_C, COL_D, COL_E, COL_O

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
logger = logging.getLogger(__name__)


def main():
    sheet = _get_sheet()
    rows = sheet.get_all_values()[1:]  # skip header

    # agrupar por aviso: lista de dicts {row, estado, condicion, orden, arme}
    avisos = defaultdict(list)
    for i, row in enumerate(rows):
        row_index = i + 2
        def col(idx):
            return row[idx].strip() if idx < len(row) else ""
        aviso = col(COL_B)
        if not aviso:
            continue
        avisos[aviso].append({
            "row": row_index,
            "estado": col(COL_E),
            "condicion": col(COL_O),
            "orden": col(COL_C),
            "arme": col(COL_D),
        })

    incompletos = []
    multiples_ok = []
    for aviso, posiciones in avisos.items():
        if len(posiciones) < 2:
            continue
        progs = [p for p in posiciones if p["estado"] == "PROG"]
        inics = [p for p in posiciones if p["estado"] == "INIC"]
        if progs and inics:
            # orden ya creada pero hay filas pendientes del mismo aviso → INCOMPLETO
            ordenes = set(p["orden"] for p in progs if p["orden"])
            armes   = set(p["arme"]  for p in progs if p["arme"])
            incompletos.append({
                "aviso": aviso,
                "ordenes": ordenes,
                "armes": armes,
                "filas_cargadas": [(p["row"], p["condicion"]) for p in progs],
                "filas_faltantes": [(p["row"], p["condicion"]) for p in inics],
            })
        elif progs and not inics:
            multiples_ok.append((aviso, len(posiciones)))

    print()
    print("=" * 100)
    print(f"AVISOS CON ORDENES INCOMPLETAS: {len(incompletos)}")
    print("=" * 100)
    for inc in incompletos:
        print(f"\nAviso {inc['aviso']}")
        print(f"  Orden(es) ARRE creadas: {', '.join(sorted(inc['ordenes'])) or '(ninguna)'}")
        print(f"  ARME(s) creados:       {', '.join(sorted(inc['armes'])) or '(ninguno)'}")
        print(f"  Filas cargadas (PROG):")
        for r, c in inc['filas_cargadas']:
            print(f"    fila {r} - condicion: {c}")
        print(f"  Filas que FALTAN cargar (INIC):")
        for r, c in inc['filas_faltantes']:
            print(f"    fila {r} - condicion: {c}")

    print()
    print(f"\nAvisos multi-posicion cargados COMPLETOS: {len(multiples_ok)}")
    print(f"(detalle no impreso para no inflar — son OK)")


if __name__ == "__main__":
    main()
