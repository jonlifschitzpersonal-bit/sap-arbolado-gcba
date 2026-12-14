"""
_backup_sheet.py — copia de seguridad diaria de los Google Sheets del proyecto.

Cubre los DOS spreadsheets en juego (sesión 18, 10/06/2026):

  1. "Seguimiento Arbolado 2026" — usado por arbolado (puntuales/plantaciones/
     eevv/extracciones) Y por corte-raíz (solapa CORTE DE RAIZ, mismo sheet).
  2. El sheet de espacios verdes (por clave) — solapa INSPECCIÓN GENERAL.

Dos salidas por cada spreadsheet:

  - LOCAL (completa, fidelidad total): un .xlsx con TODAS las solapas en
    `backups/<label>_YYYY-MM-DD.xlsx`. Se queda en la compu (gitignored, puede
    tener PII). Retención: borra los .xlsx más viejos que RETENCION_DIAS.

  - GIT (operativa, SIN datos personales): CSVs de las solapas que tocan los
    agentes, recortados por whitelist de columnas (no blocklist → nunca se
    filtra una columna de PII no reconocida), en
    `backup_operativo/<label>/<solapa>.csv`. Se commitean + pushean al repo
    PRIVADO. El historial de git = una versión por día → rollback con diff.

El rollback TOTAL siempre está en la copia local; a GitHub sólo va lo operativo.

Uso:
    py _backup_sheet.py              # local (xlsx) + git (csv operativo) + push
    py _backup_sheet.py --no-git     # sólo copias locales
    py _backup_sheet.py --no-local   # sólo csv operativo + push
    py _backup_sheet.py --no-push    # genera todo pero no pushea (commit local sí)

Corre como PRIMER paso del scheduler de puntuales (run_main.bat), una vez al día,
ANTES de tocar nada. Nunca debe abortar la corrida: si algo falla, loguea y sale 0.
"""

import argparse
import csv
import logging
import subprocess
import sys
import time
import unicodedata
from datetime import datetime, date
from pathlib import Path

import gspread
from openpyxl import Workbook
from openpyxl.utils import get_column_letter

logger = logging.getLogger("backup_sheet")

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
CREDS = "credentials.json"
DIR_LOCAL = Path("backups")               # xlsx completos (gitignored)
DIR_GIT = Path("backup_operativo")        # csv operativo sin PII (versionado en git)
RETENCION_DIAS = 30                       # cuántos días de xlsx locales conservar
ESPERAS_RATE_LIMIT = (5, 10, 20, 30)      # seg. entre reintentos ante un 429 (suman > 60)

# Spreadsheets a respaldar. Para cada solapa operativa, lista de columnas (0-based)
# a CONSERVAR en el CSV de git (whitelist → nunca filtra PII no reconocida).
# A=0 B=1 C=2 D=3 E=4 F=5 G=6 ... L=11 N=13 O=14 P=15 Q=16 R=17 S=18 T=19 U=20
# V=21 W=22 X=23 Y=24 Z=25 AA=26 AB=27 ... AF=31
SPREADSHEETS = [
    {
        "label": "arbolado",
        "abrir": ("nombre", "Seguimiento Arbolado 2026"),
        "tabs_operativas": {
            # PUNTUALES (desde el 14/12/2026, con ESTADO insertado en la O):
            #   A dir, B aviso, C orden, D arme, E estado, O ESTADO (condición),
            #   P observaciones, R especie, S altura, U mes liq., V clave poda,
            #   W clave retiro
            "PUNTUALES":     [0, 1, 2, 3, 4, 14, 15, 17, 18, 20, 21, 22],
            # PLANTACIONES: A n, B dir, C aviso, D arre, E arme, F estado,
            #               L fecha lib, X cant, Y clave, AA cant, AB clave
            "PLANTACIONES":  [0, 1, 2, 3, 4, 5, 11, 23, 24, 26, 27],
            # EEVV: B espacio, C referencia, L link, P estado, T orden
            "EEVV":          [1, 2, 11, 15, 19],
            # EXTRACCIONES: A dir, B aviso, C arre, D arme, E estado, L marca,
            #               N especie, O DAP, P altura, Q criticidad, Z mes, AF clave
            "EXTRACCIONES":  [0, 1, 2, 3, 4, 11, 13, 14, 15, 16, 25, 31],
            # CORTE DE RAIZ (proyecto corte-raiz, mismo sheet): A dir, B aviso,
            #   C arre, D arme, G estado, L marca, N especie, O altura, P DAP,
            #   Q tipo corte, S cant, T cant, Y mes
            "CORTE DE RAIZ": [0, 1, 2, 3, 6, 11, 13, 14, 15, 16, 18, 19, 24],
        },
    },
    {
        "label": "espacios_verdes",
        "abrir": ("clave", "1vXQPUReQNnk27SvI3hKQ74-7-LmX0sPVLvsO7QPh1P0"),
        "tabs_operativas": {
            # INSPECCIÓN GENERAL: B N°tarea, C zona, E espacio, F id,
            #   N N°presupuesto, Q link presupuesto, R monto, V estado,
            #   W aprobado, X fecha aprob, Y N°orden SAP. (Sin INSPECTOR ni
            #   columnas de texto libre — no hay PII de vecinos en este sheet.)
            "INSPECCIÓN GENERAL": [1, 2, 4, 5, 13, 16, 17, 21, 22, 23, 24],
        },
    },
]


def configurar_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[logging.FileHandler("arbolado.log", encoding="utf-8"),
                  logging.StreamHandler(sys.stdout)],
    )


def _slug(texto: str) -> str:
    """Nombre de archivo seguro: sin tildes, espacios → _."""
    nfkd = unicodedata.normalize("NFKD", texto)
    sin_tildes = "".join(c for c in nfkd if not unicodedata.combining(c))
    limpio = "".join(c if c.isalnum() else "_" for c in sin_tildes)
    return "_".join(p for p in limpio.split("_") if p) or "hoja"


def _leer_valores(ws):
    """get_all_values con backoff ante rate-limit (429).

    La cuota de Sheets es de lecturas POR MINUTO, así que las esperas tienen que
    sumar más de 60s: con 5s + 10s el último intento caía en la misma ventana y
    la solapa se salteaba (13/10/2026, 'INSPECCIÓN GENERAL').
    """
    for espera in ESPERAS_RATE_LIMIT:
        try:
            return ws.get_all_values()
        except gspread.exceptions.APIError as e:
            if "429" not in str(e):
                raise
            logger.warning(f"Rate limit leyendo '{ws.title}'; reintento en {espera}s")
            time.sleep(espera)
    return ws.get_all_values()


# ---------------------------------------------------------------------------
# Local (xlsx completo, todas las solapas)
# ---------------------------------------------------------------------------
def _sanear_titulo(titulo: str, usados: set[str]) -> str:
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


def backup_local(spreadsheet, label: str, hoy: str) -> None:
    DIR_LOCAL.mkdir(exist_ok=True)
    wb = Workbook()
    wb.remove(wb.active)
    usados: set[str] = set()
    n = 0
    for ws in spreadsheet.worksheets():
        try:
            vals = _leer_valores(ws)
        except Exception as e:
            logger.warning(f"[{label}] no se pudo leer solapa '{ws.title}': {e}")
            continue
        hoja = wb.create_sheet(_sanear_titulo(ws.title, usados))
        for fila in vals:
            hoja.append(fila)
        n += 1
    destino = DIR_LOCAL / f"{label}_{hoy}.xlsx"
    wb.save(destino)
    logger.info(f"[{label}] backup local: {destino} ({n} solapas)")


def _prune_local() -> None:
    limite = time.time() - RETENCION_DIAS * 86400
    for viejo in DIR_LOCAL.glob("*.xlsx"):
        try:
            if viejo.stat().st_mtime < limite:
                viejo.unlink()
                logger.info(f"Backup local viejo borrado (retención {RETENCION_DIAS}d): {viejo.name}")
        except Exception as e:
            logger.warning(f"No se pudo borrar backup viejo {viejo}: {e}")


# ---------------------------------------------------------------------------
# Git (csv operativo sin PII)
# ---------------------------------------------------------------------------
def backup_operativo(spreadsheet, label: str, tabs: dict[str, list[int]]) -> list[Path]:
    carpeta = DIR_GIT / label
    carpeta.mkdir(parents=True, exist_ok=True)
    titulos = {ws.title: ws for ws in spreadsheet.worksheets()}
    escritos: list[Path] = []
    for tab, cols in tabs.items():
        ws = titulos.get(tab)
        if ws is None:
            logger.warning(f"[{label}] solapa operativa '{tab}' no encontrada — se omite")
            continue
        try:
            vals = _leer_valores(ws)
        except Exception as e:
            logger.warning(f"[{label}] no se pudo leer '{tab}' para git: {e}")
            continue
        destino = carpeta / f"{_slug(tab)}.csv"
        with destino.open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["_fila"] + [get_column_letter(c + 1) for c in cols])
            for i, fila in enumerate(vals, start=1):
                w.writerow([i] + [(fila[c] if c < len(fila) else "") for c in cols])
        escritos.append(destino)
        logger.info(f"[{label}] backup git: {destino} ({len(vals)} filas, "
                    f"cols {[get_column_letter(c+1) for c in cols]})")
    return escritos


def _git(args: list[str], timeout: int = 120) -> tuple[int, str]:
    try:
        r = subprocess.run(["git"] + args, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout + r.stderr).strip()
    except Exception as e:
        return 1, str(e)


def commitear_y_pushear(push: bool, hoy_hms: str) -> None:
    code, out = _git(["add", str(DIR_GIT)])
    if code != 0:
        logger.warning(f"git add falló (se omite commit): {out}")
        return
    code, _ = _git(["diff", "--cached", "--quiet", "--", str(DIR_GIT)])
    if code == 0:
        logger.info("Backup operativo sin cambios respecto al último commit — nada que commitear.")
        return
    code, out = _git(["commit", "-m", f"backup operativo Sheets {hoy_hms}", "--", str(DIR_GIT)])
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
    parser = argparse.ArgumentParser(description="Backup diario de los Google Sheets (local + git operativo)")
    parser.add_argument("--no-git", action="store_true", help="Sólo copias locales (xlsx).")
    parser.add_argument("--no-local", action="store_true", help="Sólo csv operativo + push.")
    parser.add_argument("--no-push", action="store_true", help="No pushea (commit local sí).")
    args = parser.parse_args()

    configurar_logging()
    hoy = date.today().strftime("%Y-%m-%d")
    hoy_hms = datetime.now().strftime("%Y-%m-%d %H:%M")
    logger.info(f"=== Backup Sheets — {hoy_hms} ===")

    try:
        gc = gspread.service_account(filename=CREDS)
    except Exception as e:
        logger.error(f"No se pudo autenticar contra Google: {e}")
        return 0

    for cfg in SPREADSHEETS:
        label = cfg["label"]
        modo, ref = cfg["abrir"]
        try:
            ss = gc.open(ref) if modo == "nombre" else gc.open_by_key(ref)
        except Exception as e:
            logger.error(f"[{label}] no se pudo abrir el spreadsheet ({modo}={ref}): {e}")
            continue

        if not args.no_local:
            try:
                backup_local(ss, label, hoy)
            except Exception as e:
                logger.error(f"[{label}] backup local falló: {e}", exc_info=True)

        if not args.no_git:
            try:
                backup_operativo(ss, label, cfg["tabs_operativas"])
            except Exception as e:
                logger.error(f"[{label}] backup git falló: {e}", exc_info=True)

    if not args.no_local:
        _prune_local()

    if not args.no_git:
        try:
            commitear_y_pushear(push=not args.no_push, hoy_hms=hoy_hms)
        except Exception as e:
            logger.error(f"Commit/push del backup operativo falló: {e}", exc_info=True)

    logger.info("=== Backup Sheets: fin ===")
    return 0


if __name__ == "__main__":
    sys.exit(main())
