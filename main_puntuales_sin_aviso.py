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


class GrupoTrabado(Exception):
    """El grupo no se puede cargar sin que alguien mire SAP. NO corta la corrida:
    se frena antes de tocar SAP, así que los grupos siguientes pueden seguir."""


def _retomar(grupo: GrupoSinAviso, sheet, registro: dict, clave: str) -> dict:
    """El grupo ya está en la memoria pero el Drive no lo muestra (col C vacía).

    Nunca se crea otra ARRE. Si la memoria tiene la orden completa, se verifica
    en SAP releyendo y se re-anota en el Drive: es el caso de una corrida que se
    cortó escribiendo el Drive. Si la ARRE quedó incierta (corte grabando), el
    grupo se traba hasta que alguien verifique en SAP.
    """
    import sap_puntuales_sin_aviso as sap
    previo = registro[clave]
    arre, arme = previo.get("arre", ""), previo.get("arme", "")
    if not arre:
        raise GrupoTrabado(
            f"{grupo.ident()}: según la memoria del flujo la corrida del {previo.get('fecha')} "
            f"se cortó grabando la ARRE ({previo.get('estado', 'sin detalle')}) y puede haber "
            f"quedado creada. NO se crea otra: buscarla en SAP (IW39, título "
            f"'{grupo.principal.direccion} PPU'); si existe, anotarla en la col C, y si no, "
            f"borrar el grupo de {REGISTRO.name} para que se cargue.")
    problemas = sap.verificar_arre(arre, grupo.como_aviso())
    if problemas:
        raise GrupoTrabado(f"{grupo.ident()}: la memoria del flujo dice ARRE {arre} pero al "
                           f"releerla {'; '.join(problemas)}. NO se crea otra: revisar a mano.")
    if not arme:
        # Se cortó antes del ARME (verificación o Drive): no se llegó a abrir IW36,
        # así que seguir es seguro. Se anota la ARRE y continúa el camino normal.
        fallidas = escribir(sheet, grupo, arre, None, None)
        if fallidas:
            raise GrupoTrabado(f"{grupo.ident()}: ARRE {arre} verificada pero no se pudo "
                               f"anotar en el Drive ({', '.join(fallidas)})")
        logger.info(f"{grupo.ident()}: retomo la ARRE {arre} de la memoria del flujo")
        return _crear_y_anotar_arme(grupo, sheet, registro, clave, arre, previo.get("titulo")
                                    or f"{grupo.principal.direccion}{sap.SUFIJO_TITULO}")
    problemas = sap.verificar_arme(arme)
    if problemas:
        raise GrupoTrabado(f"{grupo.ident()}: la memoria del flujo dice ARME {arme} pero "
                           f"{'; '.join(problemas)}. NO se crea otro: revisar a mano.")
    fallidas = escribir(sheet, grupo, arre, arme, ESTADO_FINAL)
    if fallidas:
        raise GrupoTrabado(f"{grupo.ident()}: orden {arre} / ARME {arme} OK en SAP pero no se "
                           f"pudo anotar en el Drive ({', '.join(fallidas)})")
    logger.info(f"{grupo.ident()}: re-anotada en el Drive desde la memoria del flujo "
                f"(orden {arre} / ARME {arme}, verificadas en SAP)")
    return {"filas": [f.row_index for f in grupo.filas], "direccion": grupo.principal.direccion,
            "arre": arre, "arme": arme, "reanotada": True}


def procesar_grupo(grupo: GrupoSinAviso, sheet, registro: dict) -> dict:
    """Carga un grupo. Devuelve un dict de resultado; levanta si hay que frenar."""
    import sap_puntuales_sin_aviso as sap

    clave = grupo.clave_registro()
    if clave in registro:
        return _retomar(grupo, sheet, registro, clave)

    aviso = grupo.como_aviso()
    periodo = grupo.periodo()            # el mes de la fila, no el de hoy
    # La marca va ANTES de IW31: si la corrida se corta grabando, la siguiente
    # encuentra el grupo en la memoria y no crea otra ARRE (sin aviso, nada en SAP
    # lo frenaría). Se borra sólo si IW31 no llegó a grabar.
    registro[clave] = {"arre": "", "arme": "", "fecha": datetime.now().isoformat(timespec="seconds"),
                       "filas": [f.row_index for f in grupo.filas], "estado": "grabando la ARRE"}
    _guardar_registro(registro)
    try:
        arre, titulo = sap.crear_arre(aviso, grupo.principal.direccion, periodo)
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

    problemas = sap.verificar_arre(arre, aviso)
    fallidas = escribir(sheet, grupo, arre, None, None)
    if fallidas:
        raise RuntimeError(f"{grupo.ident()}: ARRE {arre} creada pero no se pudo anotar en "
                           f"el Drive ({', '.join(fallidas)}) — anotarla a mano en la col C")
    if problemas:
        raise RuntimeError(f"{grupo.ident()}: la ARRE {arre} no quedó como se cargó: "
                           f"{'; '.join(problemas)}. No se crea el ARME — revisar a mano")
    return _crear_y_anotar_arme(grupo, sheet, registro, clave, arre, titulo)


def _crear_y_anotar_arme(grupo: GrupoSinAviso, sheet, registro: dict, clave: str,
                         arre: str, titulo: str) -> dict:
    """IW36 -> ARME aceptado, verificado, y col D + col E. La ARRE ya está anotada."""
    import sap_puntuales_sin_aviso as sap
    registro[clave]["estado"] = "grabando el ARME"
    _guardar_registro(registro)
    try:
        arme = sap.crear_arme_aceptado(arre, titulo, grupo.periodo()[2])
    except Exception as e:
        # Puede haber quedado grabado: la ARRE ya está en la col C, así que el grupo
        # no vuelve a ser candidato y `ordenes_sin_arme` lo recuerda en cada corrida.
        registro[clave]["estado"] = f"ARME incierto: {str(e)[:200]}"
        _guardar_registro(registro)
        raise
    if not arme:
        registro[clave]["estado"] = "ARME no creado (IW36 no devolvió número)"
        _guardar_registro(registro)
        raise RuntimeError(f"{grupo.ident()}: ARRE {arre} creada y anotada, pero el ARME no "
                           f"se creó — crearlo a mano (IW36) y anotarlo en la col D")
    registro[clave].update({"arme": arme, "estado": ""})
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


def ordenes_sin_arme(registro: dict, all_rows: list[list[str]]) -> list[str]:
    """Órdenes con ARRE en la col C y sin ARME, para recordarlas en cada corrida.

    Una vez anotada la ARRE el grupo deja de ser candidato, así que si el ARME no
    se grabó (04/12/2026: la VPN se cayó en el Grabar de IW36) nada vuelve a
    mirarlo: avisaba una vez y quedaba a medias en silencio. Si alguien ya lo
    completó a mano en el Drive (col D con número), se toma de ahí y no se avisa.
    Devuelve los mensajes; actualiza `registro` en el lugar.
    """
    from puntuales_sin_aviso_client import COL_A, COL_C, COL_D, ident_caso

    def col(r, i):
        return r[i].strip() if i < len(r) else ""

    mensajes = []
    for clave, dato in registro.items():
        arre = dato.get("arre", "")
        if not arre or dato.get("arme"):
            continue
        filas = [(i + 1, r) for i, r in enumerate(all_rows) if col(r, COL_C) == arre]
        if not filas:
            continue                     # el grupo sigue candidato: lo retoma `_retomar`
        arme_drive = next((col(r, COL_D) for _, r in filas if col(r, COL_D)), "")
        if arme_drive:
            dato.update({"arme": arme_drive, "estado": "ARME tomado del Drive"})
            continue
        fila, r = filas[0]
        mensajes.append(
            f"{ident_caso(fila, col(r, COL_A))}: la orden {arre} quedó sin ARME desde el "
            f"{dato.get('fecha', '?')[:10]} ({dato.get('estado') or 'sin detalle'}) — crearlo a "
            f"mano (IW36) y anotarlo en la col D. Antes, confirmar en SAP que no se haya "
            f"grabado (ver _alertas\\SOLUCIONES_CONOCIDAS.md)")
    return mensajes


# Cuántos números de orden siguientes a la ARRE se miran buscando su ARME. El Grabar
# del ARME ocurre ~1 min después del de la ARRE y en SAP se crean ~1,3 órdenes por
# minuto en todo el GCBA (04/12/2026: ARRE 408403914 13:17, nuestra siguiente
# 408403930 13:27): 40 cubren media hora. Se miran SIEMPRE los 40, aunque haya
# números que no existen: cortar en un hueco de la numeración podría no ver un ARME
# grabado más adelante y crear otro (una orden de más se liquida y se paga).
ARME_BUSCAR_SIGUIENTES = 40


def buscar_arme_grabado(arre: str, titulo: str, leer) -> tuple[str, int]:
    """(nº del ARME de `arre` si quedó grabado, o "", cuántos números se miraron).

    Un ARME nuestro es de clase ARME y tiene EXACTAMENTE el título de la ARRE (IW36
    lo copia). `leer` es `sap_puntuales_sin_aviso.leer_orden`.
    """
    mirados = 0
    for n in range(int(arre) + 1, int(arre) + 1 + ARME_BUSCAR_SIGUIENTES):
        d = leer(str(n))
        mirados += 1
        if d.get("clase") == "ARME" and d.get("titulo", "").strip().upper() == titulo.strip().upper():
            return str(n), mirados
    return "", mirados


def completar_ordenes_sin_arme(registro: dict, sheet, all_rows: list[list[str]]) -> list[str]:
    """Completa sola cada ARRE que quedó sin ARME por un corte. Devuelve las resueltas.

    Pedido de Jonathan (04/12/2026), después de completar a mano la 408403914:
      1. relee la ARRE en IW33 (tiene que ser ARRE y estar);
      2. busca si el ARME quedó grabado (`buscar_arme_grabado`);
      3. si está, lo verifica; si no, lo crea (IW36, aceptado, con el mes de la fila);
      4. anota col D y col E y lo guarda en la memoria.
    Lo que falle queda como estaba: `ordenes_sin_arme` lo sigue avisando.
    """
    import sap_puntuales_sin_aviso as sap
    from puntuales_sin_aviso_client import COL_C, COL_D, _fila_de, periodo_de

    def col(r, i):
        return r[i].strip() if i < len(r) else ""

    resueltas = []
    for clave, dato in registro.items():
        arre = dato.get("arre", "")
        if not arre or dato.get("arme"):
            continue
        filas = [_fila_de(r, i + 1) for i, r in enumerate(all_rows)
                 if col(r, COL_C) == arre and not col(r, COL_D)]
        if not filas:
            continue
        grupo = GrupoSinAviso(filas=filas)
        try:
            d = sap.leer_orden(arre)
            if d.get("aufnr") != arre.lstrip("0") or d.get("clase") != sap.CLASE_ORDEN_ARRE:
                logger.error(f"{grupo.ident()}: la orden {arre} sin ARME no se pudo releer como "
                             f"ARRE en IW33 ({d}) — no la completo sola, crearlo a mano")
                continue
            titulo = d.get("titulo") or dato.get("titulo") or ""
            arme, mirados = buscar_arme_grabado(arre, titulo, sap.leer_orden)
            if arme:
                logger.info(f"{grupo.ident()}: el ARME de {arre} SÍ se había grabado: {arme} "
                            f"(lo encontré mirando {mirados} números)")
            else:
                # "No está" sólo vale si IW33 anduvo durante toda la búsqueda: una
                # lectura fallida también vuelve vacía. Se relee la ARRE al final.
                d2 = sap.leer_orden(arre)
                if d2.get("aufnr") != arre.lstrip("0"):
                    logger.error(f"{grupo.ident()}: IW33 dejó de responder mientras buscaba el "
                                 f"ARME de {arre} — no lo creo, crearlo a mano si no está")
                    continue
                logger.info(f"{grupo.ident()}: el ARME de {arre} no se grabó (miré {mirados} "
                            f"números siguientes): lo creo")
                arme = sap.crear_arme_aceptado(arre, titulo, periodo_de(grupo.principal.mes)[2])
                if not arme:
                    raise RuntimeError("IW36 no devolvió número")
            problemas = sap.verificar_arme(arme)
            if problemas:
                # Igual que el camino normal: se anota sin el estado final y se avisa.
                dato.update({"arme": arme, "estado": f"ARME con problemas: {'; '.join(problemas)}"})
                _guardar_registro(registro)
                escribir(sheet, grupo, arre, arme, None)
                logger.error(f"{grupo.ident()}: ARME {arme} de la orden {arre}: "
                             f"{'; '.join(problemas)} — se anotó la orden sin marcar "
                             f"{ESTADO_FINAL}; revisar a mano")
                continue
            dato.update({"arme": arme, "estado": "ARME completado solo"})
            _guardar_registro(registro)
            fallidas = escribir(sheet, grupo, arre, arme, ESTADO_FINAL)
            if fallidas:
                logger.error(f"{grupo.ident()}: orden {arre} / ARME {arme} OK en SAP pero no se "
                             f"pudo anotar en el Drive ({', '.join(fallidas)})")
                continue
            logger.info(f"{grupo.ident()}: orden a medias completada — {arre} / ARME {arme} aceptado")
            resueltas.append(arre)
        except Exception as e:
            logger.error(f"{grupo.ident()}: falla al cargar en SAP — no pude completar el ARME "
                         f"de {arre}: {e}", exc_info=True)
    return resueltas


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

    registro = _leer_registro()
    if any(d.get("arre") and not d.get("arme") for d in registro.values()):
        try:
            hoja = get_sheet()
            filas = hoja.get_all_values()
            if not args.dry_run:
                # Primero se intenta completar sola (busca si el ARME se grabó y, si
                # no, lo crea); lo que no se pudo queda avisado abajo.
                if completar_ordenes_sin_arme(registro, hoja, filas):
                    filas = hoja.get_all_values()
            for m in ordenes_sin_arme(registro, filas):
                logger.error(m)
            if not args.dry_run:
                _guardar_registro(registro)
        except Exception as e:
            logger.error(f"{FLUJO}: no pude leer el Drive para revisar las órdenes sin ARME: {e}")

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
    ok, errores = [], []
    from pausa_entre_casos import entre_casos
    for g in entre_casos(grupos):
        logger.info(f"--- {_describir(g)}")
        try:
            r = procesar_grupo(g, sheet, registro)
            ok.append(r)
            logger.info(f"{g.ident()}: OK — orden {r['arre']} / ARME {r['arme']} aceptado")
        except GrupoTrabado as e:
            # Se frenó antes de crear nada: los grupos siguientes pueden seguir. Sin
            # esto, un solo grupo trabado cortaba todas las corridas siguientes.
            logger.error(str(e))
            errores.append({"filas": [f.row_index for f in g.filas],
                            "direccion": g.principal.direccion, "error": str(e)})
            continue
        except Exception as e:
            # Los datos se validan antes de SAP (`agrupar`): lo que falla acá es
            # nuestro, y va con el caso para que el watcher no lo mande al PDF de
            # Guido como "sin identificar".
            msg = str(e) if str(e).startswith(g.ident()) else f"{g.ident()}: falla al cargar en SAP — {e}"
            logger.error(msg, exc_info=True)
            errores.append({"filas": [f.row_index for f in g.filas],
                            "direccion": g.principal.direccion, "error": msg})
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
