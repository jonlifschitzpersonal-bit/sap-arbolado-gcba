"""
=============================================================================
FLUJO PODA LINEAL — NO MEZCLAR CON PUNTUALES NI CON PUNTUALES SIN AVISO
=============================================================================

"Aceptación de órdenes de poda lineal" (nombre de cara al cliente desde el
22/12/2026). Dos pasadas sobre la solapa PODA:

  1. Cuadra con mes de liquidación y SIN orden: la crea, una por calle + cuadra,
     ARRE por IW31 + ARME aceptado por IW36 (`poda_lineal_client.agrupar`,
     `sap_poda_lineal.py`).
  2. Cuadra que YA tiene orden (la dejó la carga de órdenes, en OPER) y sus
     árboles ya tienen el mes: acepta ese ARME en IW32 con lo ejecutado
     (`poda_lineal_client.agrupar_existentes`, `sap_poda_lineal_aceptar.py`).
     El árbol con mes y sin nº entra en la orden de su cuadra. Los ARME que se
     ven aceptados con las claves del Drive se anotan en
     `poda_lineal_aceptadas.json` para no volver a abrirlos.

Uso:
    py main_poda_lineal.py --dry-run          # lista las órdenes, no toca nada
    py main_poda_lineal.py --no-guardar-sap   # arma la 1ª en IW31 y sale SIN grabar
    py main_poda_lineal.py --limit 1          # carga sólo la primera orden
    py main_poda_lineal.py --fila 1027        # sólo la orden que contiene esa fila
    py main_poda_lineal.py --fila 991 --primera-real   # acepta ese ARME existente (con el
                                                       # OK de Jonathan, sin habilitar el resto)

Por orden:
    1. memoria anti-duplicado: si la orden ya está registrada, NO se crea otra
    2. IW31 -> ARRE, se registra en la memoria y se relee en IW33
    3. col ARRE del Drive (desde acá las filas dejan de estar pendientes)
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
from poda_lineal_client import (
    OrdenPoda, FilaPoda, OrdenExistente, leer_ordenes, leer_ordenes_existentes, get_sheet,
    escribir, marcar_aceptada, resolver_columnas, _fila_de, ESTADO_FINAL, FILA_HEADER,
    FILA_PRIMER_DATO, ACEPTADAS,
)

LOG_FILE = "poda_lineal.log"
SKIP_FILE = Path("skip_poda_lineal.txt")
REGISTRO = Path("poda_lineal_ordenes.json")

# 2ª pasada: aceptar en IW32 un ARME que ya existe. Hasta el OK de Jonathan con
# la primera aceptación real (22/12/2026) sólo LEE: anota los que SAP ya tiene
# aceptados y deja esperando el resto, sin tocar SAP.
ACEPTAR_EXISTENTES_HABILITADO = False
FLUJO = "PODA LINEAL"

logger = logging.getLogger(__name__)


def configurar_logging() -> None:
    fmt = "%(asctime)s [%(levelname)s] %(message)s"
    logging.basicConfig(level=logging.INFO, format=fmt, handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ])


def _cargar_skip() -> set[str]:
    """Órdenes a saltear: `row:1027` (cualquier fila de la orden) o la calle + chapa
    de la 1ª fila tal cual ('Cnel Diaz 1876'). Acepta comentarios con #."""
    if not SKIP_FILE.exists():
        return set()
    items = set()
    for linea in SKIP_FILE.read_text(encoding="utf-8").splitlines():
        linea = linea.split("#", 1)[0].strip()
        if linea:
            items.add(linea.lower())
    return items


def _salteada(orden: OrdenPoda, skip: set[str]) -> bool:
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


def _describir(orden: OrdenPoda) -> str:
    filas = [f.row_index for f in orden.filas]
    return (f"[{orden.mes}] {orden.titulo_base()} — {len(orden.filas)} árboles "
            f"(filas {filas[0]}–{filas[-1]}): {len(orden.operaciones())} operaciones")


class OrdenTrabada(Exception):
    """La orden no se puede cargar sin que alguien mire SAP. NO corta la corrida:
    se frena antes de tocar SAP, así que las órdenes siguientes pueden seguir."""


def _retomar(orden: OrdenPoda, sheet, registro: dict, clave: str) -> dict:
    """La orden ya está en la memoria pero el Drive no la muestra. Nunca se crea
    otra ARRE: si la memoria la tiene completa, se verifica en SAP y se re-anota;
    si la ARRE quedó incierta (corte grabando), se traba hasta que alguien mire."""
    import sap_poda_lineal as sap
    previo = registro[clave]
    arre, arme = previo.get("arre", ""), previo.get("arme", "")
    if not arre:
        raise OrdenTrabada(
            f"{orden.ident()}: según la memoria del flujo la corrida del {previo.get('fecha')} "
            f"se cortó grabando la ARRE ({previo.get('estado', 'sin detalle')}) y puede haber "
            f"quedado creada. NO se crea otra: buscarla en SAP (IW39, título "
            f"'{orden.titulo_base()}{sap.SUFIJO_TITULO}'); si existe, anotarla en la col ARRE, "
            f"y si no, borrar la orden de {REGISTRO.name} para que se cargue.")
    problemas = sap.verificar_arre(arre, orden)
    if problemas:
        raise OrdenTrabada(f"{orden.ident()}: la memoria del flujo dice ARRE {arre} pero al "
                           f"releerla {'; '.join(problemas)}. NO se crea otra: revisar a mano.")
    if not arme:
        fallidas = escribir(sheet, orden, arre, None, None)
        if fallidas:
            raise OrdenTrabada(f"{orden.ident()}: ARRE {arre} verificada pero no se pudo "
                               f"anotar en el Drive ({', '.join(fallidas)})")
        logger.info(f"{orden.ident()}: retomo la ARRE {arre} de la memoria del flujo")
        return _crear_y_anotar_arme(orden, sheet, registro, clave, arre,
                                    previo.get("titulo") or f"{orden.titulo_base()}{sap.SUFIJO_TITULO}")
    problemas = sap.verificar_arme(arme, orden)
    if problemas:
        raise OrdenTrabada(f"{orden.ident()}: la memoria del flujo dice ARME {arme} pero "
                           f"{'; '.join(problemas)}. NO se crea otro: revisar a mano.")
    fallidas = escribir(sheet, orden, arre, arme, ESTADO_FINAL)
    if fallidas:
        raise OrdenTrabada(f"{orden.ident()}: orden {arre} / ARME {arme} OK en SAP pero no se "
                           f"pudo anotar en el Drive ({', '.join(fallidas)})")
    logger.info(f"{orden.ident()}: re-anotada en el Drive desde la memoria del flujo "
                f"(orden {arre} / ARME {arme}, verificadas en SAP)")
    return {"filas": [f.row_index for f in orden.filas], "direccion": orden.titulo_base(),
            "arboles": len(orden.filas), "posiciones": len(orden.filas), "arre": arre, "arme": arme, "reanotada": True}


def procesar_orden(orden: OrdenPoda, sheet, registro: dict) -> dict:
    """Carga una orden. Devuelve un dict de resultado; levanta si hay que frenar."""
    import sap_poda_lineal as sap

    clave = orden.clave_registro()
    if clave in registro:
        return _retomar(orden, sheet, registro, clave)

    # La marca va ANTES de IW31: si la corrida se corta grabando, la siguiente
    # encuentra la orden en la memoria y no crea otra ARRE (sin aviso, nada en SAP
    # lo frenaría). Se borra sólo si IW31 no llegó a grabar.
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


def _crear_y_anotar_arme(orden: OrdenPoda, sheet, registro: dict, clave: str,
                         arre: str, titulo: str) -> dict:
    """IW36 -> ARME aceptado, verificado, y cols ARME + Estado SAP."""
    import sap_poda_lineal as sap
    registro[clave]["estado"] = "grabando el ARME"
    _guardar_registro(registro)
    try:
        arme = sap.crear_arme_aceptado(arre, titulo, orden.periodo()[2])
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

    problemas = sap.verificar_arme(arme, orden)
    if problemas:
        escribir(sheet, orden, arre, arme, None)
        raise RuntimeError(f"{orden.ident()}: ARME {arme} creado pero {'; '.join(problemas)} "
                           f"— se anotó la orden sin marcar {ESTADO_FINAL}; revisar a mano")

    fallidas = escribir(sheet, orden, arre, arme, ESTADO_FINAL)
    if fallidas:
        raise RuntimeError(f"{orden.ident()}: orden {arre} / ARME {arme} OK en SAP pero no se "
                           f"pudo anotar en el Drive ({', '.join(fallidas)})")
    return {"filas": [f.row_index for f in orden.filas], "direccion": orden.titulo_base(),
            "arboles": len(orden.filas), "posiciones": len(orden.filas), "arre": arre, "arme": arme}


def _filas_de_arre(all_rows: list[list[str]], arre: str) -> list[FilaPoda]:
    cols = resolver_columnas(all_rows[FILA_HEADER - 1])
    filas = [_fila_de(r, i + 1, cols) for i, r in enumerate(all_rows)
             if i + 1 >= FILA_PRIMER_DATO]
    return [f for f in filas if f.arre == arre and f.clave_poda not in ("", "-")]


def ordenes_sin_arme(registro: dict, all_rows: list[list[str]]) -> list[str]:
    """Órdenes con ARRE anotada y sin ARME, para recordarlas en cada corrida: una
    vez anotada la ARRE las filas dejan de ser candidatas y nada vuelve a mirarlas.
    Si alguien ya completó el ARME en el Drive, se toma de ahí y no se avisa."""
    mensajes = []
    for dato in registro.values():
        arre = dato.get("arre", "")
        if not arre or dato.get("arme"):
            continue
        filas = _filas_de_arre(all_rows, arre)
        if not filas:
            continue                     # la orden sigue candidata: la retoma `_retomar`
        arme_drive = next((f.arme for f in filas if f.arme), "")
        if arme_drive:
            dato.update({"arme": arme_drive, "estado": "ARME tomado del Drive"})
            continue
        mensajes.append(
            f"{filas[0].ident()}: la orden {arre} quedó sin ARME desde el "
            f"{dato.get('fecha', '?')[:10]} ({dato.get('estado') or 'sin detalle'}) — crearlo a "
            f"mano (IW36) y anotarlo en la col ARME. Antes, confirmar en SAP que no se haya "
            f"grabado (ver _alertas\\SOLUCIONES_CONOCIDAS.md)")
    return mensajes


# Cuántos números de orden siguientes a la ARRE se miran buscando su ARME (mismo
# criterio que puntuales sin aviso: ~1,3 órdenes por minuto en todo el GCBA).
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
    """Completa sola cada ARRE que quedó sin ARME por un corte (como puntuales sin
    aviso): busca si el ARME se grabó; si no, lo crea; lo verifica y anota."""
    import sap_poda_lineal as sap
    resueltas = []
    for dato in registro.values():
        arre = dato.get("arre", "")
        if not arre or dato.get("arme"):
            continue
        filas = [f for f in _filas_de_arre(all_rows, arre) if not f.arme]
        if not filas:
            continue
        orden = OrdenPoda(filas=filas)
        try:
            d = sap.leer_orden(arre)
            if d.get("aufnr") != arre.lstrip("0") or d.get("clase") != sap.CLASE_ORDEN_ARRE:
                logger.error(f"{orden.ident()}: la orden {arre} sin ARME no se pudo releer como "
                             f"ARRE en IW33 — no la completo sola, crearlo a mano")
                continue
            titulo = d.get("titulo") or dato.get("titulo") or ""
            arme, mirados = buscar_arme_grabado(arre, titulo, sap.leer_orden)
            if not arme:
                d2 = sap.leer_orden(arre)
                if d2.get("aufnr") != arre.lstrip("0"):
                    logger.error(f"{orden.ident()}: IW33 dejó de responder mientras buscaba el "
                                 f"ARME de {arre} — no lo creo, crearlo a mano si no está")
                    continue
                logger.info(f"{orden.ident()}: el ARME de {arre} no se grabó (miré {mirados} "
                            f"números siguientes): lo creo")
                arme = sap.crear_arme_aceptado(arre, titulo, orden.periodo()[2])
                if not arme:
                    raise RuntimeError("IW36 no devolvió número")
            problemas = sap.verificar_arme(arme, orden)
            if problemas:
                dato.update({"arme": arme, "estado": f"ARME con problemas: {'; '.join(problemas)}"})
                _guardar_registro(registro)
                escribir(sheet, orden, arre, arme, None)
                logger.error(f"{orden.ident()}: ARME {arme} de la orden {arre}: "
                             f"{'; '.join(problemas)} — se anotó la orden sin marcar "
                             f"{ESTADO_FINAL}; revisar a mano")
                continue
            dato.update({"arme": arme, "estado": "ARME completado solo"})
            _guardar_registro(registro)
            fallidas = escribir(sheet, orden, arre, arme, ESTADO_FINAL)
            if fallidas:
                logger.error(f"{orden.ident()}: orden {arre} / ARME {arme} OK en SAP pero no se "
                             f"pudo anotar en el Drive ({', '.join(fallidas)})")
                continue
            logger.info(f"{orden.ident()}: orden a medias completada — {arre} / ARME {arme} aceptado")
            resueltas.append(arre)
        except Exception as e:
            logger.error(f"{orden.ident()}: falla al cargar en SAP — no pude completar el ARME "
                         f"de {arre}: {e}", exc_info=True)
    return resueltas


def reverificar_sin_estado(registro: dict, sheet, all_rows: list[list[str]]) -> list[dict]:
    """Órdenes del flujo con ARRE y ARME anotados pero sin Estado SAP: la relectura
    del ARME había fallado. Se vuelve a leer en IW33 (no se crea ni se modifica nada
    en SAP) y, si está completo, se marca ESTADO_FINAL. Si no, se avisa."""
    import sap_poda_lineal as sap
    resueltas = []
    for dato in registro.values():
        arre, arme = dato.get("arre", ""), dato.get("arme", "")
        if not arre or not arme:
            continue
        filas = _filas_de_arre(all_rows, arre)
        sin_estado = [f for f in filas if f.arme == arme and not f.estado]
        if not sin_estado:
            continue
        orden = OrdenPoda(filas=filas)         # se compara la orden ENTERA
        try:
            problemas = sap.verificar_arme(arme, orden)
            if problemas:
                logger.error(f"{orden.ident()}: ARME {arme} de la orden {arre}: "
                             f"{'; '.join(problemas)} — sigue sin marcar {ESTADO_FINAL}; "
                             f"revisar a mano")
                continue
            fallidas = escribir(sheet, OrdenPoda(filas=sin_estado), arre, arme, ESTADO_FINAL)
            if fallidas:
                logger.error(f"{orden.ident()}: orden {arre} / ARME {arme} OK en SAP pero no se "
                             f"pudo anotar en el Drive ({', '.join(fallidas)})")
                continue
            logger.info(f"{orden.ident()}: ARME {arme} releído completo — marcada {ESTADO_FINAL}")
            resueltas.append({"filas": [f.row_index for f in filas],
                              "direccion": orden.titulo_base(), "arboles": len(filas),
                              "posiciones": len(filas), "arre": arre, "arme": arme,
                              "reanotada": True})
        except Exception as e:
            logger.error(f"{orden.ident()}: falla al cargar en SAP — no pude volver a verificar "
                         f"el ARME {arme}: {e}", exc_info=True)
    return resueltas


PRIMERA_ORDEN_AVISADA = Path("poda_lineal_primera_orden_avisada.txt")
_DIR_ALERTAS = Path(r"C:\Users\GCBA\Desktop\claude\_alertas")


def mensaje_primera_orden(dato: dict) -> str:
    filas = dato.get("filas") or []
    rango = f"{filas[0]}–{filas[-1]}" if filas else "?"
    return (f"🌳 <b>Poda lineal: se cargó la primera orden</b>\n"
            f"{dato.get('titulo', '')}\n"
            f"ARRE <b>{dato.get('arre')}</b> · ARME <b>{dato.get('arme')}</b> (aceptado)\n"
            f"{len(filas)} árboles · filas {rango} de la solapa PODA\n\n"
            f"Pasale los dos números a Guido para que la revise en IW33: título, "
            f"operaciones (poda + retiro), Destinatario y emplazamiento.")


def avisar_primera_orden(registro: dict, enviar=None) -> bool:
    """Telegram a Jonathan con la PRIMERA orden completa del flujo, una sola vez
    (pedido de Jonathan, 13/12/2026: para que Guido la revise).

    La marca se escribe recién cuando Telegram confirma: si el envío falla, se
    reintenta en la corrida siguiente. Nunca rompe la corrida.
    """
    if PRIMERA_ORDEN_AVISADA.exists():
        return False
    completas = sorted((d for d in registro.values() if d.get("arre") and d.get("arme")),
                       key=lambda d: d.get("fecha", ""))
    if not completas:
        return False
    try:
        if enviar is None:
            if str(_DIR_ALERTAS) not in sys.path:
                sys.path.insert(0, str(_DIR_ALERTAS))
            from telegram import enviar
        if enviar(mensaje_primera_orden(completas[0])):
            PRIMERA_ORDEN_AVISADA.write_text(
                f"{datetime.now().isoformat(timespec='seconds')} ARRE {completas[0]['arre']}\n",
                encoding="utf-8")
            logger.info(f"{FLUJO}: avisado por Telegram — primera orden {completas[0]['arre']}")
            return True
        logger.warning(f"{FLUJO}: no se pudo mandar el aviso de la primera orden; se reintenta")
    except Exception as e:
        logger.warning(f"{FLUJO}: aviso de la primera orden falló ({e}); se reintenta")
    return False


def _leer_aceptadas() -> dict:
    if not ACEPTADAS.exists():
        return {}
    return json.loads(ACEPTADAS.read_text(encoding="utf-8"))


def _guardar_aceptadas(d: dict) -> None:
    tmp = ACEPTADAS.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(ACEPTADAS)


def _describir_existente(o: OrdenExistente) -> str:
    filas = [f.row_index for f in o.filas]
    return (f"[{o.mes}] ARME {o.arme} ({o.principal.calle}) — {len(o.filas)} árboles "
            f"(filas {filas[0]}–{filas[-1]}): {len(o.operaciones())} operaciones")


def aceptar_existentes(existentes: list[OrdenExistente], sheet, aceptadas: dict,
                       seguir_en_error: bool, aceptar=None, marcar=None,
                       habilitado: bool | None = None
                       ) -> tuple[list, list, list]:
    """2ª pasada: acepta en IW32 cada ARME que ya existe. (ok, ya_aceptadas, errores).

    Dato (`NoSeAcepta`) -> WARNING con la dirección (PDF de Guido), sigue.
    Falla nuestra -> ERROR (Telegram) y corta, salvo `seguir_en_error`.
    """
    if aceptar is None:
        import sap_poda_lineal_aceptar as sapa
        aceptar, no_se_acepta = sapa.aceptar, sapa.NoSeAcepta
        if not (ACEPTAR_EXISTENTES_HABILITADO if habilitado is None else habilitado):
            def aceptar(o):                 # sólo lectura (IW33)
                return sapa.revisar(o)
    else:
        from sap_poda_lineal_aceptar import NoSeAcepta as no_se_acepta
    marcar = marcar or marcar_aceptada
    ok, ya, errores = [], [], []
    from pausa_entre_casos import entre_casos
    for o in entre_casos(existentes):
        logger.info(f"--- {_describir_existente(o)}")
        dato = {"filas": [f.row_index for f in o.filas], "direccion": o.principal.ident(),
                "arboles": len(o.filas), "posiciones": len(o.filas), "arre": o.arre,
                "arme": o.arme, "existente": True}
        try:
            r = aceptar(o)
            if r == "pendiente":
                logger.info(f"{o.ident()}: espera — la aceptación de órdenes que ya existen "
                            f"todavía no está habilitada (ACEPTAR_EXISTENTES_HABILITADO)")
                continue
            aceptadas[o.arme] = {"fecha": datetime.now().isoformat(timespec="seconds"), "como": r,
                                 "claves_ok": True}
            _guardar_aceptadas(aceptadas)
            fallidas = marcar(sheet, o)
            if fallidas:
                raise RuntimeError(f"{o.ident()}: aceptado en SAP pero no se pudo marcar "
                                   f"{ESTADO_FINAL} en el Drive ({', '.join(fallidas)})")
            if r == "ya_aceptado":
                ya.append(dato)
                logger.info(f"{o.ident()}: ya estaba aceptado en SAP con las claves del Drive — anotado, no se tocó")
            else:
                ok.append(dato)
                logger.info(f"{o.ident()}: OK — ARME {o.arme} aceptado con lo ejecutado")
        except no_se_acepta as e:
            logger.warning(f"{o.ident()}: {e}")
        except Exception as e:
            msg = str(e) if str(e).startswith(o.ident()) else \
                f"{o.ident()}: falla al cargar en SAP (aceptación) — {e}"
            logger.error(msg, exc_info=True)
            errores.append({**dato, "error": msg})
            if not seguir_en_error:
                logger.error(f"{FLUJO}: se corta la corrida en el primer error")
                break
    return ok, ya, errores


def _guardar_historial(inicio: datetime, ok: list, errores: list, ya: list = ()) -> None:
    ruta = Path("..") / "reportes" / f"poda_lineal_historial_{inicio:%Y-%m-%d}.json"
    datos = []
    if ruta.exists():
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    datos.append({"inicio": inicio.isoformat(timespec="seconds"),
                  "fin": datetime.now().isoformat(timespec="seconds"),
                  "exitosos": ok, "errores": errores, "ya_aceptadas": list(ya)})
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> int:
    p = argparse.ArgumentParser(description="Aceptación de órdenes de poda lineal")
    p.add_argument("--dry-run", action="store_true", help="lista las órdenes; no toca SAP ni Drive")
    p.add_argument("--no-guardar-sap", action="store_true",
                   help="arma la primera orden en IW31 (o, si no hay, acepta el primer ARME "
                        "existente en IW32) y sale SIN grabar (calibración)")
    p.add_argument("--limit", type=int, default=None, help="máximo de órdenes a crear")
    p.add_argument("--fila", type=int, default=None, help="sólo la orden que contiene esa fila")
    p.add_argument("--seguir-en-error", action="store_true", help="no cortar al primer error")
    p.add_argument("--primera-real", action="store_true",
                   help="con --fila: acepta ese ARME existente aunque "
                        "ACEPTAR_EXISTENTES_HABILITADO sea False (con el OK de Jonathan)")
    args = p.parse_args()
    if args.primera_real and args.fila is None:
        p.error("--primera-real va siempre con --fila")

    configurar_logging()
    inicio = datetime.now()
    modo = " (DRY-RUN)" if args.dry_run else " (SIN GRABAR)" if args.no_guardar_sap else ""
    logger.info("=" * 60)
    logger.info(f"{FLUJO} — inicio {inicio:%Y-%m-%d %H:%M:%S}{modo}")

    try:
        ordenes, avisos, problemas = leer_ordenes()
    except Exception as e:
        logger.error(f"{FLUJO}: error leyendo el Drive: {e}", exc_info=True)
        return 1
    if problemas:
        _estructura.reportar_estructura(problemas, FLUJO, logger)
        return 2

    aceptadas = _leer_aceptadas()
    try:
        existentes, avisos_ex, problemas_ex = leer_ordenes_existentes()
    except Exception as e:
        logger.error(f"{FLUJO}: error leyendo el Drive (órdenes que ya existen): {e}", exc_info=True)
        return 1
    if problemas_ex:
        _estructura.reportar_estructura(problemas_ex, FLUJO, logger)
        return 2
    avisos = avisos + avisos_ex

    for a in avisos:
        logger.warning(a)

    registro = _leer_registro()
    if not args.no_guardar_sap and any(d.get("arre") and not d.get("arme") for d in registro.values()):
        try:
            hoja = get_sheet()
            filas = hoja.get_all_values()
            if not args.dry_run:
                if completar_ordenes_sin_arme(registro, hoja, filas):
                    filas = hoja.get_all_values()
            for m in ordenes_sin_arme(registro, filas):
                logger.error(m)
            if not args.dry_run:
                _guardar_registro(registro)
        except Exception as e:
            logger.error(f"{FLUJO}: no pude leer el Drive para revisar las órdenes sin ARME: {e}")

    if not args.no_guardar_sap and not args.dry_run and registro:
        try:
            hoja = get_sheet()
            reverificadas = reverificar_sin_estado(registro, hoja, hoja.get_all_values())
            if reverificadas:
                _guardar_historial(inicio, reverificadas, [])
        except Exception as e:
            logger.error(f"{FLUJO}: no pude leer el Drive para volver a verificar las órdenes "
                         f"sin Estado SAP: {e}")

    skip = _cargar_skip()
    for o in [o for o in ordenes if _salteada(o, skip)]:
        logger.info(f"{o.ident()}: salteada por {SKIP_FILE}")
    ordenes = [o for o in ordenes if not _salteada(o, skip)]
    for o in [o for o in existentes if _salteada(o, skip) or f"arme:{o.arme}" in skip]:
        logger.info(f"{o.ident()}: salteada por {SKIP_FILE}")
    existentes = [o for o in existentes if not (_salteada(o, skip) or f"arme:{o.arme}" in skip)]
    if args.fila is not None:
        ordenes = [o for o in ordenes if any(f.row_index == args.fila for f in o.filas)]
        existentes = [o for o in existentes if any(f.row_index == args.fila for f in o.filas)]
    if args.limit:
        ordenes = ordenes[:args.limit]
        existentes = existentes[:args.limit]

    logger.info(f"{FLUJO}: {len(ordenes)} orden(es) a crear "
                f"({sum(len(o.filas) for o in ordenes)} árboles)")
    for o in ordenes:
        logger.info(f"  {_describir(o)}")
    logger.info(f"{FLUJO}: {len(existentes)} orden(es) que ya existen a aceptar")
    for o in existentes:
        logger.info(f"  {_describir_existente(o)}")

    if not args.dry_run and not args.no_guardar_sap:
        avisar_primera_orden(registro)       # reintento, si el envío anterior falló

    if args.dry_run or not (ordenes or existentes):
        if not ordenes and not existentes and not avisos:
            # 0 pendientes: la estructura ya se validó por nombre al leer.
            logger.info(f"{FLUJO}: 0 pendientes confirmado (headers verificados por nombre)")
        logger.info(f"{FLUJO}: fin{' (dry-run, no se tocó nada)' if args.dry_run else ''}")
        return 0

    if args.no_guardar_sap:
        if ordenes:
            import sap_poda_lineal as sap
            o = ordenes[0]
            logger.info(f"--- SIN GRABAR: {_describir(o)}")
            _, titulo = sap.crear_arre(o, guardar=False)
            logger.info(f"{FLUJO}: armada sin grabar ('{titulo}') — no se creó nada")
        else:
            import sap_poda_lineal_aceptar as sapa
            o = existentes[0]
            logger.info(f"--- SIN GRABAR: {_describir_existente(o)}")
            r = sapa.aceptar(o, guardar=False)
            logger.info(f"{FLUJO}: ARME {o.arme} -> {r} — no se grabó nada")
        return 0

    sheet = get_sheet()
    ok, errores, ya = [], [], []
    from pausa_entre_casos import entre_casos
    for o in entre_casos(ordenes):
        logger.info(f"--- {_describir(o)}")
        try:
            r = procesar_orden(o, sheet, registro)
            ok.append(r)
            logger.info(f"{o.ident()}: OK — orden {r['arre']} / ARME {r['arme']} aceptado")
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

    if existentes and (not errores or args.seguir_en_error):
        ok2, ya, err2 = aceptar_existentes(existentes, sheet, aceptadas, args.seguir_en_error,
                                          habilitado=ACEPTAR_EXISTENTES_HABILITADO or args.primera_real)
        ok += ok2
        errores += err2

    try:
        from sap_client import _get_session, _reset_a_menu_principal
        _reset_a_menu_principal(_get_session())
    except Exception:
        pass
    _guardar_historial(inicio, ok, errores, ya)
    avisar_primera_orden(registro)
    logger.info(f"Resumen {FLUJO}: {len(ok)} órdenes OK ({len(ordenes)} a crear, "
                f"{len(existentes)} existentes a aceptar; {len(ya)} ya estaban aceptadas), "
                f"{len(errores)} con error")
    return 0 if not errores else 3


if __name__ == "__main__":
    sys.exit(main())
