"""
Crea SOLO el ARME (IW36) sobre una orden IW31 ya existente del flujo EEVV,
y vuelca el numero del ARME en la col T de la fila indicada.

Uso:
    py _iw36_solo_eevv.py --fila 25 --iw31 4699268 [--titulo "..."]

El --titulo se autogenera desde col B del Sheet si no se pasa.

Reusa `cargar_caso_eevv.vbs` con flag `solo_iw36=1`: ese modo saltea la
parte de IW31 y arranca directo en IW36 sobre el nro indicado.
"""

from __future__ import annotations

import argparse
import logging
import subprocess
import sys
from pathlib import Path

from eevv_drive import get_sheet_instance, leer_pendientes, escribir_orden_sap, FilaEEVV
from main_eevv import (
    EEVV_BASE_DIR,
    EEVV_INPUT_FILE,
    EEVV_OUTPUT_FILE,
    EEVV_VBS_SCRIPT,
    EEVV_CSCRIPT_EXE,
    _leer_output_eevv,
    compactar_titulo,
    configurar_logging,
)


logger = logging.getLogger(__name__)


def _escribir_input_solo_iw36(nro_iw31: str, titulo: str) -> None:
    """El VBS espera el mismo schema que el flujo normal. Las claves no se usan
    en modo `solo_iw36=1` pero LeerInput igual itera buscando `clave_N`, así
    que pasamos cero claves y listo."""
    lineas = [
        "solo_iw36=1",
        f"nro_iw31_existente={nro_iw31}",
        f"n_presupuesto=EEVV-solo-iw36-{nro_iw31}",
        f"titulo={titulo}",
        "pdf_path=",
    ]
    EEVV_INPUT_FILE.write_text("\n".join(lineas) + "\n", encoding="cp1252")


def _buscar_fila_en_sheet(row_index: int) -> FilaEEVV | None:
    """Lee la fila pedida del Drive aunque ya no este pendiente (col T
    todavia vacia probablemente, pero por las dudas leemos cruda)."""
    sheet = get_sheet_instance()
    row = sheet.row_values(row_index)
    def col(i: int) -> str:
        return row[i].strip() if i < len(row) else ""
    return FilaEEVV(
        row_index=row_index,
        espacio=col(1),
        estado=col(15),
        link_pdf=col(11),
        orden_sap=col(19),
    )


def main() -> int:
    p = argparse.ArgumentParser(description="IW36 puntual sobre una IW31 ya creada (EEVV)")
    p.add_argument("--fila", type=int, required=True, help="Fila del Sheet (1-based) donde vuelca el ARME en col T")
    p.add_argument("--iw31", type=str, required=True, help="Numero de la orden IW31 ya creada en SAP")
    p.add_argument("--titulo", type=str, default=None, help="Titulo de la orden (default: derivado de col B)")
    args = p.parse_args()

    configurar_logging()
    logger.info(f"IW36 puntual EEVV — fila={args.fila}  iw31={args.iw31}")

    fila = _buscar_fila_en_sheet(args.fila)
    if fila is None or not fila.espacio:
        logger.error(f"No pude leer la fila {args.fila} del Sheet")
        return 1
    if fila.orden_sap:
        logger.warning(
            f"La fila {args.fila} ya tiene ORDEN SAP={fila.orden_sap!r} — abortando "
            "para no pisarla. Borrarla manualmente si querés sobreescribir."
        )
        return 1

    titulo = args.titulo or compactar_titulo(f"{fila.espacio} (PRECIARIO).pdf")
    logger.info(f"Titulo: {titulo!r}")

    _escribir_input_solo_iw36(args.iw31, titulo)
    logger.info(f"Corriendo {EEVV_VBS_SCRIPT.name} en modo solo_iw36...")
    proc = subprocess.run(
        [EEVV_CSCRIPT_EXE, "//nologo", str(EEVV_VBS_SCRIPT)],
        cwd=str(EEVV_BASE_DIR),
        capture_output=True,
        text=True,
    )
    if proc.stdout:
        logger.info(proc.stdout.strip())
    if proc.stderr:
        logger.warning(f"VBS STDERR: {proc.stderr.strip()}")

    out = _leer_output_eevv()
    status = out.get("status", "?")
    nro_iw36 = out.get("nro_iw36", "")
    logger.info(f"status={status}  IW36={nro_iw36}")

    if status != "OK" or not nro_iw36:
        logger.error(
            f"VBS fallo: step={out.get('error_step','?')} msg={out.get('error_msg','')}"
        )
        return 1

    sheet = get_sheet_instance()
    escribir_orden_sap(sheet, fila, nro_iw36, dry_run=False)
    logger.info(f"Listo — ARME {nro_iw36} escrito en col T fila {args.fila}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
