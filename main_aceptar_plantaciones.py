"""
=============================================================================
FLUJO ACEPTAR PLANTACIONES — NO MEZCLAR CON LOS DEMÁS
=============================================================================

Orquestador del flujo "ACEPTAR PLANTACIONES". Cuando el usuario pida "corrida
de aceptar plantaciones" se usa SOLO este script. NO mezclar con:
  - `main_plantaciones.py` (plantaciones "normal", filtra por col L = hoy)
  - `main.py` (puntuales) ni `_campana_a_poda.py` (campaña).

Uso:
    py main_aceptar_plantaciones.py                 # corrida normal (col K = mes actual)
    py main_aceptar_plantaciones.py --dry-run       # lista filas sin tocar SAP/Drive
    py main_aceptar_plantaciones.py --limit 5       # procesa hasta 5 filas
    py main_aceptar_plantaciones.py --fila 7        # procesa solo esa fila del Sheet
    py main_aceptar_plantaciones.py --mes julio     # filtra col K con ese mes (default: mes actual)

Filtro de procesamiento:
    col K (Mes de Liquidación) contiene el mes objetivo (default = mes actual)
    AND col F (Estado SAP) NO es terminal (se procesa todo salvo REOK/CANC)

Routing por sub-caso (dentro de `sap_aceptar_plantaciones.procesar_fila`):
    Caso A — col C vacía + col D vacía → IW31 + IW36 (aceptado)
    Caso B — col C llena + col D vacía → IW22 + IW36 (aceptado)
    Caso C — col D llena + col E vacía → solo IW36 (aceptado)
    Caso D — col D y col E llenas     → solo IW32: acepta el ARME ya existente

Al terminar OK:
    col D = nº orden ARRE, col E = nº ARME, col F = "REOK".

Skip list: `skip_aceptar_plantaciones.txt` (uno por línea; `#` para comentarios).
Soporta saltear por nº de fila (`row:7`) o por nº de aviso.
"""

import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path

from aceptar_plantaciones_client import (
    FilaAceptarPlantacion,
    ident_caso,
    leer_filas_pendientes,
    escribir_resultado,
    get_sheet_instance,
    verificar_estructura,
    ESTADO_FINAL_REOK,
)
import _estructura
from sap_aceptar_plantaciones import procesar_fila
from report_aceptar_plantaciones_pdf import registrar_corrida_aceptar_plantaciones

SKIP_FILE = Path("skip_aceptar_plantaciones.txt")
LOG_FILE = "arbolado.log"


def _cargar_skip() -> set[str]:
    if not SKIP_FILE.exists():
        return set()
    items = set()
    for linea in SKIP_FILE.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#"):
            continue
        # Soportar comentario inline: "S00... # nota" → quedarse con el token previo
        linea = linea.split("#", 1)[0].strip()
        if linea:
            items.add(linea)
    return items


def _es_salteada(fila: FilaAceptarPlantacion, skip: set[str]) -> bool:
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
    parser = argparse.ArgumentParser(description="Agente ACEPTAR PLANTACIONES — GCBA Arbolado")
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
        "--mes", type=str, default=None,
        help="Mes de liquidación a filtrar en col K (ej 'junio'). Default: mes actual.",
    )
    parser.add_argument(
        "--parar-en-error", action="store_true",
        help="Corta la corrida apenas una fila/cluster falla (no sigue con las demás).",
    )
    args = parser.parse_args()

    configurar_logging()
    inicio = datetime.now()

    logger.info("=" * 60)
    logger.info(f"PLANTACIONES — inicio {inicio.strftime('%Y-%m-%d %H:%M:%S')}")
    if args.mes:
        logger.info(f"Mes de liquidación (col K): {args.mes}")
    if args.dry_run:
        logger.info("MODO DRY-RUN — no se modificará nada")
    logger.info("=" * 60)

    # 1. Leer filas pendientes del Drive
    try:
        filas = leer_filas_pendientes(dry_run=args.dry_run, mes=args.mes)
    except Exception as e:
        logger.error(f"Error leyendo Drive (ACEPTAR PLANTACIONES): {e}", exc_info=True)
        sys.exit(1)

    if not filas:
        # 0 pendientes: confirmar que no es por columnas movidas en el Excel.
        problemas = verificar_estructura(get_sheet_instance())
        if not _estructura.reportar_estructura(problemas, "PLANTACIONES", logger):
            sys.exit(2)
        logger.info("No hay filas pendientes para procesar. Fin.")
        return

    if args.fila is not None:
        filas = [f for f in filas if f.row_index == args.fila]
        if not filas:
            logger.warning(f"No hay fila con row_index={args.fila} pendiente para procesar.")
            return

    skip = _cargar_skip()
    if skip:
        salteadas = [f for f in filas if _es_salteada(f, skip)]
        filas = [f for f in filas if not _es_salteada(f, skip)]
        if salteadas:
            ids = ", ".join(f"row:{f.row_index}" for f in salteadas)
            logger.info(f"Salteando {len(salteadas)} fila(s) por skip_aceptar_plantaciones.txt: {ids}")

    if args.limit is not None and args.limit > 0:
        total_orig = len(filas)
        filas = filas[: args.limit]
        logger.info(f"--limit {args.limit} aplicado: {len(filas)} de {total_orig} filas")

    logger.info(f"Filas a procesar: {len(filas)}")

    if args.dry_run:
        logger.info("Dry-run completado. No se realizaron cambios.")
        return

    # 2. Conexión al Drive para escribir resultados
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
    #   Caso A → cada fila es su propio cluster
    #   Caso B → cluster por aviso  (key = "B:{aviso}")
    #   Caso C → cluster por orden  (key = "C:{arre}")
    # ------------------------------------------------------------------
    clusters: dict[str, list] = {}
    orden_de_keys: list[str] = []
    for fila in filas:
        caso = fila.caso()
        if caso == "B" and fila.aviso.strip():
            key = f"B:{fila.aviso.strip()}"
        elif caso == "C" and fila.arre.strip():
            key = f"C:{fila.arre.strip()}"
        elif caso == "D" and fila.arme.strip():
            key = f"D:{fila.arme.strip()}"   # varias filas pueden compartir el ARME
        else:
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

            if not numero_orden.strip():
                logger.error(f"Cluster {key}: nº de orden vacío. ABORTANDO sin tocar Drive.")
                for f in cluster:
                    errores.append({
                        "fila": f.row_index, "caso": caso,
                        "direccion": f.direccion, "aviso": f.aviso,
                        "error": "orden no creada / no leída en SAP",
                    })
                if args.parar_en_error:
                    logger.error("FRENANDO la corrida por error (--parar-en-error).")
                    break
                continue

            if not numero_arme.strip() and caso == "D":
                # El ARME ya existía y no quedó verificado en ACEP: NO se toca el
                # Drive (pisar la col F borraría el estado que dejó "agrandar
                # plantera"). La fila vuelve a entrar sola en la próxima corrida.
                logger.error(
                    f"Cluster {key}: el ARME {principal.arme} no quedó en ACEP — "
                    "Drive intacto, se reintenta en la próxima corrida."
                )
                for f in cluster:
                    errores.append({
                        "fila": f.row_index, "caso": caso,
                        "direccion": f.direccion, "aviso": f.aviso,
                        "orden": numero_orden,
                        "error": f"ARME {f.arme} no quedó en ACEP (Drive intacto)",
                    })
                if args.parar_en_error:
                    logger.error("FRENANDO la corrida por error (--parar-en-error).")
                    break
                continue

            if not numero_arme.strip():
                logger.error(
                    f"Cluster {key}: orden={numero_orden} OK pero ARME vacío "
                    "(probable falso positivo IW36). Escribo SOLO col D, dejo "
                    "F='PROG' para reintentar como Caso C en la próxima corrida."
                )
                for f in cluster:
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
                if args.parar_en_error:
                    logger.error("FRENANDO la corrida por error (--parar-en-error).")
                    break
                continue

            # Cluster OK: escribir orden + ARME + REOK en todas las filas.
            # Caso C ya tiene la ARRE en el Drive; el D ya tiene ARRE y ARME
            # (solo hay que marcar el estado) -> se pasan en None para no
            # reescribir celdas con el mismo valor.
            for f in cluster:
                nro = None if caso in ("C", "D") else numero_orden
                escribir_resultado(
                    sheet, f,
                    numero_orden=nro,
                    numero_arme=None if caso == "D" else numero_arme,
                    estado_final=ESTADO_FINAL_REOK,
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
            if args.parar_en_error:
                logger.error("FRENANDO la corrida por error (--parar-en-error).")
                break

    # 5. Resumen
    fin = datetime.now()
    logger.info("=" * 60)
    logger.info(f"Resumen PLANTACIONES: {len(exitosos)}/{len(filas)} filas OK")
    if errores:
        logger.warning(f"Errores ({len(errores)}):")
        for err in errores:
            # El ident lleva el dato del caso, no la letra del sub-caso: "fila 326 (D)"
            # no le sirve a nadie para encontrar la fila después.
            ident = ident_caso(err["fila"], err.get("direccion", ""),
                               err.get("aviso", ""), err.get("orden", ""))
            # El sub-caso va en el MOTIVO, no en un segundo paréntesis: el patrón de
            # `incidencias.py` lee un solo "(dato)" pegado a los dos puntos, y con dos
            # la línea no matchea y cae en la red de seguridad como "sin identificar".
            logger.warning(f"  {ident}: caso {err.get('caso','?')} - {err['error']}")

    # 6. Reporte PDF separado
    try:
        pdf_path = registrar_corrida_aceptar_plantaciones(
            exitosos=exitosos,
            errores=errores,
            inicio=inicio,
            fin=fin,
            total_pendientes=total_pendientes_inicial,
        )
        logger.info(f"Reporte PDF (ACEPTAR PLANTACIONES) actualizado: {pdf_path}")
    except Exception as e:
        logger.error(f"No se pudo actualizar el reporte PDF: {e}", exc_info=True)

    logger.info("Fin PLANTACIONES")
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
