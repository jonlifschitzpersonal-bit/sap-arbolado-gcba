"""
=============================================================================
PUNTUALES ACEPTADOS, 2ª mitad: ACEPTAR LA ORDEN QUE YA EXISTE
=============================================================================

Alexis, WhatsApp 18/12/2026 (CABELLO 3914): "una vez que se genera la orden, se
manda a hacer, una vez que se hace se coloca el mes de liquidación DICIEMBRE y ahí
hay que pasarlo a REOK". O sea: lo normal es que el mes llegue DESPUÉS de la orden,
con la fila ya en PROG. `main_puntuales_aceptados.py` sólo miraba filas en INIC.

Toma los reclamos con orden y ARME, en PROG, con el mismo mes de liquidación en
todas sus filas (en curso o anterior, como el resto del flujo). NO crea órdenes:

  1. IW33 sobre el ARME: tiene que ser ARME, estar en EJEC/TFIN y tener EXACTAMENTE
     las claves de la planilla. Hasta el 18/12/2026 la 2ª/3ª posición
     agregada después iba sólo a la ARRE: aceptar el ARME sin ellas liquida trabajo
     de menos, y después no se puede agregar.
  2. IW32: ARC -> AR3, campo clasif. = mes de la fila, EJEC -> TFIN -> ACEP, grabar.
     Es la misma mecánica de la aceptación de extracciones y se usa la de ahí.
  3. Releer en IW33 y recién entonces REOK en la col E, por contenido (reclamo +
     ARME + PROG), nunca por nº de fila.
"""
from __future__ import annotations

import logging
from collections import Counter
from dataclasses import dataclass

import drive_client as dc

logger = logging.getLogger(__name__)

ESTADO_CARGADA, ESTADO_FINAL = "PROG", "REOK"
GRUPO_PLAN_ARME = "AR3"
# El lector de Oper ve una ventana de 22 filas: con más, no se puede asegurar que
# se haya leído todo (ver SOLUCIONES_CONOCIDAS, ARME 408409467).
MAX_OPERACIONES = 20


@dataclass
class OrdenExistente:
    aviso: dc.Aviso          # todas las filas del reclamo que tienen orden
    orden: str
    arme: str

    @property
    def mes(self) -> str:
        return self.aviso.posiciones[0].mes_liquidacion

    @property
    def direccion(self) -> str:
        return next((p.direccion for p in self.aviso.posiciones if p.direccion), "")

    def ident(self) -> str:
        return (f"Fila {self.aviso.posiciones[0].row_index} "
                f"({self.direccion or 'sin direccion'} / {self.aviso.numero})")

    def claves(self) -> list[str]:
        return sorted(c.upper() for p in self.aviso.posiciones
                      for c in (p.clave_poda, p.clave_retiro))


# ---------------------------------------------------------------- planilla

def leer(all_rows: list[list[str]], blancas: set[int] | None,
         hoy=None) -> tuple[list[OrdenExistente], list[str]]:
    """(órdenes a aceptar, avisos para el PDF de Guido). No toca SAP ni el Drive."""
    data = all_rows[1:]
    if not dc.col_t_es_mes_de_liquidacion(all_rows):
        return [], []                      # el main ya frena con alerta de estructura
    grupos: dict[str, list[tuple[dict, str, str]]] = {}
    for i, row in enumerate(data):
        f = dc._parsear_fila(row, i + 2)
        if f is None or dc.es_condicion_no_se_carga(dc._normalizar(f["condicion_raw"])):
            continue
        orden, arme = (row[c].strip() if c < len(row) else "" for c in (dc.COL_C, dc.COL_D))
        grupos.setdefault(f["aviso"], []).append((f, orden, arme))

    listas, avisos = [], []
    for numero, filas in grupos.items():
        con_orden = [x for x in filas if x[1] or x[2]]
        if not any(f["estado"] == ESTADO_CARGADA for f, _, _ in con_orden):
            continue
        if not any(f["mes_liquidacion"] for f, _, _ in con_orden):
            continue                       # todavía no se ejecutó: es lo normal
        av = dc.Aviso(numero=numero, posiciones=[dc.Posicion(
            row_index=f["row_index"], aviso=numero, especie=f["especie"], altura=f["altura"],
            clave_poda=f["clave_poda"], clave_retiro=f["clave_retiro"],
            condicion=f["condicion_raw"], estado=f["estado"], direccion=f["direccion"],
            mes_liquidacion=f["mes_liquidacion"]) for f, _, _ in con_orden])
        o = OrdenExistente(av, con_orden[0][1], con_orden[0][2])
        motivo = _motivo_no_se_acepta(o, con_orden, data, blancas, hoy)
        if motivo:
            avisos.append(f"{o.ident()}: la orden {o.orden or '(sin número)'} no se pasa a "
                          f"{ESTADO_FINAL} porque {motivo}")
        else:
            listas.append(o)
    return listas, avisos


def _motivo_no_se_acepta(o: OrdenExistente, con_orden, data, blancas, hoy) -> str:
    """Qué hay que corregir en la planilla ('' = se puede aceptar)."""
    if len({(c, d) for _, c, d in con_orden}) > 1 or not o.orden or not o.arme:
        return ("sus filas no tienen todas el mismo número de orden y de ARME — hay que "
                "revisar las col C y D")
    otros = sorted({f["estado"] for f, _, _ in con_orden} - {ESTADO_CARGADA, ESTADO_FINAL})
    if otros:
        return (f"una de sus filas está en '{otros[0] or 'vacío'}' en la col E — hay que "
                f"ponerla en {ESTADO_CARGADA} o revisar ese caso")
    se_acepta, detalle = dc.clasificar_aceptacion(o.aviso, hoy)
    if detalle:
        return (f"el mes de liquidación no es el mismo en todas sus filas ({detalle}) — hay "
                f"que poner el mismo mes en todas")
    if not se_acepta:
        return (f"el mes de liquidación es '{o.mes}', que no es el mes en curso ni el "
                f"anterior — hay que corregir el mes o aceptarla a mano")
    faltan = dc.hermanas_sin_listo(o.aviso, data, blancas)
    # Las 2ª/3ª que SÍ tienen ESTADO pero no entraron a la orden (ej. les falta una clave).
    if not faltan:
        propias = {p.row_index for p in o.aviso.posiciones}
        faltan = [f["row_index"] for f in (dc._parsear_fila(r, i + 2) for i, r in enumerate(data))
                  if f and f["aviso"] == o.aviso.numero and f["row_index"] not in propias
                  and f["condicion"] in dc.ESTADOS_VALIDOS
                  and (blancas is None or f["row_index"] in blancas)]
    if faltan:
        return (f"el mismo reclamo tiene otra posición sin cargar (filas {faltan}) — una vez "
                f"aceptada no se le pueden sumar posiciones: hay que completar esa fila o "
                f"marcarla cancelada")
    sin_clave = [p.row_index for p in o.aviso.posiciones
                 if not p.clave_poda or not p.clave_retiro]
    if sin_clave:
        return f"falta una clave en las col V o W (filas {sin_clave}) — hay que completarla"
    return ""


def marcar_reok(sheet, o: OrdenExistente) -> list[int]:
    """REOK en la col E de las filas del reclamo con ESE ARME que siguen en PROG."""
    def buscar(rows, estado):
        return [i + 1 for i, r in enumerate(rows) if len(r) > dc.COL_E
                and dc._primer_aviso(r[dc.COL_B]) == o.aviso.numero
                and r[dc.COL_D].strip() == o.arme and r[dc.COL_E].strip() == estado]
    filas = buscar(sheet.get_all_values(), ESTADO_CARGADA)
    if filas:
        sheet.batch_update([{"range": f"E{n}", "values": [[ESTADO_FINAL]]} for n in filas])
    rows = sheet.get_all_values()
    if buscar(rows, ESTADO_CARGADA) or len(buscar(rows, ESTADO_FINAL)) < len(o.aviso.posiciones):
        raise RuntimeError(f"ARME {o.arme} aceptado en SAP pero no se pudo anotar "
                           f"{ESTADO_FINAL} en el Drive — anotarlo a mano")
    return filas


# ---------------------------------------------------------------- SAP

def problemas_arme(d: dict, o: OrdenExistente) -> list[str]:
    """Lo que impide tocar el ARME leído ([] = se puede). Sin SAP: se testea."""
    if d.get("aufnr") != o.arme.lstrip("0"):
        return [f"IW33 no abrió el ARME {o.arme}"]
    if d.get("clase") != "ARME":
        return [f"la orden {o.arme} es clase '{d.get('clase')}', no ARME"]
    ops = [c.upper() for _, c, _ in d.get("operaciones", [])]
    if not ops:
        return ["no se pudieron leer sus operaciones"]
    if len(ops) > MAX_OPERACIONES:
        return [f"tiene {len(ops)} operaciones y no se puede asegurar que se leyeran todas"]
    en_sap, en_planilla = Counter(ops), Counter(o.claves())
    if en_sap != en_planilla:
        faltan = sorted((en_planilla - en_sap).elements())
        sobran = sorted((en_sap - en_planilla).elements())
        return ["el ARME no tiene las mismas posiciones que la planilla"
                + (f", le faltan {', '.join(faltan)}" if faltan else "")
                + (f", le sobran {', '.join(sobran)}" if sobran else "")]
    return []


def problemas_aceptado(d: dict, o: OrdenExistente, periodo: str) -> list[str]:
    """Lo que no quedó bien en un ARME ya aceptado ([] = OK)."""
    p = problemas_arme(d, o)
    if "ACEP" not in d.get("status", "").upper():
        p.append(f"status '{d.get('status')}', no ACEP")
    if d.get("ingpr") != GRUPO_PLAN_ARME:
        p.append(f"grupo plan '{d.get('ingpr')}' en vez de {GRUPO_PLAN_ARME}")
    if d.get("eqfnr") != periodo:
        p.append(f"campo clasif. '{d.get('eqfnr')}' en vez de {periodo}")
    return p


def aceptar(o: OrdenExistente) -> str:
    """Deja el ARME en ACEP. "aceptado" o "ya_aceptado"; levanta si no se puede."""
    import sap_aceptar_extracciones as s
    from puntuales_sin_aviso_client import periodo_de
    periodo = periodo_de(o.mes)[2]

    d = s.leer_arme(o.arme)                # IW33: no modifica nada
    logger.info(f"{o.ident()}: ARME {o.arme} antes: {d}")
    status = d.get("status", "").upper()
    if "ACEP" in status:
        # Lo aceptó una persona: se anota sólo si coincide, y no se le toca nada.
        problemas = problemas_arme(d, o)
        if problemas:
            raise RuntimeError(f"el ARME {o.arme} ya está aceptado en SAP pero "
                               f"{'; '.join(problemas)} — sigue sin marcar REOK; revisar a mano")
        return "ya_aceptado"
    problemas = problemas_arme(d, o)
    if not any(x in status for x in s.STATUS_ACEPTABLES):
        problemas.append(f"está en status '{status}' y se acepta desde EJEC")
    if problemas:
        raise RuntimeError(f"ARME {o.arme}: {'; '.join(problemas)} — no se acepta, sigue sin "
                           f"marcar REOK; revisar a mano")

    session = s._get_session()
    if not s._abrir_orden_iw32(session, o.arme):
        raise RuntimeError(f"IW32 no abrió el ARME {o.arme}. SAP dice: {s._texto_sap(session)}")
    try:
        s._escribir_grupo_plan(session)
        s._escribir_campo_clasif(session, periodo)
        s._seleccionar_tab(session, "tabpIHKZ")
        for codigo in s.STATUS_ACEPTAR:
            if codigo in status:
                continue
            if not s._fijar_status_orden_scroll(session, codigo):
                raise RuntimeError(f"no se pudo fijar el status {codigo}")
    except Exception:
        try:
            s.salir_sin_grabar(session)
        except Exception as e2:
            logger.error(f"ARME {o.arme}: no pude salir limpio sin grabar: {e2}")
        raise
    s._guardar(session)
    s._confirmar_advertencias(session)
    barra, rechazo = s._texto_sap(session), s._tipo_barra(session) in ("E", "A")
    logger.info(f"ARME {o.arme}: tras grabar -> {barra}")
    if rechazo:
        try:
            s.salir_sin_grabar(session)
        except Exception as e2:
            logger.error(f"ARME {o.arme}: no pude salir limpio sin grabar: {e2}")
        raise RuntimeError(f"SAP rechazó el grabado del ARME {o.arme}: {barra}")
    problemas = problemas_aceptado(s.leer_arme(o.arme), o, periodo)
    if problemas:
        raise RuntimeError(f"el ARME {o.arme} se grabó pero al releerlo {'; '.join(problemas)} "
                           f"— sigue sin marcar REOK; revisar a mano")
    return "aceptado"
