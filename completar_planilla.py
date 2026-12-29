"""Completa en PUNTUALES los dos datos que ya están escritos en la fila de arriba.

Jonathan, 29/12/2026 (UGARTECHE 3306):
  1. 2ª/3ª posición sin nº de reclamo, justo debajo de un reclamo: se le copia el de
     arriba. Con otra dirección no se toca: se sigue avisando (AGUADO 2871).
  2. Clave RP vacía: se copia la fórmula de la fila de arriba, que la saca de la altura.
     Sin altura no: la fórmula da AR-RP01 igual, y sería inventar la clave.

Sólo filas sin cargar (sin orden ni ARME, en INIC o vacías, en blanco). Lo corren `main.py`
y `main_puntuales_aceptados.py` antes de leer; en dry-run no se escribe. Si algo falla,
no se completa nada y el caso queda como antes: espera o se avisa. La Clave Modelo no
se completa nunca (Alexis, 18/12/2026).
"""
from __future__ import annotations

import logging
import re

import drive_client as dc

logger = logging.getLogger(__name__)
RE_CLAVE_RP = re.compile(r"^AR-RP\d\d$")


def _col(row: list, idx: int) -> str:
    return str(row[idx]).strip() if idx < len(row) else ""


def _sin_cargar(row: list, fila: int, blancas: set[int]) -> bool:
    return (fila in blancas and not _col(row, dc.COL_C) and not _col(row, dc.COL_D)
            and _col(row, dc.COL_E) in dc.ESTADOS_SIN_PROCESAR
            and dc.condicion_canonica(dc._normalizar(_col(row, dc.COL_O))) in dc.ESTADOS_VALIDOS)


def planear_avisos(rows: list[list[str]], blancas: set[int]) -> dict[int, str]:
    """{fila: nº de reclamo a copiar}. `rows` es la solapa entera (fila 1 = índice 0)."""
    plan = {}
    for fila, _, _, aviso, fila_reclamo, _ in dc.posiciones_sin_reclamo(rows[1:], blancas):
        arriba = dc.condicion_canonica(dc._normalizar(_col(rows[fila_reclamo - 1], dc.COL_O)))
        # Debajo de un denegado o de una fila sin ESTADO no se sabe si va: se avisa.
        if aviso and arriba in dc.ESTADOS_VALIDOS:
            plan[fila] = aviso
    return plan


def planear_formulas(rows: list[list[str]], formulas: list[str],
                     blancas: set[int]) -> dict[int, int]:
    """{fila: fila de la que se copia la fórmula de la Clave RP}."""
    letra_altura = dc.letra(dc.COL_R)

    def es_formula(n: int) -> bool:
        f = formulas[n - 1] if n <= len(formulas) else ""
        refs = re.findall(r"\$?([A-Z]+)\$?(\d+)", re.sub(r'"[^"]*"', "", f))
        return f.startswith("=") and bool(refs) and set(refs) == {(letra_altura, str(n))}

    plan = {}
    for i, row in enumerate(rows[dc.FILA_HEADER:], start=dc.FILA_HEADER + 1):
        if not dc._primer_aviso(_col(row, dc.COL_B)) or not _sin_cargar(row, i, blancas):
            continue
        if _col(row, dc.COL_V) or (i <= len(formulas) and formulas[i - 1]):
            continue
        if not _col(row, dc.COL_R) or not dc.altura_valida(_col(row, dc.COL_R)):
            continue
        origen = next((n for n in range(i - 1, dc.FILA_HEADER, -1) if es_formula(n)), None)
        if origen:
            plan[i] = origen
    return plan


def _leer_formulas(sheet, hasta: int) -> list[str]:
    c = dc.letra(dc.COL_V)
    vals = sheet.get(f"{c}1:{c}{hasta}", value_render_option="FORMULA")
    vals = [str(v[0]).strip() if v else "" for v in vals]
    return vals + [""] * (hasta - len(vals))


def _clave_fila(row: list) -> tuple:
    return tuple(_col(row, c) for c in (dc.COL_A, dc.COL_B, dc.COL_C, dc.COL_O, dc.COL_R))


def _ident(rows, fila: int, aviso: str) -> str:
    direccion = next((_col(r, dc.COL_A) for r in rows
                      if dc._primer_aviso(_col(r, dc.COL_B)) == aviso and _col(r, dc.COL_A)), "")
    return f"Fila {fila} ({direccion or 'sin direccion'} / {aviso})"


def _aplicar(sheet, rows, plan: dict, escribir, quedo, que: str) -> None:
    """Escribe el plan si nadie movió las filas mientras tanto, y relee."""
    if not plan:
        return
    antes = sheet.get_all_values()
    for fila in plan:
        if any(_clave_fila(antes[n - 1]) != _clave_fila(rows[n - 1]) for n in (fila - 1, fila)):
            logger.info(f"Editaron la solapa mientras se completaba {que}: queda para la próxima corrida")
            return
    escribir()
    despues = sheet.get_all_values()
    for fila in plan:
        aviso = dc._primer_aviso(_col(despues[fila - 1], dc.COL_B))
        if not quedo(fila, despues[fila - 1]):
            raise RuntimeError(f"{_ident(despues, fila, aviso)}: no quedó escrito {que}")
        logger.info(f"{_ident(despues, fila, aviso)}: se completó {que} con el dato de arriba")


def completar(sheet) -> None:
    """Nunca levanta: sin completar, el caso espera o se avisa como siempre."""
    try:
        if dc.verificar_estructura(sheet):
            return                          # lo informa el flujo, que frena por su cuenta
        rows = sheet.get_all_values()
        blancas = dc.leer_filas_blancas(sheet, len(rows))
        if blancas is None:
            return
        avisos = planear_avisos(rows, blancas)
        _aplicar(sheet, rows, avisos,
                 lambda: sheet.batch_update([
                     {"range": f"{dc.letra(dc.COL_B)}{n}", "values": [[a]]} for n, a in avisos.items()]),
                 lambda n, r: _col(r, dc.COL_B) == avisos[n], "el nº de reclamo")

        if avisos:
            rows = sheet.get_all_values()
        formulas = planear_formulas(rows, _leer_formulas(sheet, len(rows)), blancas)
        c = dc.letra(dc.COL_V)

        def copiar():
            from gspread.utils import PasteType
            for n, origen in formulas.items():
                sheet.copy_range(f"{c}{origen}", f"{c}{n}", paste_type=PasteType.formula)
        _aplicar(sheet, rows, formulas, copiar,
                 lambda n, r: bool(RE_CLAVE_RP.match(_col(r, dc.COL_V))), "la Clave RP")
    except Exception as e:
        logger.error(f"PUNTUALES: falla al completar datos en el Drive — {e}", exc_info=True)
