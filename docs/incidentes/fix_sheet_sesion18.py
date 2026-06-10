"""
Corrección puntual del Sheet PUNTUALES tras el desfase de filas del 10/06/2026.
(Sesión 18 — ver docs/sesiones/sesion-18_2026-06-10.md)

CONTEXTO: el scheduler de las 13:00 escribió col E en filas equivocadas porque
alguien editó el Sheet durante la corrida (los row_index quedaron viejos). Este
script realineó la col E con la realidad de SAP. YA FUE EJECUTADO — se conserva
acá como registro del incidente.

DEFENSIVO: antes de escribir cada celda vuelve a leer la col B de esa fila y
verifica que siga siendo el aviso esperado. Si no coincide (el Sheet se movió de
nuevo), NO escribe esa fila y lo reporta. Nada de confiar a ciegas en el nº de fila.

El SAFEGUARD PERMANENTE que evita que esto se repita NO es este script: es el
helper `drive_client.localizar_filas_para_escribir`, usado por `escribir_resultados`
(puntuales) y `escribir_cancelado` (_cancelar_denegados.py). Toda escritura al
Sheet por nº de fila ahora verifica/reubica por nº de aviso antes de escribir.

Para correrlo de nuevo (no debería hacer falta): py docs/incidentes/fix_sheet_sesion18.py
"""
import os
import sys

# Este script vive en docs/incidentes/; agregamos la raíz del proyecto al path
# para poder importar drive_client.
_RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _RAIZ not in sys.path:
    sys.path.insert(0, _RAIZ)

from drive_client import _get_sheet, COL_B, COL_E

# (fila, aviso esperado en col B, nuevo valor de col E, motivo)
CORRECCIONES = [
    (250, "S00682281/26", "CANC", "denegado cancelado en SAP; writeback cayo en fila vecina"),
    (252, "S00685109/26", "INIC", "2da posicion (typo 'segumda') nunca cargada; marcada CANC por error"),
    (253, "S00684190/26", "CANC", "denegado cancelado en SAP; writeback fallido"),
    (254, "S00682622/26", "PROG", "orden 408334613 creada OK; E pisada a CANC por error"),
    (255, "S00685212/26", "CANC", "denegado cancelado en SAP; writeback fallido"),
    (256, "S00684452/26", "PROG", "orden 408334615 creada OK; E pisada a CANC por error"),
    (258, "S00686633/26", "CANC", "denegado cancelado en SAP; writeback fallido"),
    (260, "S00686676/26", "INIC", "orden fallo en SAP; reintentar; marcada CANC por error"),
    (261, "S00686558/26", "CANC", "denegado cancelado en SAP; writeback fallido"),
]


def _normaliza_aviso(s: str) -> str:
    return (s or "").strip().split()[0] if s and s.strip() else ""


def main() -> int:
    sheet = _get_sheet()
    rows = sheet.get_all_values()

    updates = []
    skipped = []
    print(f"{'fila':>4} | {'aviso B real':<16} | {'esperado':<16} | E actual -> nuevo | estado")
    print("-" * 100)
    for fila, aviso_esp, nuevo_e, motivo in CORRECCIONES:
        idx = fila - 1
        if idx >= len(rows):
            skipped.append((fila, "fila fuera de rango"))
            print(f"{fila:>4} | {'(fuera de rango)':<16} | {aviso_esp:<16} | -> {nuevo_e:<4}        | SKIP")
            continue
        r = rows[idx]
        b_real = _normaliza_aviso(r[COL_B] if COL_B < len(r) else "")
        e_actual = r[COL_E] if COL_E < len(r) else ""
        if b_real != aviso_esp:
            skipped.append((fila, f"col B = {b_real!r}, esperaba {aviso_esp!r}"))
            print(f"{fila:>4} | {b_real:<16} | {aviso_esp:<16} | {e_actual:<4} -> {nuevo_e:<4}  | MISMATCH -> SKIP")
            continue
        updates.append({"range": f"E{fila}", "values": [[nuevo_e]]})
        print(f"{fila:>4} | {b_real:<16} | {aviso_esp:<16} | {e_actual:<4} -> {nuevo_e:<4}  | OK ({motivo})")

    if not updates:
        print("\nNada para escribir (todas las filas saltadas).")
        return 1

    sheet.batch_update(updates)
    print(f"\n{len(updates)} celda(s) de col E actualizada(s).")
    if skipped:
        print(f"{len(skipped)} fila(s) saltada(s) por mismatch — revisar a mano:")
        for f, why in skipped:
            print(f"  fila {f}: {why}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
