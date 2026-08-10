"""
Diagnóstico READ-ONLY del lote de REPOSICIONES (solapa PLANTACIONES).

No escribe nada, no toca SAP. Sirve para:
  - ver los headers reales de la fila 2 con su letra de columna;
  - confirmar que las columnas repetidas (`Observaciones` x2, `Clave Modelo` x3)
    se resuelven a las que corresponden;
  - contar el lote y desglosarlo por estado, clave y especie;
  - listar las filas que el flujo va a saltear y por qué.

    py _inspect_reposiciones.py
"""

import os
import unicodedata
from collections import Counter

import gspread
from dotenv import load_dotenv

import reposiciones_client as rc

load_dotenv()

FILA_HEADER = rc.FILA_HEADER
FILA_PRIMER_DATO = rc.FILA_PRIMER_DATO


def _norm(s) -> str:
    s = unicodedata.normalize("NFKD", str(s))
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.replace("°", "").replace("º", "")
    return " ".join(s.upper().split())


def main() -> None:
    sheet = rc.get_sheet_instance()
    all_rows = sheet.get_all_values()
    header = all_rows[FILA_HEADER - 1]

    print(f"Solapa: {rc.SHEET_NAME_PLANTACIONES} | filas totales: {len(all_rows)}")

    print("\n=== HEADERS (fila 2) ===")
    for i, h in enumerate(header):
        print(f"  {rc.col_letra(i):>3} ({i:>2})  {h!r}")

    print("\n=== HEADERS REPETIDOS ===")
    cont = Counter(_norm(h) for h in header if h.strip())
    for hnorm, n in cont.most_common():
        if n > 1:
            letras = ", ".join(rc.col_letra(i) for i, h in enumerate(header) if _norm(h) == hnorm)
            print(f"  '{hnorm}' aparece {n} veces -> {letras}")

    print("\n=== COLUMNAS QUE RESUELVE EL FLUJO ===")
    try:
        cols = rc.resolver_columnas(header)
    except rc.ColumnasError as e:
        print(f"  ERROR: {e}")
        return
    for campo in ("direccion", "aviso", "arre", "arme", "estado",
                  "observaciones", "especie", "clave"):
        idx = getattr(cols, campo)
        print(f"  {campo:<14} -> {rc.col_letra(idx):>3}  ({header[idx]!r})")

    datos = all_rows[FILA_PRIMER_DATO - 1:]

    def col(row, idx):
        return row[idx].strip() if idx < len(row) else ""

    repos = [
        (FILA_PRIMER_DATO + i, r)
        for i, r in enumerate(datos)
        if rc._es_reposicion(col(r, cols.observaciones))
    ]

    print(f"\n=== LOTE: observaciones == '{rc.OBSERVACION_REPOSICION}' ===")
    print(f"  Total: {len(repos)}")
    por_estado = Counter(_norm(col(r, cols.estado)) or "(vacio)" for _, r in repos)
    for est, n in por_estado.most_common():
        print(f"    {n:>4}x  {est}")

    pend = [(f, r) for f, r in repos if rc._es_procesable(col(r, cols.estado))]
    print(f"\n=== PENDIENTES (estado {rc.ESTADO_PROCESABLE}): {len(pend)} ===")

    registro = rc.cargar_registro()
    saltea_sheet, saltea_registro, saltea_clave, procesables = [], [], [], []
    for f, r in pend:
        direccion = col(r, cols.direccion)
        if col(r, cols.arre) or col(r, cols.arme):
            saltea_sheet.append((f, r))
        elif rc._normalizar(direccion) in registro:
            saltea_registro.append((f, r))
        elif not rc._clave_valida(col(r, cols.clave)):
            saltea_clave.append((f, r))
        else:
            procesables.append((f, r))

    print(f"  a cargar:                        {len(procesables)}")
    print(f"  salteadas por ARRE/ARME en Sheet: {len(saltea_sheet)}")
    print(f"  salteadas por registro local:     {len(saltea_registro)}")
    print(f"  salteadas por clave invalida:     {len(saltea_clave)}")

    for titulo, grupo in (
        ("YA TIENEN ORDEN EN EL SHEET", saltea_sheet),
        ("YA CARGADAS SEGUN EL REGISTRO LOCAL", saltea_registro),
        ("SIN CLAVE MODELO VALIDA", saltea_clave),
    ):
        if grupo:
            print(f"\n  --- {titulo} ---")
            for f, r in grupo:
                print(
                    f"    '{col(r, cols.direccion)}' (fila {f}) | "
                    f"ARRE='{col(r, cols.arre)}' ARME='{col(r, cols.arme)}' "
                    f"clave='{col(r, cols.clave)}'"
                )

    print("\n  --- CLAVES (col V) de las que se van a cargar ---")
    for val, n in Counter(col(r, cols.clave) for _, r in procesables).most_common():
        print(f"    {n:>4}x  '{val}'")

    print("\n  --- ESPECIES (col T) ---")
    for val, n in Counter(col(r, cols.especie) or "(vacio)" for _, r in procesables).most_common():
        print(f"    {n:>4}x  '{val}'")

    largas = [(f, col(r, cols.direccion)) for f, r in procesables
              if len(col(r, cols.direccion)) > 40]
    print(f"\n  --- DIRECCIONES QUE SAP VA A TRUNCAR (>40 chars): {len(largas)} ---")
    for f, d in largas:
        print(f"    fila {f} ({len(d)}) '{d}' -> '{d[:40]}'")

    cd = Counter(rc._normalizar(col(r, cols.direccion)) for _, r in procesables)
    dups = {k: v for k, v in cd.items() if v > 1}
    print(f"\n  --- DIRECCIONES DUPLICADAS EN EL LOTE: {len(dups)} ---")
    print("      (si hay, la reubicacion por contenido al escribir queda ambigua)")
    for k, v in dups.items():
        filas = [str(f) for f, r in procesables if rc._normalizar(col(r, cols.direccion)) == k]
        print(f"    {v}x '{k}' -> filas {', '.join(filas)}")

    print("\n  --- MENCIONAN 'REPOSICION' PERO NO MATCHEAN EXACTO (quedan fuera) ---")
    for i, r in enumerate(datos):
        f = FILA_PRIMER_DATO + i
        obs = col(r, cols.observaciones)
        if (rc._es_procesable(col(r, cols.estado))
                and not rc._es_reposicion(obs)
                and "REPOSICION" in rc._normalizar(obs)):
            print(f"    '{col(r, cols.direccion)}' (fila {f}): '{obs}'")


if __name__ == "__main__":
    main()
