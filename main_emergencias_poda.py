"""
=============================================================================
FLUJO EMERGENCIAS DE PODA — NO MEZCLAR CON PODA LINEAL NI CON PUNTUALES
=============================================================================

Crea en SAP las órdenes de la solapa EMERGENCIAS PODA: una por fila (un árbol),
cuando la fila tiene el mes de liquidación. ARRE por IW31 + ARME aceptado por
IW36. Reglas y valores: `emergencias_poda_client.py` y `sap_emergencias_poda.py`;
spec en `docs/flujo-emergencias-poda.md`.

Tarea `ArboladoGCBA_EmergenciasPoda_Diaria`, L-V 11:30 (`run_emergencias_poda.bat`).
A mano:
    py main_emergencias_poda.py --dry-run          # lista las filas, no toca nada
    py main_emergencias_poda.py --no-guardar-sap   # arma la 1ª en IW31 y sale SIN grabar
    py main_emergencias_poda.py --limit 1          # carga sólo la primera
    py main_emergencias_poda.py --fila 37          # sólo esa fila

Por fila:
    1. memoria anti-duplicado: si la orden ya está registrada, NO se crea otra
    2. IW31 -> ARRE, se registra en la memoria y se relee en IW33
    3. col ARRE del Drive (desde acá la fila deja de estar pendiente)
    4. IW36 -> ARME aceptado, se relee en IW33 (status ACEP)
    5. col ARME y Estado SAP = REOK

Corta al primer error (salvo --seguir-en-error): una orden de más se liquida y
se paga.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime
from pathlib import Path

import _estructura
from emergencias_poda_client import (
    FilaEmergencia, leer_pendientes, get_sheet, escribir, resolver_columnas,
    _fila_de, ESTADO_FINAL, FILA_HEADER, FILA_PRIMER_DATO,
)

LOG_FILE = "emergencias_poda.log"
SKIP_FILE = Path("skip_emergencias_poda.txt")
REGISTRO = Path("emergencias_poda_ordenes.json")
FLUJO = "EMERGENCIAS DE PODA"

logger = logging.getLogger(__name__)


def configurar_logging() -> None:
    fmt = "%(asctime)s [%(levelname)s] %(message)s"
    logging.basicConfig(level=logging.INFO, format=fmt, handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ])


def _cargar_skip() -> set[str]:
    """Filas a saltear: `row:37` o la dirección tal cual ('Julian Alvarez 1205').
    Acepta comentarios con #."""
    if not SKIP_FILE.exists():
        return set()
    items = set()
    for linea in SKIP_FILE.read_text(encoding="utf-8").splitlines():
        linea = linea.split("#", 1)[0].strip()
        if linea:
            items.add(linea.lower())
    return items


def _salteada(f: FilaEmergencia, skip: set[str]) -> bool:
    return f.direccion().lower() in skip or f"row:{f.row_index}" in skip


def _leer_registro() -> dict:
    if not REGISTRO.exists():
        return {}
    return json.loads(REGISTRO.read_text(encoding="utf-8"))


def _guardar_registro(reg: dict) -> None:
    tmp = REGISTRO.with_suffix(".tmp")
    tmp.write_text(json.dumps(reg, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(REGISTRO)


def _describir(f: FilaEmergencia) -> str:
    return (f"[{f.mes}] {f.titulo_base()} (fila {f.row_index}): {f.operaciones()} — "
            f"especie '{f.especie}', altura '{f.altura}', DAP '{f.dap}'")


class OrdenTrabada(Exception):
    """La fila no se puede cargar sin que alguien mire SAP. NO corta la corrida:
    se frena antes de tocar SAP, así que las filas siguientes pueden seguir."""


def _resultado(f: FilaEmergencia, arre: str, arme: str, **extra) -> dict:
    return {"filas": [f.row_index], "direccion": f.titulo_base(), "arboles": 1,
            "posiciones": 1, "arre": arre, "arme": arme, **extra}


def _retomar(f: FilaEmergencia, sheet, registro: dict, clave: str) -> dict:
    """La orden ya está en la memoria pero el Drive no la muestra. Nunca se crea
    otra ARRE: si la memoria la tiene, se verifica en SAP y se re-anota; si la
    ARRE quedó incierta (corte grabando), se traba hasta que alguien mire."""
    import sap_emergencias_poda as sap
    previo = registro[clave]
    arre, arme = previo.get("arre", ""), previo.get("arme", "")
    if not arre:
        raise OrdenTrabada(
            f"{f.ident()}: según la memoria del flujo la corrida del {previo.get('fecha')} "
            f"se cortó grabando la ARRE ({previo.get('estado', 'sin detalle')}) y puede haber "
            f"quedado creada. NO se crea otra: buscarla en SAP (IW39, título "
            f"'{f.titulo_base()}{sap.SUFIJO_TITULO}'); si existe, anotarla en la col ARRE, "
            f"y si no, borrar la entrada de {REGISTRO.name} para que se cargue.")
    problemas = sap.verificar_arre(arre, f)
    if problemas:
        raise OrdenTrabada(f"{f.ident()}: la memoria del flujo dice ARRE {arre} pero al "
                           f"releerla {'; '.join(problemas)}. NO se crea otra: revisar a mano.")
    if not arme:
        if not escribir(sheet, f, arre, None, None):
            raise OrdenTrabada(f"{f.ident()}: ARRE {arre} verificada pero no se pudo "
                               f"anotar en el Drive")
        logger.info(f"{f.ident()}: retomo la ARRE {arre} de la memoria del flujo")
        return _crear_y_anotar_arme(f, sheet, registro, clave, arre,
                                    previo.get("titulo") or f"{f.titulo_base()}{sap.SUFIJO_TITULO}")
    problemas = sap.verificar_arme(arme, f)
    if problemas:
        raise OrdenTrabada(f"{f.ident()}: la memoria del flujo dice ARME {arme} pero "
                           f"{'; '.join(problemas)}. NO se crea otro: revisar a mano.")
    if not escribir(sheet, f, arre, arme, ESTADO_FINAL):
        raise OrdenTrabada(f"{f.ident()}: orden {arre} / ARME {arme} OK en SAP pero no se "
                           f"pudo anotar en el Drive")
    logger.info(f"{f.ident()}: re-anotada en el Drive desde la memoria del flujo "
                f"(orden {arre} / ARME {arme}, verificadas en SAP)")
    return _resultado(f, arre, arme, reanotada=True)


def procesar_fila(f: FilaEmergencia, sheet, registro: dict) -> dict:
    """Carga una fila. Devuelve un dict de resultado; levanta si hay que frenar."""
    import sap_emergencias_poda as sap

    clave = f.clave_registro()
    if clave in registro:
        return _retomar(f, sheet, registro, clave)

    # La marca va ANTES de IW31: si la corrida se corta grabando, la siguiente
    # encuentra la orden en la memoria y no crea otra ARRE (sin aviso, nada en SAP
    # lo frenaría). Se borra sólo si IW31 no llegó a grabar.
    registro[clave] = {"arre": "", "arme": "", "fecha": datetime.now().isoformat(timespec="seconds"),
                       "filas": [f.row_index], "direccion": f.titulo_base(),
                       "estado": "grabando la ARRE"}
    _guardar_registro(registro)
    try:
        arre, titulo = sap.crear_arre(f)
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

    problemas = sap.verificar_arre(arre, f)
    if not escribir(sheet, f, arre, None, None):
        raise RuntimeError(f"{f.ident()}: ARRE {arre} creada pero no se pudo anotar en "
                           f"el Drive — anotarla a mano en la col ARRE")
    if problemas:
        raise RuntimeError(f"{f.ident()}: la ARRE {arre} no quedó como se cargó: "
                           f"{'; '.join(problemas)}. No se crea el ARME — revisar a mano")
    return _crear_y_anotar_arme(f, sheet, registro, clave, arre, titulo)


def _crear_y_anotar_arme(f: FilaEmergencia, sheet, registro: dict, clave: str,
                         arre: str, titulo: str) -> dict:
    """IW36 -> ARME aceptado, verificado, y cols ARME + Estado SAP."""
    import sap_emergencias_poda as sap
    registro[clave]["estado"] = "grabando el ARME"
    _guardar_registro(registro)
    try:
        arme = sap.crear_arme_aceptado(arre, titulo, f.periodo()[2])
    except Exception as e:
        registro[clave]["estado"] = f"ARME incierto: {str(e)[:200]}"
        _guardar_registro(registro)
        raise
    if not arme:
        registro[clave]["estado"] = "ARME no creado (IW36 no devolvió número)"
        _guardar_registro(registro)
        raise RuntimeError(f"{f.ident()}: ARRE {arre} creada y anotada, pero el ARME no "
                           f"se creó — crearlo a mano (IW36) y anotarlo en la col ARME")
    registro[clave].update({"arme": arme, "estado": ""})
    _guardar_registro(registro)

    problemas = sap.verificar_arme(arme, f)
    if problemas:
        escribir(sheet, f, arre, arme, None)
        raise RuntimeError(f"{f.ident()}: ARME {arme} creado pero {'; '.join(problemas)} "
                           f"— se anotó la orden sin marcar {ESTADO_FINAL}; revisar a mano")
    if not escribir(sheet, f, arre, arme, ESTADO_FINAL):
        raise RuntimeError(f"{f.ident()}: orden {arre} / ARME {arme} OK en SAP pero no se "
                           f"pudo anotar en el Drive")
    return _resultado(f, arre, arme)


def _fila_de_arre(all_rows: list[list[str]], arre: str) -> FilaEmergencia | None:
    cols = resolver_columnas(all_rows[FILA_HEADER - 1])
    for i, r in enumerate(all_rows):
        if i + 1 >= FILA_PRIMER_DATO:
            g = _fila_de(r, i + 1, cols)
            if g.arre == arre:
                return g
    return None


def arres_del_registro_sin_arme(registro: dict) -> set[str]:
    return {d["arre"] for d in registro.values() if d.get("arre") and not d.get("arme")}


# Cuántos números de orden siguientes a la ARRE se miran buscando su ARME (mismo
# criterio que poda lineal y puntuales sin aviso).
ARME_BUSCAR_SIGUIENTES = 40


def buscar_arme_grabado(arre: str, titulo: str, leer) -> tuple[str, int]:
    """(nº del ARME de `arre` si quedó grabado, o "", cuántos números se miraron)."""
    mirados = 0
    for n in range(int(arre) + 1, int(arre) + 1 + ARME_BUSCAR_SIGUIENTES):
        d = leer(str(n))
        mirados += 1
        if d.get("clase") == "ARME" and d.get("titulo", "").strip().upper() == titulo.strip().upper():
            return str(n), mirados
    return "", mirados


def completar_ordenes_sin_arme(registro: dict, sheet, all_rows: list[list[str]]) -> list[str]:
    """Completa sola cada ARRE de la memoria que quedó sin ARME por un corte: busca
    si el ARME se grabó; si no, lo crea; lo verifica y lo anota."""
    import sap_emergencias_poda as sap
    resueltas = []
    for dato in registro.values():
        arre = dato.get("arre", "")
        if not arre or dato.get("arme"):
            continue
        f = _fila_de_arre(all_rows, arre)
        if f is None:
            continue                     # la fila sigue candidata: la retoma `_retomar`
        if f.arme:
            dato.update({"arme": f.arme, "estado": "ARME tomado del Drive"})
            continue
        try:
            d = sap.leer_orden(arre)
            if d.get("aufnr") != arre.lstrip("0") or d.get("clase") != sap.CLASE_ORDEN_ARRE:
                logger.error(f"{f.ident()}: la orden {arre} sin ARME no se pudo releer como "
                             f"ARRE en IW33 — no la completo sola, crearlo a mano")
                continue
            titulo = d.get("titulo") or dato.get("titulo") or ""
            arme, mirados = buscar_arme_grabado(arre, titulo, sap.leer_orden)
            if not arme:
                if sap.leer_orden(arre).get("aufnr") != arre.lstrip("0"):
                    logger.error(f"{f.ident()}: IW33 dejó de responder mientras buscaba el "
                                 f"ARME de {arre} — no lo creo, crearlo a mano si no está")
                    continue
                logger.info(f"{f.ident()}: el ARME de {arre} no se grabó (miré {mirados} "
                            f"números siguientes): lo creo")
                arme = sap.crear_arme_aceptado(arre, titulo, f.periodo()[2])
                if not arme:
                    raise RuntimeError("IW36 no devolvió número")
            problemas = sap.verificar_arme(arme, f)
            if problemas:
                dato.update({"arme": arme, "estado": f"ARME con problemas: {'; '.join(problemas)}"})
                _guardar_registro(registro)
                escribir(sheet, f, arre, arme, None)
                logger.error(f"{f.ident()}: ARME {arme} de la orden {arre}: "
                             f"{'; '.join(problemas)} — se anotó sin marcar {ESTADO_FINAL}; "
                             f"revisar a mano")
                continue
            dato.update({"arme": arme, "estado": "ARME completado solo"})
            _guardar_registro(registro)
            if not escribir(sheet, f, arre, arme, ESTADO_FINAL):
                logger.error(f"{f.ident()}: orden {arre} / ARME {arme} OK en SAP pero no se "
                             f"pudo anotar en el Drive")
                continue
            logger.info(f"{f.ident()}: orden a medias completada — {arre} / ARME {arme} aceptado")
            resueltas.append(arre)
        except Exception as e:
            logger.error(f"{f.ident()}: falla al cargar en SAP — no pude completar el ARME "
                         f"de {arre}: {e}", exc_info=True)
    return resueltas


def _guardar_historial(inicio: datetime, ok: list, errores: list) -> None:
    ruta = Path("..") / "reportes" / f"emergencias_poda_historial_{inicio:%Y-%m-%d}.json"
    datos = []
    if ruta.exists():
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    datos.append({"inicio": inicio.isoformat(timespec="seconds"),
                  "fin": datetime.now().isoformat(timespec="seconds"),
                  "exitosos": ok, "errores": errores})
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> int:
    p = argparse.ArgumentParser(description="Emergencias de poda")
    p.add_argument("--dry-run", action="store_true", help="lista las filas; no toca SAP ni Drive")
    p.add_argument("--no-guardar-sap", action="store_true",
                   help="arma la primera orden en IW31 y sale SIN grabar (calibración)")
    p.add_argument("--limit", type=int, default=None, help="máximo de órdenes a crear")
    p.add_argument("--fila", type=int, default=None, help="sólo esa fila")
    p.add_argument("--seguir-en-error", action="store_true", help="no cortar al primer error")
    args = p.parse_args()

    configurar_logging()
    inicio = datetime.now()
    modo = " (DRY-RUN)" if args.dry_run else " (SIN GRABAR)" if args.no_guardar_sap else ""
    logger.info("=" * 60)
    logger.info(f"{FLUJO} — inicio {inicio:%Y-%m-%d %H:%M:%S}{modo}")

    try:
        filas, avisos, problemas = leer_pendientes()
    except Exception as e:
        logger.error(f"{FLUJO}: error leyendo el Drive: {e}", exc_info=True)
        return 1
    if problemas:
        _estructura.reportar_estructura(problemas, FLUJO, logger)
        return 2

    registro = _leer_registro()
    # Las ARRE que dejó a medias ESTE flujo no son "emergencias a medias" para
    # Guido: las completa `completar_ordenes_sin_arme`.
    propias = arres_del_registro_sin_arme(registro)
    for a in avisos:
        if not any(f"orden {arre} " in a for arre in propias):
            logger.warning(a)

    if not args.no_guardar_sap and propias:
        try:
            hoja = get_sheet()
            todas = hoja.get_all_values()
            if not args.dry_run:
                completar_ordenes_sin_arme(registro, hoja, todas)
                _guardar_registro(registro)
            else:
                logger.info(f"{FLUJO}: (dry-run) ARRE propias sin ARME a completar: {sorted(propias)}")
        except Exception as e:
            logger.error(f"{FLUJO}: no pude revisar las órdenes sin ARME: {e}")

    skip = _cargar_skip()
    for f in [f for f in filas if _salteada(f, skip)]:
        logger.info(f"{f.ident()}: salteada por {SKIP_FILE}")
    filas = [f for f in filas if not _salteada(f, skip)]
    if args.fila is not None:
        filas = [f for f in filas if f.row_index == args.fila]
    if args.limit:
        filas = filas[:args.limit]

    logger.info(f"{FLUJO}: {len(filas)} orden(es) a crear")
    for f in filas:
        logger.info(f"  {_describir(f)}")

    if args.dry_run or not filas:
        if not filas and not avisos:
            logger.info(f"{FLUJO}: 0 pendientes confirmado (headers verificados por nombre)")
        logger.info(f"{FLUJO}: fin{' (dry-run, no se tocó nada)' if args.dry_run else ''}")
        return 0

    if args.no_guardar_sap:
        import sap_emergencias_poda as sap
        f = filas[0]
        logger.info(f"--- SIN GRABAR: {_describir(f)}")
        _, titulo = sap.crear_arre(f, guardar=False)
        logger.info(f"{FLUJO}: armada sin grabar ('{titulo}') — no se creó nada")
        return 0

    sheet = get_sheet()
    ok, errores = [], []
    from pausa_entre_casos import entre_casos
    for f in entre_casos(filas):
        logger.info(f"--- {_describir(f)}")
        try:
            r = procesar_fila(f, sheet, registro)
            ok.append(r)
            logger.info(f"{f.ident()}: OK — orden {r['arre']} / ARME {r['arme']} aceptado")
        except OrdenTrabada as e:
            logger.error(str(e))
            errores.append({"filas": [f.row_index], "direccion": f.titulo_base(), "error": str(e)})
            continue
        except Exception as e:
            msg = str(e) if str(e).startswith(f.ident()) else f"{f.ident()}: falla al cargar en SAP — {e}"
            logger.error(msg, exc_info=True)
            errores.append({"filas": [f.row_index], "direccion": f.titulo_base(), "error": msg})
            if not args.seguir_en_error:
                logger.error(f"{FLUJO}: se corta la corrida en el primer error")
                break

    try:
        from sap_client import _get_session, _reset_a_menu_principal
        _reset_a_menu_principal(_get_session())
    except Exception:
        pass
    _guardar_historial(inicio, ok, errores)
    logger.info(f"Resumen {FLUJO}: {len(ok)}/{len(filas)} órdenes OK, {len(errores)} con error")
    return 0 if not errores else 3


if __name__ == "__main__":
    sys.exit(main())
