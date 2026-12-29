"""
=============================================================================
FLUJO REPOSICIONES — NO MEZCLAR CON LOS DEMÁS
=============================================================================

Orquestador del flujo "REPOSICIONES". Cuando el usuario pida "corrida de
reposiciones" se usa SOLO este script. NO mezclar con:
  - `main_plantaciones.py`          ("Agrandar plantera", filtra por col L = hoy)
  - `main_aceptar_plantaciones.py`  ("Plantaciones", filtra por col K = mes)
  Los tres leen la MISMA solapa PLANTACIONES pero son flujos distintos.

Es una CORRIDA ÚNICA (Guido 10/08/2026): el lote acumulado de reposiciones ya
ejecutadas a campo que nunca se pasaron a SAP. No tiene tarea programada ni
`.bat` — se corre a mano y supervisado.

Uso:
    py main_reposiciones.py --dry-run          # lista filas sin tocar SAP ni Drive
    py main_reposiciones.py --fila 475         # procesa solo esa fila del Sheet
    py main_reposiciones.py --limit 5          # lote de prueba
    py main_reposiciones.py --parar-en-error   # corta apenas una fila falla
    py main_reposiciones.py                    # el lote completo

Filtro:
    col Observaciones == "reposición realizada"  AND  col Estado SAP == INIC
    (y la fila no tiene ya una orden anotada, ni en el Sheet ni en el registro local)

Camino en SAP, uno solo — el aviso de la col C no lo cambia nunca:
    IW31 (orden ARRE) → IW36 (ARME, aceptado hasta ACEP) → relectura en IW33

Al terminar OK:
    col D = nº de ARME, col F = "REOK".
    La ARRE NO va al Sheet (decisión de Guido): queda en el log y en
    `reportes/reposiciones_historial_AAAA-MM-DD.json`.

Skip list: `skip_reposiciones.txt` (uno por línea; `#` para comentarios).

ANTES DE CORRER CONTRA SAP: hay UNA sola sesión de SAP GUI para los tres
proyectos. Chequear que no haya una corrida programada inminente
(`schtasks /query`) — la ventana 16:00-16:30 es la peligrosa porque los otros
dos flujos de esta misma solapa corren ahí — y pausar `_sap_keepalive.py`.
"""

import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path

from reposiciones_client import (
    FilaReposicion,
    leer_filas_pendientes,
    escribir_resultado,
    get_sheet_instance,
    verificar_estructura,
    registrar_orden,
    ESTADO_FINAL_REOK,
    REGISTRO_ORDENES,
)
import _estructura
from sap_reposiciones import procesar_fila, verificar_constantes_confirmadas
from report_reposiciones_pdf import registrar_corrida_reposiciones

SKIP_FILE = Path("skip_reposiciones.txt")

# Cortacircuitos: si fallan N filas SEGUIDAS, la corrida aborta.
#
# El 10/08/2026 se cayó la sesión de SAP en mitad del lote y, como cada fila se
# procesa igual que la anterior, el flujo quemó las 110 filas restantes en dos
# segundos marcándolas todas como error contra una sesión muerta. No se perdió
# nada (no se toca el Drive si falla), pero deja un reporte ilegible y hace
# perder el rastro de dónde cortó de verdad. Tres fallas al hilo no son tres
# filas con datos raros: es el entorno caído.
MAX_FALLAS_SEGUIDAS = 3

# Log propio, no `arbolado.log`: el watcher de alertas lo tailea como fuente
# aparte (`_alertas\watcher.py`, FUENTES) y así sus fallas salen con el nombre
# del flujo que les corresponde en vez de heredar el de puntuales.
LOG_FILE = "reposiciones.log"


def _cargar_skip() -> set[str]:
    if not SKIP_FILE.exists():
        return set()
    items = set()
    for linea in SKIP_FILE.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#"):
            continue
        # Soportar comentario inline: "row:7 # nota" → quedarse con el token previo
        linea = linea.split("#", 1)[0].strip()
        if linea:
            items.add(linea)
    return items


def _es_salteada(fila: FilaReposicion, skip: set[str]) -> bool:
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
    parser = argparse.ArgumentParser(description="Agente REPOSICIONES — GCBA Arbolado")
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Solo lista las filas que procesaría, sin tocar SAP ni Drive",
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
        "--parar-en-error", action="store_true",
        help="Corta la corrida apenas una fila falla (no sigue con las demás).",
    )
    args = parser.parse_args()

    configurar_logging()
    inicio = datetime.now()

    logger.info("=" * 60)
    logger.info(f"REPOSICIONES — inicio {inicio.strftime('%Y-%m-%d %H:%M:%S')}")
    if args.dry_run:
        logger.info("MODO DRY-RUN — no se modificará nada")
    logger.info("=" * 60)

    # 1. Leer filas pendientes del Drive
    try:
        filas = leer_filas_pendientes(dry_run=args.dry_run)
    except Exception as e:
        logger.error(f"Error leyendo Drive (REPOSICIONES): {e}", exc_info=True)
        sys.exit(1)

    if not filas:
        # 0 pendientes: confirmar que no es por columnas movidas en el Excel.
        # Un "0 pendientes" falso es el modo de falla más caro del proyecto.
        problemas = verificar_estructura(get_sheet_instance())
        if not _estructura.reportar_estructura(problemas, "REPOSICIONES", logger):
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
            ids = "; ".join(f.etiqueta() for f in salteadas)
            logger.info(f"Salteando {len(salteadas)} fila(s) por {SKIP_FILE.name}: {ids}")

    if args.limit is not None and args.limit > 0:
        total_orig = len(filas)
        filas = filas[: args.limit]
        logger.info(f"--limit {args.limit} aplicado: {len(filas)} de {total_orig} filas")

    logger.info(f"Filas a procesar: {len(filas)}")

    if args.dry_run:
        logger.info("Dry-run completado. No se realizaron cambios.")
        return

    # 2. Las constantes que Guido dejó a medias frenan la corrida ACÁ, antes de
    #    abrir SAP: mejor un error claro y temprano que 178 órdenes mal cargadas.
    try:
        verificar_constantes_confirmadas()
    except RuntimeError as e:
        logger.error(str(e))
        sys.exit(3)

    # 3. Conexión al Drive para escribir resultados
    try:
        sheet = get_sheet_instance()
    except Exception as e:
        logger.error(f"Error conectando al Drive: {e}", exc_info=True)
        sys.exit(1)

    total_pendientes_inicial = len(filas)
    exitosos: list[dict] = []
    errores: list[dict] = []
    fallas_seguidas = 0

    def _registrar_falla() -> bool:
        """Suma una falla al contador. True si hay que abortar la corrida."""
        nonlocal fallas_seguidas
        fallas_seguidas += 1
        if fallas_seguidas >= MAX_FALLAS_SEGUIDAS:
            logger.error(
                f"ABORTANDO: {fallas_seguidas} filas seguidas fallaron. Eso no son "
                f"datos raros, es el entorno: revisar que SAP GUI y la VPN sigan "
                f"vivos (`py _preflight.py`). Lo cargado hasta acá está anotado en "
                f"el Drive y en {REGISTRO_ORDENES}; relanzar retoma donde quedó."
            )
            return True
        return False

    # 4. Procesar fila por fila (sin clustering: cada dirección es su propia orden)
    from pausa_entre_casos import entre_casos
    for fila in entre_casos(filas):
        logger.info(
            f"--- {fila.etiqueta()} | clave={fila.clave} | especie='{fila.especie}' ---"
        )

        numero_orden = ""
        try:
            # El callback deja constancia de la ARRE apenas SAP la devuelve, así
            # que si el IW36 falla la fila NO se vuelve a cargar mañana.
            numero_orden, numero_arme = procesar_fila(
                fila,
                on_arre_creada=lambda nro, f=fila: registrar_orden(f, arre=nro),
            )

            if not numero_orden.strip():
                logger.error(
                    f"{fila.etiqueta()}: no se creó la orden ARRE. "
                    f"Drive intacto."
                )
                errores.append({
                    "fila": fila.row_index, "direccion": fila.direccion,
                    "error": "orden ARRE no creada / no leída en SAP",
                })
                if args.parar_en_error:
                    logger.error("FRENANDO la corrida por error (--parar-en-error).")
                    break
                if _registrar_falla():
                    break
                continue

            if not numero_arme.strip():
                # La ARRE existe pero el ARME no quedó bien. NO se escribe al
                # Drive un número que no está confirmado; queda registrada en
                # `reposiciones_ordenes.json` para que nadie la duplique y para
                # que se pueda terminar a mano.
                logger.error(
                    f"{fila.etiqueta()}: la orden ARRE {numero_orden} se creó pero "
                    f"el ARME no quedó aceptado. Drive intacto — completar a mano "
                    f"y anotar el ARME en la col D. Registrada en {REGISTRO_ORDENES}."
                )
                errores.append({
                    "fila": fila.row_index, "direccion": fila.direccion,
                    "arre": numero_orden,
                    "error": f"ARME no creado/aceptado (ARRE {numero_orden} ya existe en SAP)",
                })
                if args.parar_en_error:
                    logger.error("FRENANDO la corrida por error (--parar-en-error).")
                    break
                if _registrar_falla():
                    break
                continue

            # Todo OK: primero el registro local, después el Drive.
            registrar_orden(fila, arre=numero_orden, arme=numero_arme)
            escribir_resultado(
                sheet, fila,
                numero_arme=numero_arme,
                estado_final=ESTADO_FINAL_REOK,
                dry_run=False,
            )
            exitosos.append({
                "fila": fila.row_index, "direccion": fila.direccion,
                "arre": numero_orden, "arme": numero_arme,
            })
            fallas_seguidas = 0
            logger.info(
                f"{fila.etiqueta()}: OK — ARRE={numero_orden} ARME={numero_arme} "
                f"(al Sheet fue el ARME)"
            )

        except Exception as e:
            logger.error(f"{fila.etiqueta()}: ERROR — {e}", exc_info=True)
            errores.append({
                "fila": fila.row_index, "direccion": fila.direccion,
                "arre": numero_orden,
                "error": str(e),
            })
            if args.parar_en_error:
                logger.error("FRENANDO la corrida por error (--parar-en-error).")
                break
            if _registrar_falla():
                break

    # 5. Resumen
    fin = datetime.now()
    logger.info("=" * 60)
    logger.info(f"Resumen REPOSICIONES: {len(exitosos)}/{total_pendientes_inicial} filas OK")
    if errores:
        logger.warning(f"Errores ({len(errores)}):")
        for err in errores:
            logger.warning(
                f"  '{err['direccion']}' (fila {err['fila']}): {err['error']}"
            )

    # 6. Reporte PDF + historial (única constancia de las ARRE creadas)
    try:
        pdf_path = registrar_corrida_reposiciones(
            exitosos=exitosos,
            errores=errores,
            inicio=inicio,
            fin=fin,
            total_pendientes=total_pendientes_inicial,
        )
        logger.info(f"Reporte PDF (REPOSICIONES) actualizado: {pdf_path}")
    except Exception as e:
        logger.error(f"No se pudo actualizar el reporte PDF: {e}", exc_info=True)

    logger.info("Fin REPOSICIONES")
    logger.info("=" * 60)

    if errores:
        sys.exit(1)


if __name__ == "__main__":
    main()
