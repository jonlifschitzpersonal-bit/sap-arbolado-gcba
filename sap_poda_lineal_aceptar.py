"""
=============================================================================
ACEPTACIÓN DE ÓRDENES DE PODA LINEAL — RAMA "LA ORDEN YA EXISTE"
=============================================================================

Motor SAP de la segunda pasada de `main_poda_lineal.py`. No crea órdenes: abre
en IW32 el ARME que dejó la carga de órdenes (OPER) y lo acepta con lo
EJECUTADO. Paso a paso de Alexis (videollamada 22/12/2026, ARME 408386253 y
408388048 en pantalla, `docs/transcripcion-videollamada-guido.md` videollamada 7):

  1. IW32 sobre el ARME; grupo plan ARC -> AR3 ("modificás el ARC por el AR3").
  2. Oper: la orden queda IGUAL a la ejecución. "Tiene las claves cargadas,
     pero no están bien … cargarlas de nuevo. Una cosa es el relevamiento y otra
     la ejecución": las claves de la AE (en orden de fila) y después las de la
     AF, Dur. 1, Destinatario = la chapa de la col C en las de poda ("eso
     siempre"), y lo que sobra SE BORRA.
  3. Emplaz.: campo clasif. = el mes que se liquida.
  4. Status -> TFIN -> ACEP; "liberás si no está liberada"; grabar.
  5. Releer en IW33: ACEP, AR3, campo clasif. y TODAS las operaciones.

Antes de tocar nada: ARME ya ACEP -> no se toca, pero se comparan sus claves con
las del Drive (Alexis, 23/12/2026: "verificar que coincidan todas las claves
modelos volcadas con el mes"): iguales -> "ya_aceptado"; si no -> `NoSeAcepta`
con la diferencia; status fuera
de EJEC/TFIN o clase que no es ARME -> `NoSeAcepta` (dato para Guido, SAP sin
tocar). Si hay que borrar operaciones y el botón de borrar de IW32 no está
calibrado (`sap_aceptar_extracciones.BTN_BORRAR_OPERACION`), no se toca y es
falla nuestra (Telegram). La ampliación no se carga (Alexis, 23/12/2026).
"""

from __future__ import annotations

import logging
from collections import Counter

import sap_aceptar_extracciones as ext
from poda_lineal_client import OrdenExistente
from sap_client import (
    _get_session, _guardar, _pausa, _tipo_barra, _confirmar_advertencias,
    _seleccionar_tab, _ir_a_pestana_oper, PAUSA, PAUSA_L,
)
from sap_aceptar_plantaciones import (
    _fijar_status_orden_scroll, _buscar_control, _leer_status_usuario, _abrir_orden_iw32,
)
from sap_poda_lineal import (
    salir_sin_grabar, _texto_sap, _llevar_a_la_vista, _tabla, columnas_oper,
    leer_operaciones, leer_orden, operaciones_de, _validar_operaciones,
    GRUPO_PLAN_ARME, SUFIJO_TITULO,
)

logger = logging.getLogger(__name__)

STATUS_ACEPTAR = ["TFIN", "ACEP"]
STATUS_ACEPTABLES = ("EJEC", "TFIN")


class NoSeAcepta(Exception):
    """El ARME no está en condiciones de aceptarse. Dato para Guido (PDF); SAP no
    se tocó."""


def esperadas(orden: OrdenExistente) -> list[tuple[str, str]]:
    return [(c.upper(), d) for c, d in operaciones_de(orden)]


def plan_oper(actuales: list[tuple[str, str]], quiero: list[tuple[str, str]]
              ) -> tuple[list[int], int]:
    """(índices a escribir, cuántas sobran al final). Sin SAP: se testea."""
    escribir = [i for i, q in enumerate(quiero) if i >= len(actuales) or actuales[i] != q]
    return escribir, max(0, len(actuales) - len(quiero))


def _escribir_filas(session, quiero: list[tuple[str, str]], indices: list[int]) -> None:
    """Escribe clave, Dur. 1 y destinatario (también vacío: una fila que pasa de
    poda a retiro no puede quedarse con la chapa) en `indices`, de a ventana."""
    if not indices:
        return
    _ir_a_pestana_oper(session)
    cols = columnas_oper(_tabla(session))
    pendientes = list(indices)
    while pendientes:
        t, _ = _llevar_a_la_vista(session, pendientes[0])
        base, vis = t.VerticalScrollbar.Position, t.VisibleRowCount
        tanda = [i for i in pendientes if base <= i < base + vis]
        for i in tanda:
            clave, dest = quiero[i]
            rel = i - base
            try:
                if t.GetCell(rel, cols["clave"]).Text.strip().upper() != clave:
                    t.GetCell(rel, cols["clave"]).Text = clave
                t.GetCell(rel, cols["duracion"]).Text = "1"
                t.GetCell(rel, cols["destinatario"]).Text = dest
            except Exception as e:
                raise RuntimeError(f"tabla Oper: no se pudo escribir la operación {i + 1} "
                                   f"({clave}): {e}") from e
            _pausa(0.15)
        _validar_operaciones(session, n_popups=len(tanda) + 2)
        pendientes = [i for i in pendientes if i not in tanda]


def _borrar_sobrantes(session, n_quiero: int, n_sobran: int) -> None:
    """Borra las últimas `n_sobran` operaciones, de abajo hacia arriba."""
    if not n_sobran:
        return
    if ext.BTN_BORRAR_OPERACION is None:
        raise RuntimeError(f"hay que borrar {n_sobran} operación(es) y el botón de borrar "
                           f"operación de IW32 todavía no está calibrado")
    for i in range(n_quiero + n_sobran - 1, n_quiero - 1, -1):
        t, _ = _llevar_a_la_vista(session, i)
        t.GetAbsoluteRow(i).Selected = True
        _pausa(PAUSA)
        session.findById(ext.BTN_BORRAR_OPERACION).press()
        _pausa(PAUSA_L)
        try:
            wnd = session.findById("wnd[1]")
        except Exception:
            wnd = None
        if wnd is not None:
            texto = ext._norm(wnd.Text)
            if "borr" not in texto and "elimin" not in texto:
                wnd.sendVKey(12)
                raise RuntimeError(f"Oper: al borrar la operación {i + 1} SAP preguntó "
                                   f"'{wnd.Text}' — cancelé")
            wnd.sendVKey(0)
            _pausa(PAUSA)
        _confirmar_advertencias(session)
        if _tipo_barra(session) in ("E", "A"):
            raise RuntimeError(f"SAP no dejó borrar la operación {i + 1}: {_texto_sap(session)}")
    logger.info(f"Oper: borradas {n_sobran} operaciones sobrantes")


def _liberar_si_falta(session) -> None:
    sist = _buscar_control(session, "txtCAUFVD-STTXT")
    try:
        texto = sist.Text.upper() if sist is not None else ""
    except Exception:
        texto = ""
    if "LIB" in texto.split() or "LIB." in texto.split():
        return
    logger.info(f"ARME sin liberar (status de sistema '{texto}'): Orden > Liberar")
    session.findById("wnd[0]/mbar/menu[0]/menu[9]/menu[1]").Select()
    _pausa(PAUSA_L)
    try:
        session.findById("wnd[1]").sendVKey(0)
        _pausa(PAUSA)
    except Exception:
        pass
    _confirmar_advertencias(session)


def problemas_aceptado(d: dict, orden: OrdenExistente) -> list[str]:
    """Lo que no quedó como se aceptó ([] = OK). Sin SAP: se testea."""
    periodo = orden.periodo()[2]
    problemas = []
    if d.get("aufnr") != orden.arme.lstrip("0"):
        return [f"IW33 no abrió el ARME {orden.arme}"]
    if d.get("clase") != "ARME":
        problemas.append(f"clase '{d.get('clase')}' en vez de ARME")
    if "ACEP" not in d.get("status", "").upper().split():
        problemas.append(f"status '{d.get('status')}', no ACEP")
    if d.get("ingpr") != GRUPO_PLAN_ARME:
        problemas.append(f"grupo plan '{d.get('ingpr')}' en vez de {GRUPO_PLAN_ARME}")
    if d.get("eqfnr") != periodo:
        problemas.append(f"campo clasif. '{d.get('eqfnr')}' en vez de {periodo}")
    if d.get("lectura_incompleta"):
        problemas.append(f"no se pudieron releer todas las operaciones "
                         f"({d['lectura_incompleta']}): no quiere decir que falten")
    elif d.get("operaciones") != esperadas(orden):
        problemas.append(f"operaciones {d.get('operaciones')} en vez de {esperadas(orden)}")
    return problemas


def aceptar(orden: OrdenExistente, guardar: bool = True) -> str:
    """Acepta el ARME. Devuelve "aceptado", "ya_aceptado" o "sin_grabar".

    Levanta `NoSeAcepta` (dato para Guido, SAP sin tocar) o cualquier otra
    excepción (falla nuestra). Con guardar=False hace todo y sale SIN grabar.
    """
    session = _get_session()
    periodo = orden.periodo()[2]
    quiero = esperadas(orden)
    if not _abrir_orden_iw32(session, orden.arme):
        raise RuntimeError(f"IW32 no abrió el ARME {orden.arme}. SAP dice: {_texto_sap(session)}")
    try:
        clase = _buscar_control(session, "ctxtCAUFVD-AUART")
        clase = clase.Text.strip() if clase is not None else ""
        status = _leer_status_usuario(session).upper()
        logger.info(f"ARME {orden.arme}: clase {clase}, status '{status}'")
        if clase != "ARME":
            raise NoSeAcepta(f"la orden {orden.arme} de la col ARME es clase '{clase}', no ARME")
        if "ACEP" in status.split():
            salir_sin_grabar(session)
            return revisar(orden)
        if not any(s in status.split() for s in STATUS_ACEPTABLES):
            raise NoSeAcepta(f"el ARME {orden.arme} está en status '{status}' (se acepta desde "
                             f"EJEC) — revisar antes de aceptar")
        actuales = leer_operaciones(session)
        escribir, sobran = plan_oper(actuales, quiero)
        logger.info(f"ARME {orden.arme}: Oper actual {len(actuales)}, ejecución {len(quiero)} "
                    f"-> escribir {len(escribir)}, borrar {sobran}")
        if sobran and ext.BTN_BORRAR_OPERACION is None:
            raise RuntimeError(f"el ARME {orden.arme} tiene {sobran} operación(es) de más y el "
                               f"botón de borrar operación de IW32 todavía no está calibrado "
                               f"— no se toca")
    except Exception:
        try:
            salir_sin_grabar(session)
        except Exception as e2:
            logger.error(f"ARME {orden.arme}: no pude salir limpio sin grabar: {e2}")
        raise

    try:
        ext._escribir_grupo_plan(session)            # -> AR3, el mismo de este flujo
        _escribir_filas(session, quiero, escribir)
        _borrar_sobrantes(session, len(quiero), sobran)
        releidas = leer_operaciones(session)
        if releidas != quiero:
            raise RuntimeError(f"la Oper no quedó igual a la ejecución antes de grabar: "
                               f"{releidas} en vez de {quiero}")
        ext._escribir_campo_clasif(session, periodo)
        _seleccionar_tab(session, "tabpIHKZ")
        for codigo in STATUS_ACEPTAR:
            if not _fijar_status_orden_scroll(session, codigo):
                raise RuntimeError(f"no se pudo fijar el status {codigo}")
        _liberar_si_falta(session)
    except Exception:
        try:
            salir_sin_grabar(session)
        except Exception as e2:
            logger.error(f"ARME {orden.arme}: no pude salir limpio sin grabar: {e2}")
        raise

    if not guardar:
        logger.info(f"ARME {orden.arme}: SIN GRABAR — Oper igual a la ejecución, AR3, "
                    f"{periodo}, TFIN -> ACEP; salgo sin grabar")
        salir_sin_grabar(session)
        return "sin_grabar"

    _guardar(session)
    _confirmar_advertencias(session)
    barra = _texto_sap(session)
    logger.info(f"ARME {orden.arme}: tras grabar -> {barra}")
    if _tipo_barra(session) in ("E", "A"):
        try:
            salir_sin_grabar(session)
        except Exception:
            pass
        raise RuntimeError(f"SAP rechazó el grabado del ARME {orden.arme}: {barra}")

    problemas = problemas_aceptado(leer_orden(orden.arme), orden)
    if problemas:
        raise RuntimeError(f"el ARME {orden.arme} se grabó pero al releerlo "
                           f"{'; '.join(problemas)} — revisar a mano")
    return "aceptado"


def diferencia_claves(leidas: list[tuple[str, str]], orden: OrdenExistente) -> str:
    """'' si la orden tiene las mismas claves que el Drive (cantidad por cantidad). El
    orden de las filas y el destinatario no cuentan: las aceptadas a mano no los traen
    igual. Sin SAP: se testea."""
    sap = Counter(c.upper() for c, _ in leidas)
    drive = Counter(c.upper() for c in orden.operaciones())

    def lista(d: Counter) -> str:
        return ", ".join(f"{n} {c}" for c, n in sorted(d.items()))
    partes = []
    if drive - sap:
        partes.append(f"en la orden faltan {lista(drive - sap)}")
    if sap - drive:
        partes.append(f"en la orden sobran {lista(sap - drive)}")
    return " y ".join(partes)


def revisar(orden: OrdenExistente) -> str:
    """Sólo lectura (IW33). "pendiente" si no está ACEP; "ya_aceptado" si está ACEP con
    las claves del Drive; si está ACEP con otras, `NoSeAcepta` (PDF)."""
    d = leer_orden(orden.arme)
    if d.get("aufnr") != orden.arme.lstrip("0"):
        raise RuntimeError(f"IW33 no abrió el ARME {orden.arme}")
    if "ACEP" not in d.get("status", "").upper().split():
        logger.info(f"ARME {orden.arme}: status '{d.get('status')}', "
                    f"{diferencia_claves(d['operaciones'], orden) or 'claves iguales al Drive'}")
        return "pendiente"
    if d.get("lectura_incompleta") or not d["operaciones"]:
        raise RuntimeError(f"no se pudieron releer todas las operaciones del ARME {orden.arme} "
                           f"({d.get('lectura_incompleta') or 'tabla vacía'}): no quiere decir que falten")
    dif = diferencia_claves(d["operaciones"], orden)
    if dif:
        raise NoSeAcepta(f"la orden ya está aceptada en SAP y sus claves modelo no coinciden con "
                         f"las del Drive de {orden.mes}: {dif} — revisar cuál está bien")
    return "ya_aceptado"


__all__ = ["aceptar", "revisar", "diferencia_claves", "plan_oper", "problemas_aceptado", "esperadas",
           "NoSeAcepta", "SUFIJO_TITULO"]
