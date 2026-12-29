"""
main_extracciones.py — Arbolado Extracciones

Lee la solapa EXTRACCIONES del Drive, filtra las filas elegibles del mes en
curso, y por cada una: crea la orden ARRE en SAP (IW22 con aviso / IW31 sin
aviso, con paso nuevo de Criticidad), crea el ARME asociado en IW36 con sufijo
' EXT' en el título, y actualiza el Drive (cols C, D, E).

Uso:
    py main_extracciones.py --dry-run         # lee y reporta sin tocar SAP/Drive
    py main_extracciones.py --fila 332        # procesa solo esa fila
    py main_extracciones.py                   # corrida completa
"""

import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path

from extracciones_drive import (
    leer_filas_pendientes, escribir_resultado, FilaExtracciones,
    get_sheet_instance, verificar_estructura,
)
import _estructura
from sap_extracciones import get_session, crear_orden_arre, crear_arme, ultimo_error
from report_extracciones_pdf import registrar_corrida


SKIP_FILE = Path("skip_extracciones.txt")


def _cargar_skip() -> set[str]:
    """Lee skip_extracciones.txt y devuelve el set de entradas a saltear.

    Cada línea puede ser un número de aviso (camino IW22) o `row:N` para una
    fila puntual (camino IW31 sin aviso). Soporta comentarios con `#`.
    """
    if not SKIP_FILE.exists():
        return set()
    items = set()
    for linea in SKIP_FILE.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#"):
            continue
        items.add(linea)
    return items


def _es_salteada(fila: FilaExtracciones, skip: set[str]) -> bool:
    return f"row:{fila.row_index}" in skip or (bool(fila.aviso) and fila.aviso in skip)


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s | %(message)s",
        datefmt="%H:%M:%S",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler("extracciones.log", encoding="utf-8"),
        ],
    )


def _ident(fila: FilaExtracciones) -> str:
    """Cómo se nombra un caso en lo que lee una persona.

    Nunca sólo el nº de fila: para cuando Guido abre el informe esa fila ya es
    otra. Va la dirección + el aviso, y el nº de fila como ayuda.
    """
    partes = [p for p in (fila.direccion.strip(),
                          f"aviso {fila.aviso}" if fila.aviso else "") if p]
    detalle = ", ".join(partes) if partes else "sin dirección ni aviso"
    return f"Fila {fila.row_index} ({detalle})"


def procesar_fila(session, fila: FilaExtracciones, guardar_sap: bool, dry_run_drive: bool) -> dict:
    log = logging.getLogger("extracciones.main")
    out = {
        "row": fila.row_index,
        "aviso": fila.aviso,
        "direccion": fila.direccion,
        "clave_modelo": fila.clave_modelo,
        "criticidad": fila.criticidad,
        "arre": "",
        "arme": "",
        "error": "",
        "saltada": False,
    }

    # 1) ARRE
    arre = crear_orden_arre(session, fila, guardar=guardar_sap)
    if arre == "(saltada)":
        # Q29: el aviso ya tiene orden o está cerrado/cancelado en SAP. No es
        # error ni éxito: no se toca el Drive y no cuenta como fallo en el
        # resumen ni dispara la ALERTA del .bat.
        out["saltada"] = True
        log.info(f"[fila {fila.row_index}] Salteada (aviso {fila.aviso} ya tiene orden o está cerrado).")
        return out
    if not arre or arre == "(no-guardada)":
        if arre == "(no-guardada)":
            out["arre"] = "(no-guardada)"
            return out
        # El motivo real lo deja sap_extracciones (lo que dijo SAP, cuando lo
        # hay): sin él el historial, el PDF y la ALERTA decían "Creación ARRE
        # falló" a secas, un texto que se clasifica como falla técnica y no llega
        # al PDF de Guido — que es donde tiene que aparecer si la causa es un
        # dato (fila 98, 04/09/2026).
        out["error"] = ultimo_error() or "Creación ARRE falló"
        log.error(f"[fila {fila.row_index}] {out['error']}")
        return out
    out["arre"] = arre

    # Avisos extra de la fila (Guido 21/08/2026). Los que no se pudieron vincular
    # NO son falla del robot: es un dato que alguien tiene que resolver, así que
    # van al informe semanal de Guido, no a la alerta técnica de Telegram.
    out["vinculados"] = list(getattr(crear_orden_arre, "_ultimos_vinculados", []))
    for numero, motivo in getattr(crear_orden_arre, "_ultimos_no_vinculados", []):
        log.warning(
            f"{_ident(fila)}: el aviso {numero} no se pudo vincular a la orden "
            f"{arre} porque {motivo}. Hay que vincularlo a mano en la pestaña "
            f"Objetos, o dejarlo en una fila propia del Drive."
        )
    if out["vinculados"]:
        log.info(
            f"{_ident(fila)}: avisos vinculados a la orden {arre}: "
            f"{', '.join(out['vinculados'])}"
        )

    # Título para el ARME: el que quedó en la cabecera del ARRE recién creado
    # (lo guarda crear_orden_arre como atributo de función).
    titulo_arme = getattr(crear_orden_arre, "_ultimo_titulo", "") or fila.direccion

    # 2) ARME
    arme = crear_arme(session, arre, titulo_arme, guardar=guardar_sap)
    if not arme or arme == "(no-guardada)":
        if arme == "(no-guardada)":
            out["arme"] = "(no-guardada)"
            return out
        out["error"] = f"IW36 falló (ARRE {arre} quedó sin ARME)"
        log.error(out["error"])
        return out
    out["arme"] = arme

    # 3) Drive
    try:
        escribir_resultado(fila, arre, arme, dry_run=dry_run_drive)
    except Exception as e:
        out["error"] = f"Drive falló: {e} (ARRE/ARME creados en SAP pero no anotados)"
        log.error(out["error"])
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Arbolado Extracciones — carga mensual de órdenes SAP")
    parser.add_argument("--dry-run", action="store_true",
                        help="Solo lee el Drive y reporta. No toca SAP ni Drive.")
    parser.add_argument("--fila", type=int, default=None,
                        help="Procesa solo la fila indicada (1-based).")
    parser.add_argument("--no-guardar-sap", action="store_true",
                        help="Corre el flujo SAP pero NO presiona Grabar/Liberar.")
    parser.add_argument("--limit", type=int, default=None,
                        help="Procesa solo las primeras N filas elegibles.")
    parser.add_argument("--no-reporte", action="store_true",
                        help="No genera/actualiza el PDF de reporte del día.")
    args = parser.parse_args()

    setup_logging()
    log = logging.getLogger("extracciones.main")
    log.info(f"=== Extracciones — corrida {datetime.now().isoformat(timespec='seconds')} ===")
    if args.dry_run:
        log.info("Modo DRY-RUN: no se va a tocar Drive ni SAP.")
    if args.no_guardar_sap and not args.dry_run:
        log.warning("Modo --no-guardar-sap: el flujo SAP corre SIN Grabar.")

    filas = leer_filas_pendientes(dry_run=args.dry_run)
    total_elegibles = len(filas)

    # Aplicar skip list (skip_extracciones.txt) — avisos/filas con problemas
    # conocidos en SAP que no se deben procesar en la corrida automática.
    skip = _cargar_skip()
    if skip:
        salteadas = [f for f in filas if _es_salteada(f, skip)]
        filas = [f for f in filas if not _es_salteada(f, skip)]
        if salteadas:
            ids = ", ".join(f"fila {f.row_index} (aviso={f.aviso or '-'})" for f in salteadas)
            log.info(f"Salteando {len(salteadas)} por skip_extracciones.txt: {ids}")

    if args.fila is not None:
        filas = [f for f in filas if f.row_index == args.fila]
        log.info(f"Filtrado por --fila {args.fila}: {len(filas)} fila/s")

    if args.limit is not None:
        filas = filas[:args.limit]
        log.info(f"Limitado a las primeras {args.limit} fila/s")

    if not filas:
        # 0 pendientes: confirmar que no es por columnas movidas en el Excel.
        problemas = verificar_estructura(get_sheet_instance())
        if not _estructura.reportar_estructura(problemas, "EXTRACCIONES", log):
            return 2
        log.info("No hay filas elegibles para procesar. Nada que hacer.")
        return 0

    if args.dry_run:
        log.info(f"DRY-RUN completo: {len(filas)} fila/s habrían sido procesadas.")
        return 0

    inicio = datetime.now()
    session = get_session()
    guardar_sap = not args.no_guardar_sap
    dry_run_drive = args.no_guardar_sap

    resultados = []
    from pausa_entre_casos import entre_casos
    for f in entre_casos(filas):
        session = get_session()  # SAP pudo haberse reabierto en la pausa
        log.info(f"--- Procesando fila {f.row_index}: aviso={f.aviso} clave={f.clave_modelo} ---")
        r = procesar_fila(session, f, guardar_sap=guardar_sap, dry_run_drive=dry_run_drive)
        resultados.append(r)

    fin = datetime.now()

    log.info("=== Resumen ===")
    exitosos = [r for r in resultados if r["arre"] and r["arme"] and not r["error"]
                and r["arre"] != "(no-guardada)" and r["arme"] != "(no-guardada)"]
    saltadas = [r for r in resultados if r.get("saltada")]
    # Errores = todo lo que no es éxito NI salteada. Las salteadas (Q29: aviso ya
    # con orden o cerrado en SAP) son resultado esperado → no van a la ALERTA.
    errores = [r for r in resultados if r not in exitosos and not r.get("saltada")]
    log.info(f"OK: {len(exitosos)}/{len(resultados)} | salteadas: {len(saltadas)} | errores: {len(errores)}")
    for r in resultados:
        if r.get("saltada"):
            estado = "SALTADA"
        elif r in exitosos:
            estado = "OK"
        else:
            estado = "FALLO"
        log.info(f"  [{estado}] fila {r['row']} (aviso={r['aviso']!r}): "
                 f"ARRE={r['arre']!r} ARME={r['arme']!r}"
                 f"{(' err=' + r['error']) if r['error'] else ''}")

    if not args.no_reporte and guardar_sap:
        try:
            ruta_pdf = registrar_corrida(
                exitosos=exitosos, errores=errores,
                inicio=inicio, fin=fin, total_elegibles=total_elegibles,
            )
            log.info(f"Reporte del día actualizado: {ruta_pdf}")
        except Exception as e:
            log.warning(f"No se pudo generar el reporte PDF: {e}")

    # Solo fallamos (rc=1 → ALERTA en el Escritorio) si hubo errores reales.
    return 0 if not errores else 1


if __name__ == "__main__":
    sys.exit(main())
