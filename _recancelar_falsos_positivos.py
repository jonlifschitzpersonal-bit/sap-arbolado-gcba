"""
Re-cancela en SAP los avisos que quedaron como FALSO POSITIVO: el Drive los
marcaba col E=CANC pero en SAP seguían sin cancelar (estado INIC), detectados con
`_audit_cancelados_sap.py` el 11/06/2026.

Caso puntual (mismo patrón que `_reparar_avisos.py` / `_reparar_408327409.py`):
los avisos están hardcodeados abajo. Como su col E en el Drive ya dice CANC, el
flujo normal de `_cancelar_denegados.py` (que filtra col E=INIC) NO los levanta;
por eso este script los procesa explícitamente.

Para cada aviso:
  1. cancelar_aviso_sap (flujo IW22: texto largo -> PLAN -> CANC -> grabar) con la
     VERIFICACIÓN nueva (relee el estado en SAP; lanza si no quedó en CANC).
  2. escribir_cancelado (deja col E=CANC en el Drive; defensivo contra desfase).

Uso:
    py _recancelar_falsos_positivos.py --dry-run     # lista qué haría
    py _recancelar_falsos_positivos.py --limit 1     # probar con el primero
    py _recancelar_falsos_positivos.py --aviso S00673519/26
    py _recancelar_falsos_positivos.py               # todos
"""

import argparse
import logging
import sys
from datetime import datetime

from drive_client import Aviso, Posicion, _get_sheet, get_sheet_instance, COL_B, COL_E, COL_O
from sap_client import _get_session
from _cancelar_denegados import cancelar_aviso_sap, escribir_cancelado, configurar_logging

# Falsos positivos detectados por _audit_cancelados_sap.py (11/06/2026).
# (fila de referencia al momento de la auditoría; la fila real se relocaliza por col B)
FALSOS_POSITIVOS = [
    "S00673519/26",  # fila 242
    "S00688175/26",  # fila 260
    "S00686633/26",  # fila 261
    "S00686558/26",  # fila 264
    "S00691847/26",  # fila 266
    "S00691444/26",  # fila 268
    "S00693722/26",  # fila 271
]

logger = logging.getLogger(__name__)


def construir_avisos(objetivos: list[str]) -> list[Aviso]:
    """Arma objetos Aviso buscando cada nº objetivo por col B en el Sheet,
    tomando todas sus filas (col E / col O para contexto)."""
    sheet = _get_sheet()
    all_rows = sheet.get_all_values()

    por_aviso: dict[str, Aviso] = {}
    for i, row in enumerate(all_rows[1:], start=2):
        def g(idx, r=row):
            return r[idx].strip() if idx < len(r) else ""
        aviso_num = g(COL_B)
        if aviso_num not in objetivos:
            continue
        pos = Posicion(
            row_index=i,
            aviso=aviso_num,
            especie="", altura="", clave_poda="", clave_retiro="",
            condicion=g(COL_O),
            estado=g(COL_E),
        )
        por_aviso.setdefault(aviso_num, Aviso(numero=aviso_num)).posiciones.append(pos)

    # Mantener el orden de FALSOS_POSITIVOS y avisar de los no encontrados
    ordenados = []
    for num in objetivos:
        if num in por_aviso:
            ordenados.append(por_aviso[num])
        else:
            logger.warning(f"Aviso {num} no encontrado en el Sheet — se omite")
    return ordenados


def main() -> None:
    parser = argparse.ArgumentParser(description="Re-cancela falsos positivos de cancelación")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--aviso", type=str, default=None)
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()

    configurar_logging()
    logger.info("=" * 60)
    logger.info(f"Re-cancelar falsos positivos — {datetime.now():%Y-%m-%d %H:%M:%S}")
    logger.info("=" * 60)

    objetivos = FALSOS_POSITIVOS
    if args.aviso:
        objetivos = [args.aviso]

    avisos = construir_avisos(objetivos)
    if args.limit:
        avisos = avisos[: args.limit]

    logger.info(f"Avisos a re-cancelar: {len(avisos)}")
    for av in avisos:
        filas = [p.row_index for p in av.posiciones]
        estados = {p.estado for p in av.posiciones}
        logger.info(f"  {av.numero} | filas {filas} | col E actual={estados} | cond='{av.posiciones[0].condicion}'")

    if args.dry_run:
        logger.info("DRY-RUN — no se toca SAP ni Drive.")
        return

    sheet = get_sheet_instance()
    session = _get_session()

    exitosos, errores = [], []
    for aviso in avisos:
        logger.info(f"--- Re-cancelando {aviso.numero} ---")
        try:
            cancelar_aviso_sap(session, aviso.numero)   # verifica CANC en SAP o lanza
            escribir_cancelado(sheet, aviso.posiciones)  # deja col E=CANC (defensivo)
            exitosos.append(aviso.numero)
            logger.info(f"OK: {aviso.numero} cancelado y confirmado en SAP")
        except Exception as e:
            logger.error(f"ERROR {aviso.numero}: {e}", exc_info=True)
            errores.append({"aviso": aviso.numero, "error": str(e)})

    logger.info("=" * 60)
    logger.info(f"Resumen: {len(exitosos)}/{len(avisos)} re-cancelados y confirmados")
    if errores:
        logger.warning(f"Errores ({len(errores)}):")
        for err in errores:
            logger.warning(f"  {err['aviso']}: {err['error']}")
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
