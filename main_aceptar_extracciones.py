"""
=============================================================================
FLUJO ACEPTACIÓN DE EXTRACCIONES — NO MEZCLAR CON LA CARGA DE EXTRACCIONES
=============================================================================

Acepta en SAP los ARMEs de la solapa EXTRACCIONES que ya tienen el mes de
liquidación, cargando lo ejecutado. No crea órdenes. Reglas y valores:
`aceptar_extracciones_client.py` y `sap_aceptar_extracciones.py`; spec en
`docs/flujo-aceptar-extracciones.md`.

Tarea `ArboladoGCBA_AceptarExtracciones_Diaria`, L-V 15:45 (`run_aceptar_extracciones.bat`).
A mano:
    py main_aceptar_extracciones.py --dry-run     # lista las filas, no toca nada
    py main_aceptar_extracciones.py --limit 1     # acepta sólo la primera
    py main_aceptar_extracciones.py --fila 19     # sólo esa fila

Por fila: IW32 -> compara la orden con la ejecución -> AR3, cantidades, campo
clasif., TFIN -> ACEP, grabar -> relee en IW33 -> Estado SAP = REOK.
Si el ARME ya estaba en ACEP y coincide con la ejecución, sólo se marca REOK.

Es idempotente: no crea nada, así que si una corrida se corta la siguiente
encuentra el ARME en ACEP y sólo verifica. Corta al primer error del robot
(salvo --seguir-en-error), que sale con exit 3; lo que no coincide con la
ejecución va al informe de Guido, la corrida sigue y NO cambia el exit.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime
from pathlib import Path

import _estructura
from aceptar_extracciones_client import (
    FilaAceptarExtraccion, leer_pendientes, get_sheet, escribir_aceptada,
)

LOG_FILE = "aceptar_extracciones.log"
SKIP_FILE = Path("skip_aceptar_extracciones.txt")
FLUJO = "ACEPTACION DE EXTRACCIONES"

logger = logging.getLogger(__name__)


def configurar_logging() -> None:
    fmt = "%(asctime)s [%(levelname)s] %(message)s"
    logging.basicConfig(level=logging.INFO, format=fmt, handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ])


def _cargar_skip() -> set[str]:
    """`row:19`, el nº de ARME o la dirección tal cual. Acepta comentarios con #."""
    if not SKIP_FILE.exists():
        return set()
    items = set()
    for linea in SKIP_FILE.read_text(encoding="utf-8").splitlines():
        linea = linea.split("#", 1)[0].strip()
        if linea:
            items.add(linea.lower())
    return items


def _salteada(f: FilaAceptarExtraccion, skip: set[str]) -> bool:
    return bool({f"row:{f.row_index}", f.arme.lower(), f.direccion.lower()} & skip)


def _describir(f: FilaAceptarExtraccion) -> str:
    ops = ", ".join(f"{c}={q}" for c, q in f.operaciones) or "sin vereda"
    return f"[{f.mes}] {f.ident()} ARME {f.arme}: {f.clave_ext} + {ops}"


def _guardar_historial(inicio: datetime, ok: list, errores: list, no_aceptadas: list,
                       ya_aceptadas: list) -> None:
    ruta = Path("..") / "reportes" / f"aceptar_extracciones_historial_{inicio:%Y-%m-%d}.json"
    datos = []
    if ruta.exists():
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    datos.append({"inicio": inicio.isoformat(timespec="seconds"),
                  "fin": datetime.now().isoformat(timespec="seconds"),
                  "exitosos": ok, "errores": errores, "no_aceptadas": no_aceptadas,
                  "ya_aceptadas": ya_aceptadas})
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> int:
    p = argparse.ArgumentParser(description="Aceptación de extracciones")
    p.add_argument("--dry-run", action="store_true", help="lista las filas; no toca SAP ni Drive")
    p.add_argument("--limit", type=int, default=None, help="máximo de ARMEs a aceptar")
    p.add_argument("--fila", type=int, default=None, help="sólo esa fila")
    p.add_argument("--seguir-en-error", action="store_true", help="no cortar al primer error")
    args = p.parse_args()

    configurar_logging()
    inicio = datetime.now()
    logger.info("=" * 60)
    logger.info(f"{FLUJO} — inicio {inicio:%Y-%m-%d %H:%M:%S}{' (DRY-RUN)' if args.dry_run else ''}")

    try:
        filas, avisos, problemas = leer_pendientes()
    except Exception as e:
        logger.error(f"{FLUJO}: error leyendo el Drive: {e}", exc_info=True)
        return 1
    if problemas:
        _estructura.reportar_estructura(problemas, FLUJO, logger)
        return 2
    for a in avisos:
        logger.warning(a)

    skip = _cargar_skip()
    for f in [f for f in filas if _salteada(f, skip)]:
        logger.info(f"{f.ident()}: salteada por {SKIP_FILE}")
    filas = [f for f in filas if not _salteada(f, skip)]
    if args.fila is not None:
        filas = [f for f in filas if f.row_index == args.fila]
    if args.limit:
        filas = filas[:args.limit]

    logger.info(f"{FLUJO}: {len(filas)} ARME(s) a aceptar")
    for f in filas:
        logger.info(f"  {_describir(f)}")
    if args.dry_run or not filas:
        if not filas and not avisos:
            logger.info(f"{FLUJO}: 0 pendientes confirmado (headers verificados por nombre)")
        logger.info(f"{FLUJO}: fin{' (dry-run, no se tocó nada)' if args.dry_run else ''}")
        return 0

    import sap_aceptar_extracciones as sap
    sheet = get_sheet()
    ok, errores, no_aceptadas, ya_aceptadas = [], [], [], []
    from pausa_entre_casos import entre_casos
    for f in entre_casos(filas):
        logger.info(f"--- {_describir(f)}")
        res = {"filas": [f.row_index], "direccion": f.direccion, "aviso": f.aviso, "arme": f.arme}
        try:
            resultado = sap.aceptar(f)
            if not escribir_aceptada(sheet, f):
                raise RuntimeError(f"ARME {f.arme} aceptado en SAP pero no se pudo anotar "
                                   f"REOK en el Drive — anotarlo a mano")
            # Un ARME que ya estaba aceptado a mano no es trabajo del robot: no
            # cuenta en `exitosos` (el reporte mensual cuenta órdenes con eso).
            (ya_aceptadas if resultado == "ya_aceptado" else ok).append(res)
            logger.info(f"{f.ident()}: OK — ARME {f.arme} "
                        f"{'ya estaba aceptado' if resultado == 'ya_aceptado' else 'aceptado'}, REOK")
        except sap.NoSeAcepta as e:
            logger.warning(f"{f.ident()}: {e}")          # dato: va al PDF de Guido
            no_aceptadas.append({**res, "motivo": str(e)})
        except Exception as e:
            msg = f"{f.ident()}: falla al aceptar en SAP — {e}"
            logger.error(msg, exc_info=True)
            errores.append({**res, "error": msg})
            if not args.seguir_en_error:
                logger.error(f"{FLUJO}: se corta la corrida en el primer error")
                break

    try:
        from sap_client import _get_session, _reset_a_menu_principal
        _reset_a_menu_principal(_get_session())
    except Exception:
        pass
    _guardar_historial(inicio, ok, errores, no_aceptadas, ya_aceptadas)
    logger.info(f"Resumen {FLUJO}: {len(ok)}/{len(filas)} ARMEs aceptados, {len(ya_aceptadas)} ya lo estaban, "
                f"{len(no_aceptadas)} no coinciden con la ejecución (al PDF), {len(errores)} con error")
    # Lo que no coincide con la ejecución es un dato para Guido, no una falla:
    # no dispara la alerta roja (como los avisos de poda lineal).
    return 0 if not errores else 3


if __name__ == "__main__":
    sys.exit(main())
