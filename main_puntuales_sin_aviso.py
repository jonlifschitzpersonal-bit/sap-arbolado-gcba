"""
=============================================================================
FLUJO PUNTUALES SIN AVISO (fenómeno del Niño) — NO MEZCLAR CON PUNTUALES
=============================================================================

Crea en SAP las órdenes de la solapa PUNTUALES que no tienen aviso y tienen el
mes de liquidación (col T) en curso o el anterior: ARRE por IW31 + ARME aceptado
por IW36. La orden lleva el mes de la fila (Jonathan, 04/12/2026).
Reglas y valores: `puntuales_sin_aviso_client.py` y `sap_puntuales_sin_aviso.py`.

Uso:
    py main_puntuales_sin_aviso.py --dry-run         # lista los grupos, no toca nada
    py main_puntuales_sin_aviso.py --limit 1         # carga sólo el primer grupo
    py main_puntuales_sin_aviso.py --fila 297        # sólo el grupo que abre esa fila
    py main_puntuales_sin_aviso.py --mes noviembre   # otro mes de liquidación

Por grupo (una orden):
    1. memoria anti-duplicado: si el grupo ya tiene orden registrada, NO se crea otra
    2. IW31 -> ARRE, se registra en la memoria y se relee en IW33
    3. col C del Drive = ARRE (desde acá la fila deja de estar pendiente)
    4. IW36 -> ARME aceptado, se relee en IW33 (status ACEP)
    5. col D = ARME, col E = REOK

Corta al primer error (salvo --seguir-en-error): es un flujo nuevo, y una orden
de más se liquida y se paga.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime
from pathlib import Path

import _estructura
from puntuales_sin_aviso_client import (
    GrupoSinAviso, leer_grupos, get_sheet, escribir, ESTADO_FINAL,
)

LOG_FILE = "puntuales_sin_aviso.log"
SKIP_FILE = Path("skip_puntuales_sin_aviso.txt")
REGISTRO = Path("puntuales_sin_aviso_ordenes.json")
FLUJO = "PUNTUALES SIN AVISO"

logger = logging.getLogger(__name__)


def configurar_logging() -> None:
    fmt = "%(asctime)s [%(levelname)s] %(message)s"
    logging.basicConfig(level=logging.INFO, format=fmt, handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ])


def _cargar_skip() -> set[str]:
    """Filas a saltear: `row:297` o la dirección tal cual. Acepta comentarios con #."""
    if not SKIP_FILE.exists():
        return set()
    items = set()
    for linea in SKIP_FILE.read_text(encoding="utf-8").splitlines():
        linea = linea.split("#", 1)[0].strip()
        if linea:
            items.add(linea.lower())
    return items


def _salteado(grupo: GrupoSinAviso, skip: set[str]) -> bool:
    p = grupo.principal
    return f"row:{p.row_index}" in skip or p.direccion.lower() in skip


def _leer_registro() -> dict:
    if not REGISTRO.exists():
        return {}
    return json.loads(REGISTRO.read_text(encoding="utf-8"))


def _guardar_registro(reg: dict) -> None:
    tmp = REGISTRO.with_suffix(".tmp")
    tmp.write_text(json.dumps(reg, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(REGISTRO)


def _describir(grupo: GrupoSinAviso) -> str:
    return (f"[{grupo.principal.mes}] "
            + " + ".join(f"fila {f.row_index} {f.direccion} [{f.condicion_raw}]"
                         for f in grupo.filas))


def procesar_grupo(grupo: GrupoSinAviso, sheet, registro: dict) -> dict:
    """Carga un grupo. Devuelve un dict de resultado; levanta si hay que frenar."""
    import sap_puntuales_sin_aviso as sap

    clave = grupo.clave_registro()
    if clave in registro:
        previo = registro[clave]
        raise RuntimeError(
            f"{grupo.ident()}: según la memoria del flujo este grupo ya tiene la orden "
            f"{previo.get('arre')} (creada {previo.get('fecha')}), pero el Drive no la "
            f"muestra. NO se crea otra: anotar la orden a mano en la col C.")

    aviso = grupo.como_aviso()
    periodo = grupo.periodo()            # el mes de la fila, no el de hoy
    arre, titulo = sap.crear_arre(aviso, grupo.principal.direccion, periodo)
    registro[clave] = {"arre": arre, "arme": "", "fecha": datetime.now().isoformat(timespec="seconds"),
                       "filas": [f.row_index for f in grupo.filas]}
    _guardar_registro(registro)

    problemas = sap.verificar_arre(arre, aviso)
    fallidas = escribir(sheet, grupo, arre, None, None)
    if fallidas:
        raise RuntimeError(f"{grupo.ident()}: ARRE {arre} creada pero no se pudo anotar en "
                           f"el Drive ({', '.join(fallidas)}) — anotarla a mano en la col C")
    if problemas:
        raise RuntimeError(f"{grupo.ident()}: la ARRE {arre} no quedó como se cargó: "
                           f"{'; '.join(problemas)}. No se crea el ARME — revisar a mano")

    arme = sap.crear_arme_aceptado(arre, titulo, periodo[2])
    if not arme:
        raise RuntimeError(f"{grupo.ident()}: ARRE {arre} creada y anotada, pero el ARME no "
                           f"se creó — crearlo a mano (IW36) y anotarlo en la col D")
    registro[clave]["arme"] = arme
    _guardar_registro(registro)

    problemas = sap.verificar_arme(arme)
    if problemas:
        escribir(sheet, grupo, arre, arme, None)
        raise RuntimeError(f"{grupo.ident()}: ARME {arme} creado pero {'; '.join(problemas)} "
                           f"— se anotó la orden sin marcar {ESTADO_FINAL}; revisar a mano")

    fallidas = escribir(sheet, grupo, arre, arme, ESTADO_FINAL)
    if fallidas:
        raise RuntimeError(f"{grupo.ident()}: orden {arre} / ARME {arme} OK en SAP pero no se "
                           f"pudo anotar en el Drive ({', '.join(fallidas)})")
    return {"filas": [f.row_index for f in grupo.filas], "direccion": grupo.principal.direccion,
            "arre": arre, "arme": arme}


def _guardar_historial(inicio: datetime, ok: list, errores: list) -> None:
    ruta = Path("..") / "reportes" / f"puntuales_sin_aviso_historial_{inicio:%Y-%m-%d}.json"
    datos = []
    if ruta.exists():
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    datos.append({"inicio": inicio.isoformat(timespec="seconds"),
                  "fin": datetime.now().isoformat(timespec="seconds"),
                  "exitosos": ok, "errores": errores})
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> int:
    p = argparse.ArgumentParser(description="Puntuales sin aviso (fenómeno del Niño)")
    p.add_argument("--dry-run", action="store_true", help="lista los grupos; no toca SAP ni Drive")
    p.add_argument("--limit", type=int, default=None, help="máximo de órdenes a crear")
    p.add_argument("--fila", type=int, default=None, help="sólo el grupo que abre esa fila")
    p.add_argument("--mes", type=str, default=None,
                   help="sólo ese mes de liquidación (default: el anterior y el actual)")
    p.add_argument("--seguir-en-error", action="store_true", help="no cortar al primer error")
    args = p.parse_args()

    configurar_logging()
    inicio = datetime.now()
    logger.info("=" * 60)
    logger.info(f"{FLUJO} — inicio {inicio:%Y-%m-%d %H:%M:%S}{' (DRY-RUN)' if args.dry_run else ''}")

    try:
        grupos, avisos, problemas = leer_grupos(args.mes)
    except Exception as e:
        logger.error(f"{FLUJO}: error leyendo el Drive: {e}", exc_info=True)
        return 1
    if problemas:
        _estructura.reportar_estructura(problemas, FLUJO, logger)
        return 2

    for a in avisos:
        logger.warning(a)

    skip = _cargar_skip()
    salteados = [g for g in grupos if _salteado(g, skip)]
    grupos = [g for g in grupos if not _salteado(g, skip)]
    for g in salteados:
        logger.info(f"{g.ident()}: salteado por {SKIP_FILE}")
    if args.fila is not None:
        grupos = [g for g in grupos if g.principal.row_index == args.fila]
    if args.limit:
        grupos = grupos[:args.limit]

    n_pos = sum(len(g.filas) for g in grupos)
    logger.info(f"{FLUJO}: {len(grupos)} orden(es) a crear ({n_pos} posiciones)")
    for g in grupos:
        logger.info(f"  {_describir(g)}")

    if args.dry_run or not grupos:
        logger.info(f"{FLUJO}: fin{' (dry-run, no se tocó nada)' if args.dry_run else ''}")
        return 0

    sheet = get_sheet()
    registro = _leer_registro()
    ok, errores = [], []
    for g in grupos:
        logger.info(f"--- {_describir(g)}")
        try:
            r = procesar_grupo(g, sheet, registro)
            ok.append(r)
            logger.info(f"{g.ident()}: OK — orden {r['arre']} / ARME {r['arme']} aceptado")
        except Exception as e:
            logger.error(str(e), exc_info=True)
            errores.append({"filas": [f.row_index for f in g.filas],
                            "direccion": g.principal.direccion, "error": str(e)})
            if not args.seguir_en_error:
                logger.error(f"{FLUJO}: se corta la corrida en el primer error")
                break

    try:
        from sap_client import _get_session, _reset_a_menu_principal
        _reset_a_menu_principal(_get_session())
    except Exception:
        pass
    _guardar_historial(inicio, ok, errores)
    logger.info(f"Resumen {FLUJO}: {len(ok)}/{len(grupos)} órdenes OK, {len(errores)} con error")
    return 0 if not errores else 3


if __name__ == "__main__":
    sys.exit(main())
