"""
=============================================================================
FLUJO CARGA DE ÓRDENES DE PODA LINEAL — NO MEZCLAR CON LA ACEPTACIÓN
=============================================================================

Crea en SAP las órdenes del relevamiento de poda lineal (solapa PODA): una por
bloque (calle + cuadra), ARRE por IW31 + ARME LIBERADO Y SIN ACEPTAR por IW36,
y deja la cuadra en OPER para que la empresa tenga la orden antes de podar.
Alexis, 22/12/2026. Reglas: `carga_poda_lineal_client.py`; SAP:
`sap_poda_lineal.py` (`crear_arre` es el mismo de la aceptación: "el paso a paso
es exactamente lo mismo"; el ARME va con `aceptar=False`).

La aceptación (cuando la cuadra ya tiene mes de liquidación) es OTRO flujo:
`main_poda_lineal.py` ("Aceptación de órdenes de poda lineal").

Uso:
    py main_carga_poda_lineal.py --dry-run                   # lista, no toca nada
    py main_carga_poda_lineal.py --dry-run --disparador X    # prueba otra marca
    py main_carga_poda_lineal.py --no-guardar-sap            # arma la 1ª en IW31 sin grabar
    py main_carga_poda_lineal.py --fila 882                  # sólo el bloque de esa fila
    py main_carga_poda_lineal.py --fila 882 --primera-real   # la 1ª real, con el OK de Jonathan

Por orden:
    1. memoria anti-duplicado: si la cuadra ya está registrada, NO se crea otra
    2. IW31 -> ARRE, se registra en la memoria y se relee en IW33
    3. col ARRE del Drive (desde acá las filas dejan de estar pendientes)
    4. IW36 -> ARME en EJEC, liberado; se relee en IW33
    5. col ARME y Estado SAP = OPER
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime
from pathlib import Path

import _estructura
from carga_poda_lineal_client import (
    OrdenCarga, leer_ordenes_carga, get_sheet, escribir, ESTADO_CARGADA, DISPARADOR,
)
from poda_lineal_client import resolver_columnas, _fila_de, FILA_HEADER, FILA_PRIMER_DATO

LOG_FILE = "carga_poda_lineal.log"
SKIP_FILE = Path("skip_carga_poda_lineal.txt")
REGISTRO = Path("carga_poda_lineal_ordenes.json")
FLUJO = "CARGA PODA LINEAL"

# False = lista lo que cargaría y no toca SAP ni el Drive. Se prende con el OK
# explícito de Jonathan para la primera orden real; una corrida a mano de UN bloque
# (`--fila N --primera-real`) sirve para esa primera.
CARGA_HABILITADA = False

logger = logging.getLogger(__name__)


def configurar_logging() -> None:
    fmt = "%(asctime)s [%(levelname)s] %(message)s"
    logging.basicConfig(level=logging.INFO, format=fmt, handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ])


def _cargar_skip() -> set[str]:
    """`row:882` (cualquier fila del bloque) o el título base ('bullrich 20').
    Acepta comentarios con #."""
    if not SKIP_FILE.exists():
        return set()
    items = set()
    for linea in SKIP_FILE.read_text(encoding="utf-8").splitlines():
        linea = linea.split("#", 1)[0].strip()
        if linea:
            items.add(linea.lower())
    return items


def _salteada(orden: OrdenCarga, skip: set[str]) -> bool:
    return (orden.titulo_base().lower() in skip
            or any(f"row:{f.row_index}" in skip for f in orden.filas))


def _leer_registro() -> dict:
    if not REGISTRO.exists():
        return {}
    return json.loads(REGISTRO.read_text(encoding="utf-8"))


def _guardar_registro(reg: dict) -> None:
    tmp = REGISTRO.with_suffix(".tmp")
    tmp.write_text(json.dumps(reg, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(REGISTRO)


def _describir(orden: OrdenCarga) -> str:
    filas = [f.row_index for f in orden.filas]
    return (f"[{orden.periodo()[2]}] {orden.titulo_base()} — {len(orden.filas)} árboles "
            f"(filas {filas[0]}–{filas[-1]}): {len(orden.operaciones())} operaciones")


def _resultado(orden: OrdenCarga, arre: str, arme: str, **extra) -> dict:
    return {"filas": [f.row_index for f in orden.filas], "direccion": orden.titulo_base(),
            "arboles": len(orden.filas), "posiciones": len(orden.operaciones()),
            "arre": arre, "arme": arme, **extra}


class OrdenTrabada(Exception):
    """La orden no se puede cargar sin que alguien mire SAP. Se frena antes de
    tocar SAP, así que las órdenes siguientes pueden seguir."""


def incierta_de_la_cuadra(orden: OrdenCarga, registro: dict) -> dict | None:
    """Una ARRE incierta de la misma cuadra en OTRO mes (corte grabando el 31 y
    reintento el 1º): la clave del registro cambió, pero la orden puede existir."""
    prefijo = orden.clave_cuadra() + " :: "
    for clave, dato in registro.items():
        if clave.startswith(prefijo) and clave != orden.clave_registro() and not dato.get("arre"):
            return dato
    return None


def _retomar(orden: OrdenCarga, sheet, registro: dict, clave: str) -> dict:
    """La cuadra ya está en la memoria pero el Drive no la muestra. Nunca se crea
    otra ARRE (mismo criterio que la aceptación de poda lineal)."""
    import sap_poda_lineal as sap
    previo = registro[clave]
    arre, arme = previo.get("arre", ""), previo.get("arme", "")
    if not arre:
        raise OrdenTrabada(
            f"{orden.ident()}: según la memoria del flujo la corrida del {previo.get('fecha')} "
            f"se cortó grabando la ARRE ({previo.get('estado', 'sin detalle')}) y puede haber "
            f"quedado creada. NO se crea otra: buscarla en SAP (IW39, título "
            f"'{orden.titulo_base()}{sap.SUFIJO_TITULO}'); si existe, anotarla en la col ARRE, "
            f"y si no, borrar la cuadra de {REGISTRO.name} para que se cargue.")
    problemas = sap.verificar_arre(arre, orden)
    if problemas:
        raise OrdenTrabada(f"{orden.ident()}: la memoria del flujo dice ARRE {arre} pero al "
                           f"releerla {'; '.join(problemas)}. NO se crea otra: revisar a mano.")
    if not arme:
        if escribir(sheet, orden, arre, None, None):
            raise OrdenTrabada(f"{orden.ident()}: ARRE {arre} verificada pero no se pudo "
                               f"anotar en el Drive")
        logger.info(f"{orden.ident()}: retomo la ARRE {arre} de la memoria del flujo")
        return _crear_y_anotar_arme(orden, sheet, registro, clave, arre,
                                    previo.get("titulo") or f"{orden.titulo_base()}{sap.SUFIJO_TITULO}")
    problemas = sap.verificar_arme(arme, orden, aceptado=False)
    if problemas:
        raise OrdenTrabada(f"{orden.ident()}: la memoria del flujo dice ARME {arme} pero "
                           f"{'; '.join(problemas)}. NO se crea otro: revisar a mano.")
    fallidas = escribir(sheet, orden, arre, arme, ESTADO_CARGADA)
    if fallidas:
        raise OrdenTrabada(f"{orden.ident()}: orden {arre} / ARME {arme} OK en SAP pero no se "
                           f"pudo anotar en el Drive ({', '.join(fallidas)})")
    return _resultado(orden, arre, arme, reanotada=True)


def procesar_orden(orden: OrdenCarga, sheet, registro: dict) -> dict:
    """Carga una orden. Devuelve un dict de resultado; levanta si hay que frenar."""
    import sap_poda_lineal as sap

    clave = orden.clave_registro()
    if clave in registro:
        return _retomar(orden, sheet, registro, clave)
    otra = incierta_de_la_cuadra(orden, registro)
    if otra is not None:
        raise OrdenTrabada(
            f"{orden.ident()}: la corrida del {otra.get('fecha')} se cortó grabando la ARRE de "
            f"esta cuadra y puede haber quedado creada. NO se crea otra: buscarla en SAP (IW39) "
            f"y anotarla, o borrarla de {REGISTRO.name}.")

    # La marca va ANTES de IW31: si la corrida se corta grabando, la siguiente no
    # crea otra ARRE (sin aviso, nada en SAP lo frenaría).
    registro[clave] = {"arre": "", "arme": "", "fecha": datetime.now().isoformat(timespec="seconds"),
                       "filas": [f.row_index for f in orden.filas], "estado": "grabando la ARRE"}
    _guardar_registro(registro)
    try:
        arre, titulo = sap.crear_arre(orden)
    except sap.OrdenNoCreada:
        registro.pop(clave, None)
        _guardar_registro(registro)
        raise
    except Exception as e:
        registro[clave]["estado"] = f"ARRE incierta: {str(e)[:200]}"
        _guardar_registro(registro)
        raise
    registro[clave].update({"arre": arre, "titulo": titulo, "estado": ""})
    _guardar_registro(registro)

    problemas = sap.verificar_arre(arre, orden)
    fallidas = escribir(sheet, orden, arre, None, None)
    if fallidas:
        raise RuntimeError(f"{orden.ident()}: ARRE {arre} creada pero no se pudo anotar en "
                           f"el Drive ({', '.join(fallidas)}) — anotarla a mano en la col ARRE")
    if problemas:
        raise RuntimeError(f"{orden.ident()}: la ARRE {arre} no quedó como se cargó: "
                           f"{'; '.join(problemas)}. No se crea el ARME — revisar a mano")
    return _crear_y_anotar_arme(orden, sheet, registro, clave, arre, titulo)


def _crear_y_anotar_arme(orden: OrdenCarga, sheet, registro: dict, clave: str,
                         arre: str, titulo: str) -> dict:
    """IW36 -> ARME en EJEC y liberado, verificado, y cols ARME + Estado SAP."""
    import sap_poda_lineal as sap
    registro[clave]["estado"] = "grabando el ARME"
    _guardar_registro(registro)
    try:
        arme = sap.crear_arme(arre, titulo, orden.periodo()[2], aceptar=False)
    except Exception as e:
        registro[clave]["estado"] = f"ARME incierto: {str(e)[:200]}"
        _guardar_registro(registro)
        raise
    if not arme:
        registro[clave]["estado"] = "ARME no creado (IW36 no devolvió número)"
        _guardar_registro(registro)
        raise RuntimeError(f"{orden.ident()}: ARRE {arre} creada y anotada, pero el ARME no "
                           f"se creó — crearlo a mano (IW36) y anotarlo en la col ARME")
    registro[clave].update({"arme": arme, "estado": ""})
    _guardar_registro(registro)

    problemas = sap.verificar_arme(arme, orden, aceptado=False)
    if problemas:
        escribir(sheet, orden, arre, arme, None)
        raise RuntimeError(f"{orden.ident()}: ARME {arme} creado pero {'; '.join(problemas)} "
                           f"— se anotó la orden sin marcar {ESTADO_CARGADA}; revisar a mano")
    fallidas = escribir(sheet, orden, arre, arme, ESTADO_CARGADA)
    if fallidas:
        raise RuntimeError(f"{orden.ident()}: orden {arre} / ARME {arme} OK en SAP pero no se "
                           f"pudo anotar en el Drive ({', '.join(fallidas)})")
    return _resultado(orden, arre, arme)


def ordenes_sin_arme(registro: dict, all_rows: list[list[str]]) -> list[str]:
    """ARRE anotada en el Drive y sin ARME: las filas ya no son candidatas y nada
    las vuelve a mirar, así que se recuerdan en cada corrida (ERROR -> Telegram).
    Si alguien completó el ARME en el Drive, se toma de ahí."""
    cols = resolver_columnas(all_rows[FILA_HEADER - 1])
    filas = [_fila_de(r, i + 1, cols) for i, r in enumerate(all_rows) if i + 1 >= FILA_PRIMER_DATO]
    mensajes = []
    for dato in registro.values():
        arre = dato.get("arre", "")
        if not arre or dato.get("arme"):
            continue
        de_arre = [f for f in filas if f.arre == arre]
        if not de_arre:
            continue                     # la cuadra sigue candidata: la retoma `_retomar`
        arme_drive = next((f.arme for f in de_arre if f.arme), "")
        if arme_drive:
            dato.update({"arme": arme_drive, "estado": "ARME tomado del Drive"})
            continue
        mensajes.append(
            f"{de_arre[0].ident()}: la orden {arre} quedó sin ARME desde el "
            f"{dato.get('fecha', '?')[:10]} ({dato.get('estado') or 'sin detalle'}) — crearlo a "
            f"mano (IW36, ARC, sólo EJEC, liberado) y anotarlo en la col ARME con Estado SAP "
            f"OPER. Antes, confirmar en SAP que no se haya grabado")
    return mensajes


def _guardar_historial(inicio: datetime, ok: list, errores: list) -> None:
    ruta = Path("..") / "reportes" / f"carga_poda_lineal_historial_{inicio:%Y-%m-%d}.json"
    datos = []
    if ruta.exists():
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    datos.append({"inicio": inicio.isoformat(timespec="seconds"),
                  "fin": datetime.now().isoformat(timespec="seconds"),
                  "exitosos": ok, "errores": errores})
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> int:
    p = argparse.ArgumentParser(description="Carga de órdenes de poda lineal")
    p.add_argument("--dry-run", action="store_true", help="lista las órdenes; no toca SAP ni Drive")
    p.add_argument("--no-guardar-sap", action="store_true",
                   help="arma la primera orden en IW31 y sale SIN grabar (calibración)")
    p.add_argument("--limit", type=int, default=None, help="máximo de órdenes a crear")
    p.add_argument("--fila", type=int, default=None, help="sólo el bloque que contiene esa fila")
    p.add_argument("--seguir-en-error", action="store_true", help="no cortar al primer error")
    p.add_argument("--disparador", default=None,
                   help="Estado SAP que dispara la carga, para probar mientras no esté definido "
                        "(sólo con --dry-run o --no-guardar-sap)")
    p.add_argument("--primera-real", action="store_true",
                   help="con --fila: carga ese bloque aunque CARGA_HABILITADA sea False "
                        "(la primera orden real, con el OK de Jonathan)")
    args = p.parse_args()
    if args.primera_real and args.fila is None:
        p.error("--primera-real va siempre con --fila")

    configurar_logging()
    inicio = datetime.now()
    modo = " (DRY-RUN)" if args.dry_run else " (SIN GRABAR)" if args.no_guardar_sap else ""
    logger.info("=" * 60)
    logger.info(f"{FLUJO} — inicio {inicio:%Y-%m-%d %H:%M:%S}{modo}")

    disparador = DISPARADOR
    if args.disparador:
        if not (args.dry_run or args.no_guardar_sap):
            logger.error(f"{FLUJO}: --disparador sólo se usa para probar (--dry-run o "
                         f"--no-guardar-sap); el de producción es DISPARADOR")
            return 1
        disparador = args.disparador.strip().upper()

    try:
        ordenes, avisos, problemas = leer_ordenes_carga(disparador)
    except Exception as e:
        logger.error(f"{FLUJO}: error leyendo el Drive: {e}", exc_info=True)
        return 1
    if problemas:
        _estructura.reportar_estructura(problemas, FLUJO, logger)
        return 2
    if not disparador:
        logger.info(f"{FLUJO}: sin disparador definido — no se carga nada")
        logger.info(f"{FLUJO}: fin")
        return 0

    for a in avisos:
        logger.warning(a)

    registro = _leer_registro()
    if any(d.get("arre") and not d.get("arme") for d in registro.values()):
        try:
            for m in ordenes_sin_arme(registro, get_sheet().get_all_values()):
                logger.error(m)
            if not args.dry_run:
                _guardar_registro(registro)
        except Exception as e:
            logger.error(f"{FLUJO}: no pude leer el Drive para revisar las órdenes sin ARME: {e}")

    skip = _cargar_skip()
    for o in [o for o in ordenes if _salteada(o, skip)]:
        logger.info(f"{o.ident()}: salteada por {SKIP_FILE}")
    ordenes = [o for o in ordenes if not _salteada(o, skip)]
    if args.fila is not None:
        ordenes = [o for o in ordenes if any(f.row_index == args.fila for f in o.filas)]
    if args.limit:
        ordenes = ordenes[:args.limit]

    logger.info(f"{FLUJO}: {len(ordenes)} orden(es) a crear "
                f"({sum(len(o.filas) for o in ordenes)} árboles)")
    for o in ordenes:
        logger.info(f"  {_describir(o)}")

    if args.dry_run or not ordenes:
        if not ordenes and not avisos:
            logger.info(f"{FLUJO}: 0 pendientes confirmado (headers verificados por nombre)")
        logger.info(f"{FLUJO}: fin{' (dry-run, no se tocó nada)' if args.dry_run else ''}")
        return 0

    if args.no_guardar_sap:
        import sap_poda_lineal as sap
        o = ordenes[0]
        logger.info(f"--- SIN GRABAR: {_describir(o)}")
        _, titulo = sap.crear_arre(o, guardar=False)
        logger.info(f"{FLUJO}: armada sin grabar ('{titulo}') — no se creó nada")
        return 0

    if not (CARGA_HABILITADA or args.primera_real):
        logger.info(f"{FLUJO}: la carga real todavía no está habilitada (CARGA_HABILITADA) — "
                    f"{len(ordenes)} orden(es) esperan el OK de Jonathan, no se tocó nada")
        logger.info(f"{FLUJO}: fin")
        return 0

    sheet = get_sheet()
    ok, errores = [], []
    from pausa_entre_casos import entre_casos
    for o in entre_casos(ordenes):
        logger.info(f"--- {_describir(o)}")
        try:
            r = procesar_orden(o, sheet, registro)
            ok.append(r)
            logger.info(f"{o.ident()}: OK — orden {r['arre']} / ARME {r['arme']} en {ESTADO_CARGADA}")
        except OrdenTrabada as e:
            logger.error(str(e))
            errores.append({"filas": [f.row_index for f in o.filas],
                            "direccion": o.titulo_base(), "error": str(e)})
            continue
        except Exception as e:
            msg = str(e) if str(e).startswith(o.ident()) else f"{o.ident()}: falla al cargar en SAP — {e}"
            logger.error(msg, exc_info=True)
            errores.append({"filas": [f.row_index for f in o.filas],
                            "direccion": o.titulo_base(), "error": msg})
            if not args.seguir_en_error:
                logger.error(f"{FLUJO}: se corta la corrida en el primer error")
                break

    try:
        from sap_client import _get_session, _reset_a_menu_principal
        _reset_a_menu_principal(_get_session())
    except Exception:
        pass
    _guardar_historial(inicio, ok, errores)
    logger.info(f"Resumen {FLUJO}: {len(ok)}/{len(ordenes)} órdenes OK, {len(errores)} con error")
    return 0 if not errores else 3


if __name__ == "__main__":
    sys.exit(main())
