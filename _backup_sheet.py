"""
_backup_sheet.py — copia de seguridad diaria del Google Sheet.

Dos salidas (ver sesión 18, 10/06/2026):

  1. LOCAL (completa, fidelidad total): un .xlsx con TODAS las solapas en
     `backups/Seguimiento_Arbolado_2026_YYYY-MM-DD.xlsx`. Se queda en la compu
     (gitignored). Retención: borra los .xlsx más viejos que RETENCION_DIAS.

  2. GIT (operativa, SIN datos personales): CSVs de las solapas que el agente
     toca (PUNTUALES/PLANTACIONES/EEVV/EXTRACCIONES), recortados a las columnas
     operativas (whitelist) — NO se exporta nombre/DNI/teléfono/email/comentario
     del vecino. Se escriben con nombre fijo en `backup_operativo/<solapa>.csv`
     y se commitean+pushean. El historial de git = una versión por día, con diff
     legible, para poder volver hacia atrás. Repo privado.

El rollback TOTAL siempre está en la copia local; a GitHub sólo va lo operativo.

Uso:
    py _backup_sheet.py              # local (xlsx) + git (csv operativo) + push
    py _backup_sheet.py --no-git     # sólo copia local
    py _backup_sheet.py --no-local   # sólo csv operativo + push
    py _backup_sheet.py --no-push    # genera todo pero no pushea (commit local sí)

Pensado para correr como PRIMER paso del scheduler (antes de que el agente toque
el Sheet). Nunca debe abortar la corrida: si algo falla, loguea y sale 0.
"""

import argparse
import csv
import logging
import subprocess
import sys
from datetime import datetime, date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.utils import get_column_letter

from drive_client import _get_spreadsheet

logger = logging.getLogger("backup_sheet")

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
DIR_LOCAL = Path("backups")               # xlsx completos (gitignored)
DIR_GIT = Path("backup_operativo")        # csv operativo sin PII (versionado en git)
RETENCION_DIAS = 30                       # cuántos xlsx locales conservar

# Solapas que el agente escribe + columnas operativas a conservar en git (0-based).
# Whitelist (no blocklist): así NUNCA se filtra una columna de PII no reconocida.
# A=0 B=1 C=2 D=3 E=4 F=5 ... L=11 ... N=13 O=14 P=15 Q=16 R=17 ... T=19 U=20 V=21
# ... X=23 Y=24 ... AA=26 AB=27 ... Z=25 ... AF=31
TABS_OPERATIVAS: dict[str, list[int]] = {
    # PUNTUALES: A dir, B aviso, C orden, D arme, E estado, O cond, Q especie,
    #            R altura, U clave poda, V clave retiro
    "PUNTUALES":    [0, 1, 2, 3, 4, 14, 16, 17, 20, 21],
    # PLANTACIONES: A n, B dir, C aviso, D arre, E arme, F estado, L fecha lib,
    #               X cant, Y clave, AA cant, AB clave
    "PLANTACIONES": [0, 1, 2, 3, 4, 5, 11, 23, 24, 26, 27],
    # EEVV: B espacio, C referencia, L link, P estado, T orden (sin PII)
    "EEVV":         [1, 2, 11, 15, 19],
    # EXTRACCIONES: A dir, B aviso, C arre, D arme, E estado, L marca, N especie,
    #               O DAP, P altura, Q criticidad, Z mes, AF clave
    "EXTRACCIONES": [0, 1, 2, 3, 4, 11, 13, 14, 15, 16, 25, 31],
}


def configurar_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[logging.FileHandler("arbolado.log", encoding="utf-8"),
                  logging.StreamHandler(sys.stdout)],
    )


# ---------------------------------------------------------------------------
# Local (xlsx completo)
# ---------------------------------------------------------------------------
def _sanear_titulo(titulo: str, usados: set[str]) -> str:
    """xlsx: títulos <=31 chars, sin : \\ / ? * [ ]. Evita duplicados."""
    invalidos = ':\\/?*[]'
    limpio = "".join(c for c in titulo if c not in invalidos).strip() or "hoja"
    limpio = limpio[:31]
    base, i = limpio, 1
    while limpio in usados:
        sufijo = f"~{i}"
        limpio = base[:31 - len(sufijo)] + sufijo
        i += 1
    usados.add(limpio)
    return limpio


def backup_local(spreadsheet, hoy: str) -> Path | None:
    DIR_LOCAL.mkdir(exist_ok=True)
    wb = Workbook()
    wb.remove(wb.active)
    usados: set[str] = set()
    n_solapas = 0
    for ws in spreadsheet.worksheets():
        try:
            vals = ws.get_all_values()
        except Exception as e:
            logger.warning(f"No se pudo leer la solapa '{ws.title}': {e}")
            continue
        hoja = wb.create_sheet(_sanear_titulo(ws.title, usados))
        for fila in vals:
            hoja.append(fila)
        n_solapas += 1
    destino = DIR_LOCAL / f"Seguimiento_Arbolado_2026_{hoy}.xlsx"
    wb.save(destino)
    logger.info(f"Backup local: {destino} ({n_solapas} solapas)")
    _prune_local()
    return destino


def _prune_local() -> None:
    xlsxs = sorted(DIR_LOCAL.glob("Seguimiento_Arbolado_2026_*.xlsx"))
    sobran = xlsxs[:-RETENCION_DIAS] if len(xlsxs) > RETENCION_DIAS else []
    for viejo in sobran:
        try:
            viejo.unlink()
            logger.info(f"Backup local viejo borrado (retención {RETENCION_DIAS}d): {viejo.name}")
        except Exception as e:
            logger.warning(f"No se pudo borrar backup viejo {viejo}: {e}")


# ---------------------------------------------------------------------------
# Git (csv operativo sin PII)
# ---------------------------------------------------------------------------
def backup_operativo(spreadsheet) -> list[Path]:
    DIR_GIT.mkdir(exist_ok=True)
    escritos: list[Path] = []
    titulos = {ws.title: ws for ws in spreadsheet.worksheets()}
    for tab, cols in TABS_OPERATIVAS.items():
        ws = titulos.get(tab)
        if ws is None:
            logger.warning(f"Solapa operativa '{tab}' no encontrada — se omite del backup git")
            continue
        try:
            vals = ws.get_all_values()
        except Exception as e:
            logger.warning(f"No se pudo leer '{tab}' para backup git: {e}")
            continue
        destino = DIR_GIT / f"{tab}.csv"
        with destino.open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            # cabecera con la letra de columna real, para mapear de vuelta al Sheet
            w.writerow(["_fila"] + [get_column_letter(c + 1) for c in cols])
            for i, fila in enumerate(vals, start=1):
                w.writerow([i] + [(fila[c] if c < len(fila) else "") for c in cols])
        escritos.append(destino)
        logger.info(f"Backup git operativo: {destino} ({len(vals)} filas, cols {[get_column_letter(c+1) for c in cols]})")
    return escritos


def _git(args: list[str], timeout: int = 60) -> tuple[int, str]:
    try:
        r = subprocess.run(["git"] + args, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout + r.stderr).strip()
    except Exception as e:
        return 1, str(e)


def commitear_y_pushear(escritos: list[Path], push: bool, hoy_hms: str) -> None:
    if not escritos:
        logger.info("No hay CSVs operativos para commitear.")
        return
    # add SCOPED: sólo la carpeta de backup operativo (no toca WIP de código).
    code, out = _git(["add", str(DIR_GIT)])
    if code != 0:
        logger.warning(f"git add falló (se omite commit): {out}")
        return
    # ¿hay algo staged en esa carpeta?
    code, _ = _git(["diff", "--cached", "--quiet", "--", str(DIR_GIT)])
    if code == 0:
        logger.info("Backup operativo sin cambios respecto al último commit — nada que commitear.")
        return
    code, out = _git(["commit", "-m", f"backup operativo Sheet {hoy_hms}", "--", str(DIR_GIT)])
    if code != 0:
        logger.warning(f"git commit falló: {out}")
        return
    logger.info("Backup operativo commiteado.")
    if not push:
        logger.info("--no-push: queda commiteado local, sin pushear.")
        return
    code, out = _git(["push", "origin", "HEAD"], timeout=120)
    if code != 0:
        logger.warning(f"git push falló (el commit local quedó hecho): {out}")
    else:
        logger.info("Backup operativo pusheado a origin.")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> int:
    parser = argparse.ArgumentParser(description="Backup diario del Google Sheet (local + git operativo)")
    parser.add_argument("--no-git", action="store_true", help="Sólo copia local (xlsx).")
    parser.add_argument("--no-local", action="store_true", help="Sólo csv operativo + push.")
    parser.add_argument("--no-push", action="store_true", help="No pushea (commit local sí).")
    args = parser.parse_args()

    configurar_logging()
    hoy = date.today().strftime("%Y-%m-%d")
    hoy_hms = datetime.now().strftime("%Y-%m-%d %H:%M")
    logger.info(f"=== Backup Sheet — {hoy_hms} ===")

    try:
        ss = _get_spreadsheet()
    except Exception as e:
        # Nunca abortar la corrida del scheduler por un fallo de backup.
        logger.error(f"No se pudo abrir el spreadsheet para backup: {e}")
        return 0

    if not args.no_local:
        try:
            backup_local(ss, hoy)
        except Exception as e:
            logger.error(f"Backup local falló: {e}", exc_info=True)

    if not args.no_git:
        try:
            escritos = backup_operativo(ss)
            commitear_y_pushear(escritos, push=not args.no_push, hoy_hms=hoy_hms)
        except Exception as e:
            logger.error(f"Backup git operativo falló: {e}", exc_info=True)

    logger.info("=== Backup Sheet: fin ===")
    return 0


if __name__ == "__main__":
    sys.exit(main())
