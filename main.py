"""
Orquestador principal del agente de arbolado GCBA.

Uso:
    python main.py             # Corre en producción
    python main.py --dry-run   # Solo muestra qué procesaría, sin tocar SAP ni Drive
"""

import argparse
import logging
import sys
from datetime import datetime

from drive_client import leer_avisos_pendientes, escribir_resultados, get_sheet_instance
from sap_client import procesar_iw22, procesar_iw36

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

LOG_FILE = "arbolado.log"

def configurar_logging() -> None:
    fmt = "%(asctime)s [%(levelname)s] %(message)s"
    handlers = [
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ]
    logging.basicConfig(level=logging.INFO, format=fmt, handlers=handlers)


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="Agente arbolado GCBA")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Muestra qué filas procesaría sin tocar SAP ni Drive",
    )
    parser.add_argument(
        "--aviso",
        type=str,
        default=None,
        help="Procesar un solo número de aviso (útil para testing)",
    )
    args = parser.parse_args()

    configurar_logging()
    logger.info("=" * 60)
    logger.info(f"Inicio del agente — {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    if args.dry_run:
        logger.info("MODO DRY-RUN activado — no se modificará nada")
    logger.info("=" * 60)

    # 1. Leer avisos pendientes del Drive
    try:
        avisos = leer_avisos_pendientes(dry_run=args.dry_run)
    except Exception as e:
        logger.error(f"Error leyendo Drive: {e}")
        sys.exit(1)

    if not avisos:
        logger.info("No hay avisos pendientes para procesar. Fin.")
        return

    # Filtrar aviso específico si se pasó --aviso
    if args.aviso:
        avisos = [a for a in avisos if a.numero == args.aviso]
        if not avisos:
            logger.warning(f"No se encontró el aviso {args.aviso} con estado INIC.")
            return

    logger.info(f"Avisos a procesar: {len(avisos)}")

    if args.dry_run:
        logger.info("Dry-run completado. No se realizaron cambios.")
        return

    # 2. Obtener instancia del sheet para escribir resultados al final
    try:
        sheet = get_sheet_instance()
    except Exception as e:
        logger.error(f"Error conectando al Drive: {e}")
        sys.exit(1)

    # 3. Procesar cada aviso
    errores = []
    procesados = 0

    for aviso in avisos:
        logger.info(f"--- Procesando aviso {aviso.numero} ({len(aviso.posiciones)} posición/es) ---")
        try:
            # IW22: crear orden ARRE
            numero_orden, titulo_con_ppu = procesar_iw22(aviso)

            if numero_orden == "MANUAL":
                logger.warning(
                    f"Aviso {aviso.numero}: no se pudo leer el número de orden automáticamente. "
                    "Ingresarlo manualmente en el Drive (col C)."
                )
                errores.append({"aviso": aviso.numero, "error": "número de orden no leído automáticamente"})
                continue

            # IW36: crear ARME
            numero_arme = procesar_iw36(numero_orden, titulo_con_ppu)

            if numero_arme == "MANUAL":
                logger.warning(
                    f"Aviso {aviso.numero}: orden={numero_orden} creada. "
                    "No se pudo leer el número de ARME automáticamente. Ingresarlo en col D."
                )
                errores.append({"aviso": aviso.numero, "error": "número de ARME no leído automáticamente"})
                # Igual actualizamos col C con la orden
                escribir_resultados(sheet, aviso.posiciones, numero_orden, "", dry_run=False)
                continue

            # Actualizar Drive
            escribir_resultados(sheet, aviso.posiciones, numero_orden, numero_arme, dry_run=False)
            procesados += 1
            logger.info(f"Aviso {aviso.numero}: OK — orden={numero_orden} ARME={numero_arme}")

        except Exception as e:
            logger.error(f"Aviso {aviso.numero}: ERROR — {e}", exc_info=True)
            errores.append({"aviso": aviso.numero, "error": str(e)})

    # 4. Resumen final
    logger.info("=" * 60)
    logger.info(f"Resumen: {procesados}/{len(avisos)} avisos procesados correctamente")
    if errores:
        logger.warning(f"Errores ({len(errores)}):")
        for err in errores:
            logger.warning(f"  Aviso {err['aviso']}: {err['error']}")
    logger.info("Fin del agente")
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
