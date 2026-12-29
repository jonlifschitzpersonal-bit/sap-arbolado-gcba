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
from pathlib import Path

SKIP_FILE = Path("skip_avisos.txt")


def _cargar_skip() -> set[str]:
    """Lee skip_avisos.txt y devuelve el set de números de aviso a ignorar."""
    if not SKIP_FILE.exists():
        return set()
    avisos = set()
    for linea in SKIP_FILE.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#"):
            continue
        avisos.add(linea)
    return avisos

from drive_client import leer_avisos_pendientes, escribir_resultados, get_sheet_instance, verificar_estructura
import _estructura
import completar_planilla
from sap_client import (procesar_iw22, procesar_iw36, OrdenYaExiste,
                        AvisoCerradoEnSap, SapRechazaOrden, SapNoAbrioPantalla)
from sap_prestacion_puntual import cambiar_a_poda, PrestacionNoSeCambia
from report_pdf import registrar_corrida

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
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Procesar como máximo N avisos (útil para lotes de prueba)",
    )
    args = parser.parse_args()

    configurar_logging()
    inicio = datetime.now()
    logger.info("=" * 60)
    logger.info(f"Inicio del agente — {inicio.strftime('%Y-%m-%d %H:%M:%S')}")
    if args.dry_run:
        logger.info("MODO DRY-RUN activado — no se modificará nada")
    logger.info("=" * 60)

    # 1. Leer avisos pendientes del Drive. Los que traen mes de liquidación (col T)
    # en curso, el anterior o el siguiente NO son de este flujo: los crea ya aceptados
    # `main_puntuales_aceptados.py`, paso 3c de run_main.bat (Guido + Jonathan,
    # 14/12/2026). El reparto es `drive_client.aviso_se_acepta`.
    try:
        if not args.dry_run:
            completar_planilla.completar(get_sheet_instance())
        avisos = leer_avisos_pendientes(dry_run=args.dry_run, aceptados=False)
    except Exception as e:
        logger.error(f"Error leyendo Drive: {e}")
        sys.exit(1)

    if not avisos:
        # 0 pendientes: confirmar que no es por columnas movidas en el Excel.
        problemas = verificar_estructura(get_sheet_instance())
        if not _estructura.reportar_estructura(problemas, "PUNTUALES", logger):
            sys.exit(2)
        logger.info("No hay avisos pendientes para procesar. Fin.")
        return

    # Filtrar aviso específico si se pasó --aviso
    if args.aviso:
        avisos = [a for a in avisos if a.numero == args.aviso]
        if not avisos:
            logger.warning(f"No se encontró el aviso {args.aviso} con estado INIC.")
            return

    # Aplicar skip list (skip_avisos.txt) — avisos con problemas conocidos en SAP
    skip = _cargar_skip()
    if skip:
        antes = len(avisos)
        salteados = [a.numero for a in avisos if a.numero in skip]
        avisos = [a for a in avisos if a.numero not in skip]
        if salteados:
            logger.info(f"Salteando {len(salteados)} aviso(s) de skip_avisos.txt: {', '.join(salteados)}")

    # Aplicar límite (lotes de prueba)
    if args.limit is not None and args.limit > 0:
        total_orig = len(avisos)
        avisos = avisos[: args.limit]
        logger.info(f"--limit {args.limit} aplicado: procesando {len(avisos)} de {total_orig} avisos")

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

    total_pendientes_inicial = len(avisos)

    # 3. Procesar cada aviso
    errores = []
    exitosos = []

    from pausa_entre_casos import entre_casos
    for aviso in entre_casos(avisos):
        logger.info(f"--- Procesando aviso {aviso.numero} ({len(aviso.posiciones)} posición/es) ---")
        try:
            # ESTADO 'Cambiar prestacion y aceptado': primero a poda (Guido, 14/12/2026)
            if aviso.cambiar_prestacion:
                cambiar_a_poda(aviso)

            # IW22: crear orden ARRE
            numero_orden, titulo_con_ppu = procesar_iw22(aviso)

            if numero_orden == "MANUAL" or not numero_orden.strip():
                logger.error(
                    f"Aviso {aviso.numero}: número de orden vacío o no leído ('{numero_orden}'). "
                    "ABORTANDO sin tocar Drive — SAP probablemente no creó la orden."
                )
                errores.append({"aviso": aviso.numero, "error": f"orden no creada en SAP (valor='{numero_orden}')"})
                continue

            # Avisos extra de la misma celda de col B (Guido 21/08/2026). Los que
            # no se pudieron vincular NO son falla del robot: es un dato que
            # alguien tiene que resolver, así que van al informe semanal de
            # Guido, no a la alerta técnica de Telegram.
            _direccion = aviso.posiciones[0].direccion if aviso.posiciones else ""
            _fila = aviso.posiciones[0].row_index if aviso.posiciones else "?"
            for _num, _motivo in getattr(procesar_iw22, "_ultimos_no_vinculados", []):
                logger.warning(
                    f"Fila {_fila} ({_direccion or 'sin direccion'}, aviso "
                    f"{aviso.numero}): el aviso {_num} no se pudo vincular a la "
                    f"orden {numero_orden} porque {_motivo}. Hay que vincularlo a "
                    f"mano en la pestaña Objetos, o dejarlo en una fila propia."
                )
            _vinc = getattr(procesar_iw22, "_ultimos_vinculados", [])
            if _vinc:
                logger.info(
                    f"Aviso {aviso.numero}: avisos vinculados a la orden "
                    f"{numero_orden}: {', '.join(_vinc)}"
                )

            # IW36: crear ARME
            numero_arme = procesar_iw36(numero_orden, titulo_con_ppu)

            if numero_arme == "MANUAL" or not numero_arme.strip():
                logger.error(
                    f"Aviso {aviso.numero}: orden={numero_orden} creada en SAP pero ARME vacío "
                    f"('{numero_arme}'). NO se toca Drive — chequear ARME manualmente."
                )
                errores.append({"aviso": aviso.numero, "error": f"ARME no creado (orden={numero_orden}, arme='{numero_arme}')"})
                continue

            # Actualizar Drive
            escribir_resultados(sheet, aviso.posiciones, numero_orden, numero_arme, dry_run=False)
            exitosos.append({
                "aviso": aviso.numero,
                "orden": numero_orden,
                "arme": numero_arme,
                "posiciones": len(aviso.posiciones),
            })
            logger.info(f"Aviso {aviso.numero}: OK — orden={numero_orden} ARME={numero_arme}")

        except (OrdenYaExiste, AvisoCerradoEnSap, PrestacionNoSeCambia) as e:
            # Caso a destrabar del lado del dato, no falla del robot: se loguea como
            # WARNING y en castellano para que salga por el PDF de Guido y no por la
            # alerta técnica de Telegram (ver ..\_alertas\README.md).
            logger.warning(str(e))
            errores.append({"aviso": aviso.numero, "error": str(e)})

        except SapRechazaOrden as e:
            # Sin traceback: se clasificaría solo como excepción de Python técnica
            # y taparía lo que dijo SAP. Los dos puntos pegados al nº de aviso.
            logger.error(f"Aviso {aviso.numero}: {e}")
            errores.append({"aviso": aviso.numero, "error": str(e)})

        except SapNoAbrioPantalla as e:
            # SAP no abre IW22: seguir solo repite el mismo error por cada aviso
            # (02/11/2026: 0/10 y 0/17). Se corta; lo pendiente lo toma la
            # corrida siguiente.
            logger.error(f"Aviso {aviso.numero}: ERROR — {e}")
            errores.append({"aviso": aviso.numero, "error": str(e)})
            logger.error("Corto la corrida: SAP no esta abriendo IW22. No sigo con los demas.")
            break
        except Exception as e:
            logger.error(f"Aviso {aviso.numero}: ERROR — {e}", exc_info=True)
            errores.append({"aviso": aviso.numero, "error": str(e)})

    # 4. Resumen final
    fin = datetime.now()
    logger.info("=" * 60)
    logger.info(f"Resumen: {len(exitosos)}/{len(avisos)} avisos procesados correctamente")
    if errores:
        logger.warning(f"Errores ({len(errores)}):")
        for err in errores:
            logger.warning(f"  Aviso {err['aviso']}: {err['error']}")

    # 5. Registrar corrida en el historial y regenerar el PDF acumulado
    try:
        pdf_path = registrar_corrida(
            exitosos=exitosos,
            errores=errores,
            inicio=inicio,
            fin=fin,
            total_pendientes=total_pendientes_inicial,
        )
        logger.info(f"Reporte PDF actualizado: {pdf_path}")
    except Exception as e:
        logger.error(f"No se pudo actualizar el reporte PDF: {e}", exc_info=True)

    logger.info("Fin del agente")
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
