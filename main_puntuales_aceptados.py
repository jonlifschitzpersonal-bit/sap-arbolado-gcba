"""
=============================================================================
FLUJO PUNTUALES ACEPTADOS — NO MEZCLAR CON PUNTUALES NI CON SIN AVISO
=============================================================================

Crea en SAP la orden de los puntuales que tienen aviso y mes de liquidación
(col T) y la deja ACEPTADA en el mismo paso (Guido, videollamada del
14/12/2026). Flujo propio por decisión de Jonathan (14/12/2026).

Qué casos toma: los mismos que puntuales (`drive_client.leer_avisos_pendientes`:
INIC + condición válida + las guardas de siempre) cuyas filas traen TODAS el
mismo mes de liquidación, y ese mes es el en curso, el anterior o el siguiente. El reparto con
`main.py` vive en `drive_client.aviso_se_acepta`, que usan los dos: una fila no
la pueden tomar ambos ni quedar sin que la tome ninguno.

Por aviso:
    1. IW22 -> ARRE con el mes de la fila  (`sap_puntuales_aceptados.crear_arre`)
    2. IW36 -> ARME en ACEP, grupo AR3    (`crear_arme_aceptado`)
    3. IW33 -> relee el ARME              (`verificar_arme`)
    4. Drive: C = ARRE, D = ARME, E = REOK (o PROG si el ARME no quedó aceptado)

Después acepta las órdenes que YA existían (en PROG) y a las que les pusieron el mes
más tarde, que es lo normal (Alexis, 18/12/2026): `puntuales_existentes.py`. Se
prende con `ACEPTAR_EXISTENTES`.

Uso:
    py main_puntuales_aceptados.py --dry-run     # lista los casos, no toca nada
    py main_puntuales_aceptados.py --aviso S01324040/26
    py main_puntuales_aceptados.py --limit 1
    py main_puntuales_aceptados.py --existentes --aviso S01337593/26   # sólo esa orden ya creada

Corre con su propia tarea, `ArboladoGCBA_PuntualesAceptados_Diaria` (14:45 L-V,
`run_puntuales_aceptados.bat`), según el cronograma del cliente del 14/12/2026;
hasta ese día era el paso 3c de `run_main.bat`. Corta al primer error inesperado (salvo --seguir-en-error):
es un flujo nuevo, y una orden de más se liquida y se paga.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime
from pathlib import Path

import _estructura
import completar_planilla
from drive_client import (
    leer_avisos_pendientes, escribir_resultados, get_sheet_instance,
    verificar_estructura, col_t_es_mes_de_liquidacion, HEADER_COL_T, COL_T,
    periodo_de_aceptacion,
)

LOG_FILE = "puntuales_aceptados.log"
SKIP_FILE = Path("skip_puntuales_aceptados.txt")
FLUJO = "PUNTUALES ACEPTADOS"
ESTADO_FINAL = "REOK"
ESTADO_SIN_ACEPTAR = "PROG"
# Aceptar en la corrida programada las órdenes que ya estaban en PROG. Activo
# desde el 18/12/2026 con el OK de Jonathan. `--existentes` corre sólo esa mitad.
ACEPTAR_EXISTENTES = True

logger = logging.getLogger(__name__)


def configurar_logging() -> None:
    fmt = "%(asctime)s [%(levelname)s] %(message)s"
    logging.basicConfig(level=logging.INFO, format=fmt, handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ])
    # La lectura es la de puntuales: sus avisos de datos (huérfanas, claves,
    # altura, condición no reconocida, orden ya cargada) ya los dejó `main.py`
    # en arbolado.log, que corre antes (13:00) sobre la misma solapa. Repetirlos acá los
    # duplicaría en el PDF de Guido. Los ERROR sí quedan.
    logging.getLogger("drive_client").setLevel(logging.ERROR)


def _cargar_skip() -> set[str]:
    """Avisos a saltear, uno por línea. Acepta comentarios con #."""
    if not SKIP_FILE.exists():
        return set()
    items = set()
    for linea in SKIP_FILE.read_text(encoding="utf-8").splitlines():
        linea = linea.split("#", 1)[0].strip()
        if linea:
            items.add(linea.upper())
    return items


def _ident(aviso) -> str:
    """'Aviso S0…/26 (DIRECCION, fila N)': el caso por su dato, el nº de fila de ayuda."""
    p = aviso.posiciones[0] if aviso.posiciones else None
    direccion = (p.direccion if p else "") or "sin direccion"
    fila = p.row_index if p else "?"
    return f"Aviso {aviso.numero} ({direccion}, fila {fila})"


def _mes(aviso) -> str:
    return aviso.posiciones[0].mes_liquidacion if aviso.posiciones else ""


def _describir(aviso) -> str:
    filas = ", ".join(str(p.row_index) for p in aviso.posiciones)
    return f"{_ident(aviso)} [{_mes(aviso)}] — {len(aviso.posiciones)} posición/es (filas {filas})"


def _guardar_historial(inicio: datetime, ok: list, errores: list) -> None:
    ruta = Path("..") / "reportes" / f"puntuales_aceptados_historial_{inicio:%Y-%m-%d}.json"
    datos = []
    if ruta.exists():
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    datos.append({"inicio": inicio.isoformat(timespec="seconds"),
                  "fin": datetime.now().isoformat(timespec="seconds"),
                  "exitosos": ok, "errores": errores})
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")


def procesar_aviso(aviso, sheet) -> dict:
    """Crea la orden aceptada de un aviso. Devuelve el resultado; levanta si falla."""
    import sap_puntuales_aceptados as sap

    # ESTADO 'Cambiar prestacion y aceptado': primero a poda (Guido, 14/12/2026)
    if aviso.cambiar_prestacion:
        from sap_prestacion_puntual import cambiar_a_poda
        cambiar_a_poda(aviso)

    periodo = periodo_de_aceptacion(_mes(aviso))          # el mes de la fila, no el de hoy
    numero_orden, titulo = sap.crear_arre(aviso, periodo)
    if numero_orden == "MANUAL" or not numero_orden.strip():
        raise RuntimeError(f"{_ident(aviso)}: SAP no devolvió el nº de orden ('{numero_orden}') — "
                           f"no se toca el Drive; revisar en SAP si la orden se creó")

    # Avisos extra de la misma celda (Guido 21/08/2026): igual que puntuales.
    from sap_client import procesar_iw22
    for num, motivo in getattr(procesar_iw22, "_ultimos_no_vinculados", []):
        p = aviso.posiciones[0]
        logger.warning(
            f"Fila {p.row_index} ({p.direccion or 'sin direccion'}, aviso {aviso.numero}): "
            f"el aviso {num} no se pudo vincular a la orden {numero_orden} porque {motivo}. "
            f"Hay que vincularlo a mano en la pestaña Objetos, o dejarlo en una fila propia.")
    vinc = getattr(procesar_iw22, "_ultimos_vinculados", [])
    if vinc:
        logger.info(f"{_ident(aviso)}: avisos vinculados a la orden {numero_orden}: {', '.join(vinc)}")

    numero_arme = sap.crear_arme_aceptado(numero_orden, titulo, periodo[2])
    if not numero_arme:
        raise RuntimeError(f"{_ident(aviso)}: orden {numero_orden} creada pero el ARME no se creó "
                           f"— crearlo a mano (IW36, aceptado) y anotar C, D y E en el Drive")

    problemas = sap.verificar_arme(numero_arme)
    if problemas:
        # Lo que es verdad: la orden existe, el ARME existe y NO quedó aceptado.
        escribir_resultados(sheet, aviso.posiciones, numero_orden, numero_arme,
                            estado=ESTADO_SIN_ACEPTAR)
        raise RuntimeError(f"{_ident(aviso)}: ARME {numero_arme} creado pero {'; '.join(problemas)} "
                           f"— se anotó la orden sin marcar {ESTADO_FINAL} (queda "
                           f"{ESTADO_SIN_ACEPTAR}); revisar a mano")

    escribir_resultados(sheet, aviso.posiciones, numero_orden, numero_arme, estado=ESTADO_FINAL)
    return {"aviso": aviso.numero, "direccion": aviso.posiciones[0].direccion,
            "orden": numero_orden, "arme": numero_arme,
            "posiciones": len(aviso.posiciones), "mes": _mes(aviso)}


def existentes_pendientes(sheet=None) -> tuple[list, list[str]]:
    """(órdenes en PROG a aceptar, avisos para Guido), sin las del skip."""
    import drive_client as dc
    import puntuales_existentes as pe
    sheet = sheet or get_sheet_instance()
    rows = sheet.get_all_values()
    # Sin poder leer el color, `None`: cualquier fila hermana sin cargar frena la orden.
    ordenes, avisos = pe.leer(rows, dc.leer_filas_blancas(sheet, len(rows)))
    skip = _cargar_skip()
    return [o for o in ordenes if o.aviso.numero.upper() not in skip], avisos


def aceptar_existentes(args, inicio: datetime) -> int:
    """Acepta las órdenes ya creadas a las que les pusieron el mes después."""
    import puntuales_existentes as pe
    try:
        sheet = get_sheet_instance()
        ordenes, avisos = existentes_pendientes(sheet)
    except Exception as e:
        logger.error(f"{FLUJO}: error leyendo el Drive: {e}", exc_info=True)
        return 1
    activo = ACEPTAR_EXISTENTES or args.existentes
    for a in avisos:
        logger.log(logging.WARNING if activo else logging.INFO, a)
    if args.aviso:
        ordenes = [o for o in ordenes if o.aviso.numero.upper() == args.aviso.strip().upper()]
    if args.limit:
        ordenes = ordenes[:args.limit]
    logger.info(f"{FLUJO}: {len(ordenes)} orden(es) ya creadas para aceptar")
    for o in ordenes:
        logger.info(f"  {o.ident()} [{o.mes}]: orden {o.orden} / ARME {o.arme}, "
                    f"{len(o.aviso.posiciones)} posición/es")
    if args.dry_run or not ordenes:
        return 0
    if not activo:
        logger.info(f"{FLUJO}: aceptar las ya creadas está apagado (ACEPTAR_EXISTENTES)")
        return 0

    ok, errores = [], []
    from pausa_entre_casos import entre_casos
    for o in entre_casos(ordenes):
        res = {"aviso": o.aviso.numero, "direccion": o.direccion, "orden": o.orden,
               "arme": o.arme, "posiciones": len(o.aviso.posiciones), "mes": o.mes,
               "ya_creada": True}
        try:
            resultado = pe.aceptar(o)
            pe.marcar_reok(sheet, o)
            logger.info(f"{o.ident()}: OK — ARME {o.arme} "
                        f"{'ya estaba aceptado' if resultado == 'ya_aceptado' else 'aceptado'}, "
                        f"{ESTADO_FINAL}")
            if resultado == "aceptado":
                ok.append(res)
        except Exception as e:
            msg = f"{o.ident()}: falla al aceptar en SAP — {e}"
            logger.error(msg, exc_info=True)
            errores.append({**res, "error": msg})
            # "sigue sin marcar REOK" = se miró y no da: es de ese caso, siguen los otros.
            if "sin marcar REOK" not in str(e) and not args.seguir_en_error:
                logger.error(f"{FLUJO}: se corta la corrida en el primer error")
                break
    try:
        from sap_client import _get_session, _reset_a_menu_principal
        _reset_a_menu_principal(_get_session())
    except Exception:
        pass
    _guardar_historial(inicio, ok, errores)
    logger.info(f"Resumen {FLUJO} (ya creadas): {len(ok)}/{len(ordenes)} aceptadas, "
                f"{len(errores)} con error")
    return 0 if not errores else 3


def main() -> int:
    p = argparse.ArgumentParser(description="Puntuales aceptados")
    p.add_argument("--dry-run", action="store_true", help="lista los casos; no toca SAP ni Drive")
    p.add_argument("--aviso", type=str, default=None, help="sólo ese aviso")
    p.add_argument("--limit", type=int, default=None, help="máximo de órdenes a crear")
    p.add_argument("--seguir-en-error", action="store_true", help="no cortar al primer error")
    p.add_argument("--existentes", action="store_true",
                   help="sólo aceptar órdenes ya creadas (en PROG), aunque esté apagado")
    args = p.parse_args()

    configurar_logging()
    inicio = datetime.now()
    logger.info("=" * 60)
    logger.info(f"{FLUJO} — inicio {inicio:%Y-%m-%d %H:%M:%S}{' (DRY-RUN)' if args.dry_run else ''}")

    if args.existentes:
        return aceptar_existentes(args, inicio)
    codigo = crear_aceptadas(args, inicio)
    # Si la creación se cortó (Drive, estructura, SAP), no se sigue con las ya creadas.
    return codigo or aceptar_existentes(args, inicio)


def crear_aceptadas(args, inicio: datetime) -> int:
    """Crea ya aceptadas las órdenes de los reclamos nuevos que traen el mes."""
    try:
        if not args.dry_run:
            completar_planilla.completar(get_sheet_instance())
        avisos = leer_avisos_pendientes(dry_run=False, aceptados=True)
    except Exception as e:
        logger.error(f"{FLUJO}: error leyendo el Drive: {e}", exc_info=True)
        return 1

    if not avisos:
        # 0 casos: confirmar que no es por columnas movidas, incluida la col T.
        sheet = get_sheet_instance()
        problemas = verificar_estructura(sheet)
        if not col_t_es_mes_de_liquidacion(sheet.get_all_values()):
            problemas.append(f"col {_estructura.col_letra(COL_T + 1)}: se esperaba "
                             f"'{HEADER_COL_T}'")
        if not _estructura.reportar_estructura(problemas, FLUJO, logger):
            return 2
        logger.info(f"{FLUJO}: no hay casos para aceptar. Fin.")
        return 0

    skip = _cargar_skip()
    for a in [a for a in avisos if a.numero.upper() in skip]:
        logger.info(f"{_ident(a)}: salteado por {SKIP_FILE}")
    avisos = [a for a in avisos if a.numero.upper() not in skip]
    if args.aviso:
        avisos = [a for a in avisos if a.numero.upper() == args.aviso.strip().upper()]
    if args.limit:
        avisos = avisos[:args.limit]

    n_pos = sum(len(a.posiciones) for a in avisos)
    logger.info(f"{FLUJO}: {len(avisos)} orden(es) a crear aceptadas ({n_pos} posiciones)")
    for a in avisos:
        logger.info(f"  {_describir(a)}")

    if args.dry_run or not avisos:
        logger.info(f"{FLUJO}: fin{' (dry-run, no se tocó nada)' if args.dry_run else ''}")
        return 0

    import sap_puntuales_aceptados as sap
    from sap_prestacion_puntual import PrestacionNoSeCambia
    sheet = get_sheet_instance()
    ok, errores = [], []
    from pausa_entre_casos import entre_casos
    for a in entre_casos(avisos):
        logger.info(f"--- {_describir(a)}")
        try:
            r = procesar_aviso(a, sheet)
            ok.append(r)
            logger.info(f"{_ident(a)}: OK — orden {r['orden']} / ARME {r['arme']} aceptado")
        except (sap.OrdenYaExiste, sap.AvisoCerradoEnSap, PrestacionNoSeCambia) as e:
            # Dato a destrabar, no falla del robot: al PDF de Guido (como puntuales).
            logger.warning(str(e))
            errores.append({"aviso": a.numero, "direccion": a.posiciones[0].direccion,
                            "error": str(e)})
        except sap.SapRechazaOrden as e:
            logger.error(f"Aviso {a.numero}: {e}")
            errores.append({"aviso": a.numero, "direccion": a.posiciones[0].direccion,
                            "error": str(e)})
        except sap.SapNoAbrioPantalla as e:
            logger.error(f"Aviso {a.numero}: ERROR — {e}")
            errores.append({"aviso": a.numero, "direccion": a.posiciones[0].direccion,
                            "error": str(e)})
            logger.error(f"{FLUJO}: se corta la corrida, SAP no está abriendo IW22")
            break
        except Exception as e:
            msg = str(e) if str(e).startswith(_ident(a)) else f"{_ident(a)}: falla al cargar en SAP — {e}"
            logger.error(msg, exc_info=True)
            errores.append({"aviso": a.numero, "direccion": a.posiciones[0].direccion,
                            "error": msg})
            if not args.seguir_en_error:
                logger.error(f"{FLUJO}: se corta la corrida en el primer error")
                break

    try:
        from sap_client import _get_session, _reset_a_menu_principal
        _reset_a_menu_principal(_get_session())
    except Exception:
        pass
    _guardar_historial(inicio, ok, errores)
    logger.info(f"Resumen {FLUJO}: {len(ok)}/{len(avisos)} órdenes OK, {len(errores)} con error")
    return 0 if not errores else 3


if __name__ == "__main__":
    sys.exit(main())
