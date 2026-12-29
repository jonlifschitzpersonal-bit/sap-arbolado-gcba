"""
=============================================================================
FLUJO PLANTACIONES — NO MEZCLAR CON PUNTUALES NI CAMPAÑA
=============================================================================

Orquestador del flujo de PLANTACIONES. Cuando el usuario pida "corrida de
plantaciones" se usa SOLO este script. NO mezclar con `main.py` (puntuales)
ni con `_campana_a_poda.py` (campaña).

Uso:
    py main_plantaciones.py                 # corrida normal del día
    py main_plantaciones.py --dry-run       # lista filas que procesaría sin tocar SAP/Drive
    py main_plantaciones.py --limit 5       # procesa hasta 5 filas (lote de prueba)
    py main_plantaciones.py --fila 7        # procesa solo esa fila del Sheet
    py main_plantaciones.py --fecha 2026-06-05
                                            # procesa filas con col L = fecha indicada
                                            # (default: fecha de HOY)

Filtro de procesamiento:
    col L (fecha de liberación) == fecha de referencia (default = hoy)
    AND col F (Estado SAP) ∈ {INIC, PROG, vacío}

Routing por sub-caso (dentro de `sap_plantaciones.procesar_fila`):
    Caso A — col C vacía + col D vacía → IW31 + IW36
    Caso B — col C llena + col D vacía → IW22 + IW36
    Caso C — col D llena + col E vacía → solo IW36

Al terminar OK:
    col D = nº orden ARRE, col E = nº ARME, col F = "OPER".

Skip list: `skip_plantaciones.txt` (uno por línea; `#` para comentarios).
Soporta saltear por nº de fila o por nº de aviso (cuando aplique).
"""

import argparse
import logging
import sys
from datetime import datetime, date
from pathlib import Path

from plantaciones_client import (
    FilaPlantacion,
    leer_filas_pendientes,
    escribir_resultado,
    get_sheet_instance,
    verificar_estructura,
    ESTADO_FINAL_OPER,
)
import _estructura
from sap_plantaciones import procesar_fila
from report_plantaciones_pdf import registrar_corrida_plantaciones

SKIP_FILE = Path("skip_plantaciones.txt")
LOG_FILE = "arbolado.log"


def _cargar_skip() -> set[str]:
    """
    Lee skip_plantaciones.txt y devuelve el set de identificadores a ignorar.
    Cada línea puede ser un nº de fila (`row:7`) o un nº de aviso (`S0067...`).
    """
    if not SKIP_FILE.exists():
        return set()
    items = set()
    for linea in SKIP_FILE.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#"):
            continue
        # Soportar comentarios inline: "row:502   # motivo" -> "row:502"
        linea = linea.split("#", 1)[0].strip()
        if linea:
            items.add(linea)
    return items


def _es_salteada(fila: FilaPlantacion, skip: set[str]) -> bool:
    if f"row:{fila.row_index}" in skip:
        return True
    if fila.aviso.strip() and fila.aviso.strip() in skip:
        return True
    return False


def configurar_logging() -> None:
    fmt = "%(asctime)s [%(levelname)s] %(message)s"
    handlers = [
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ]
    logging.basicConfig(level=logging.INFO, format=fmt, handlers=handlers)


logger = logging.getLogger(__name__)


def main() -> None:
    parser = argparse.ArgumentParser(description="Agente PLANTACIONES — GCBA Arbolado")
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Solo lista filas que procesaría, sin tocar SAP ni Drive",
    )
    parser.add_argument(
        "--fila", type=int, default=None,
        help="Procesar solo la fila N del Sheet (1-based, como aparece en Drive)",
    )
    parser.add_argument(
        "--limit", type=int, default=None,
        help="Procesar como máximo N filas (lote de prueba)",
    )
    parser.add_argument(
        "--fecha", type=str, default=None,
        help="Fecha de referencia para filtrar col L (YYYY-MM-DD). Default: hoy.",
    )
    args = parser.parse_args()

    configurar_logging()
    inicio = datetime.now()

    if args.fecha:
        try:
            referencia = datetime.strptime(args.fecha, "%Y-%m-%d").date()
        except ValueError:
            print(f"--fecha inválida: '{args.fecha}'. Formato esperado YYYY-MM-DD.")
            sys.exit(2)
    else:
        referencia = date.today()

    logger.info("=" * 60)
    logger.info(f"AGRANDAR PLANTERA — inicio {inicio.strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info(f"Fecha de referencia (col L): {referencia.isoformat()}")
    if args.dry_run:
        logger.info("MODO DRY-RUN — no se modificará nada")
    logger.info("=" * 60)

    # 1. Leer filas pendientes del Drive
    try:
        filas = leer_filas_pendientes(dry_run=args.dry_run, referencia=referencia)
    except Exception as e:
        logger.error(f"Error leyendo Drive (PLANTACIONES): {e}", exc_info=True)
        sys.exit(1)

    if not filas:
        # 0 pendientes: confirmar que no es por columnas movidas en el Excel.
        problemas = verificar_estructura(get_sheet_instance())
        if not _estructura.reportar_estructura(problemas, "AGRANDAR_PLANTERA", logger):
            sys.exit(2)
        logger.info("No hay filas pendientes para procesar. Fin.")
        return

    # Filtrar fila específica si se pasó --fila
    if args.fila is not None:
        filas = [f for f in filas if f.row_index == args.fila]
        if not filas:
            logger.warning(f"No hay fila con row_index={args.fila} pendiente para procesar.")
            return

    # Skip list
    skip = _cargar_skip()
    if skip:
        salteadas = [f for f in filas if _es_salteada(f, skip)]
        filas = [f for f in filas if not _es_salteada(f, skip)]
        if salteadas:
            ids = ", ".join(f"row:{f.row_index}" for f in salteadas)
            logger.info(f"Salteando {len(salteadas)} fila(s) por skip_plantaciones.txt: {ids}")

    # Límite (lotes de prueba)
    if args.limit is not None and args.limit > 0:
        total_orig = len(filas)
        filas = filas[: args.limit]
        logger.info(f"--limit {args.limit} aplicado: {len(filas)} de {total_orig} filas")

    logger.info(f"Filas a procesar: {len(filas)}")

    if args.dry_run:
        logger.info("Dry-run completado. No se realizaron cambios.")
        return

    # 2. Conexión al Drive (sheet) para escribir resultados
    try:
        sheet = get_sheet_instance()
    except Exception as e:
        logger.error(f"Error conectando al Drive: {e}", exc_info=True)
        sys.exit(1)

    total_pendientes_inicial = len(filas)
    exitosos: list[dict] = []
    errores: list[dict] = []

    # ------------------------------------------------------------------
    # 3. Agrupar filas en clusters (1 cluster = 1 carga en SAP).
    #
    # Igual que en puntuales (1 aviso = 1 orden = 1 ARME = N filas del
    # Drive), en plantaciones varias filas pueden compartir un mismo aviso
    # (Caso B) o una misma orden ARRE (Caso C). Si no agrupamos, el script
    # procesaría cada fila por separado y SAP rechazaría las repetidas
    # (orden ya tiene suborden), generando "falsos errores".
    #
    # Reglas de cluster:
    #   Caso A → cada fila es su propio cluster (key = row_index único)
    #   Caso B → cluster por aviso  (key = "B:{aviso}")
    #   Caso C → cluster por orden  (key = "C:{arre}")
    #
    # La "fila representante" (primera del cluster en el orden del Sheet)
    # es la que dispara la carga real en SAP. Las otras filas del cluster
    # se actualizan en el Drive con los mismos nº de orden + ARME.
    # ------------------------------------------------------------------

    clusters: dict[str, list] = {}
    orden_de_keys: list[str] = []
    for fila in filas:
        caso = fila.caso()
        if caso == "B" and fila.aviso.strip():
            key = f"B:{fila.aviso.strip()}"
        elif caso == "C" and fila.arre.strip():
            key = f"C:{fila.arre.strip()}"
        else:  # Caso A o cualquier otro: una fila = un cluster
            key = f"{caso}:row{fila.row_index}"
        if key not in clusters:
            clusters[key] = []
            orden_de_keys.append(key)
        clusters[key].append(fila)

    n_clusters = len(orden_de_keys)
    n_compartidas = sum(len(v) - 1 for v in clusters.values())
    logger.info(
        f"Agrupación: {len(filas)} filas -> {n_clusters} clusters "
        f"({n_compartidas} fila/s comparten orden con otra del cluster)"
    )

    # 4. Procesar cluster por cluster
    from pausa_entre_casos import entre_casos
    for key in entre_casos(orden_de_keys):
        cluster = clusters[key]
        principal = cluster[0]
        caso = principal.caso()
        n = len(cluster)
        filas_str = ", ".join(str(f.row_index) for f in cluster)

        if n > 1:
            logger.info(
                f"--- Cluster {key} (caso {caso}, {n} filas: {filas_str}) "
                f"| principal=fila {principal.row_index} ---"
            )
        else:
            logger.info(
                f"--- Fila {principal.row_index} | caso {caso} | "
                f"direccion='{principal.direccion}' | aviso='{principal.aviso}' "
                f"| ARRE='{principal.arre}' | ARME='{principal.arme}' ---"
            )

        try:
            numero_orden, numero_arme = procesar_fila(principal)

            # --- Validaciones defensivas: no tocar Drive si algo no cuadra ---
            if not numero_orden.strip():
                logger.error(
                    f"Cluster {key}: nº de orden vacío. "
                    "ABORTANDO sin tocar Drive."
                )
                for f in cluster:
                    errores.append({
                        "fila": f.row_index, "caso": caso,
                        "direccion": f.direccion, "aviso": f.aviso,
                        "error": "orden no creada / no leída en SAP",
                    })
                continue

            if not numero_arme.strip():
                logger.error(
                    f"Cluster {key}: orden={numero_orden} OK pero ARME vacío "
                    "(probable falso positivo IW36). Escribo SOLO col D en las "
                    "filas del cluster, dejo F='PROG' para reintentar mañana."
                )
                for f in cluster:
                    # No reescribir col D en Caso C (ya estaba en el Drive)
                    nro = None if caso == "C" else numero_orden
                    escribir_resultado(
                        sheet, f,
                        numero_orden=nro,
                        numero_arme=None,
                        estado_final="PROG",
                        dry_run=False,
                    )
                    errores.append({
                        "fila": f.row_index, "caso": caso,
                        "direccion": f.direccion, "aviso": f.aviso,
                        "orden": numero_orden,
                        "error": "ARME no creado (Caso C pendiente para próxima corrida)",
                    })
                continue

            # --- Cluster OK: escribir orden + ARME + OPER en todas las filas ---
            for f in cluster:
                # Caso C: la orden ya existía → no sobrescribir col D.
                nro = None if caso == "C" else numero_orden
                escribir_resultado(
                    sheet, f,
                    numero_orden=nro,
                    numero_arme=numero_arme,
                    estado_final=ESTADO_FINAL_OPER,
                    dry_run=False,
                )
                exitosos.append({
                    "fila": f.row_index, "caso": caso,
                    "direccion": f.direccion, "aviso": f.aviso,
                    "orden": numero_orden, "arme": numero_arme,
                })
            logger.info(
                f"Cluster {key}: OK — orden={numero_orden} ARME={numero_arme} "
                f"replicado en {n} fila/s ({filas_str})"
            )

        except Exception as e:
            logger.error(f"Cluster {key}: ERROR — {e}", exc_info=True)
            for f in cluster:
                errores.append({
                    "fila": f.row_index, "caso": caso,
                    "direccion": f.direccion, "aviso": f.aviso,
                    "error": str(e),
                })

    # 4. Resumen
    fin = datetime.now()
    logger.info("=" * 60)
    logger.info(f"Resumen AGRANDAR PLANTERA: {len(exitosos)}/{len(filas)} filas OK")
    if errores:
        logger.warning(f"Errores ({len(errores)}):")
        for err in errores:
            logger.warning(f"  fila {err['fila']} ({err.get('caso','?')}): {err['error']}")

    # 5. Reporte PDF separado del de puntuales
    try:
        pdf_path = registrar_corrida_plantaciones(
            exitosos=exitosos,
            errores=errores,
            inicio=inicio,
            fin=fin,
            total_pendientes=total_pendientes_inicial,
            referencia=referencia,
        )
        logger.info(f"Reporte PDF (PLANTACIONES) actualizado: {pdf_path}")
    except Exception as e:
        logger.error(f"No se pudo actualizar el reporte PDF de plantaciones: {e}", exc_info=True)

    logger.info("Fin AGRANDAR PLANTERA")
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
