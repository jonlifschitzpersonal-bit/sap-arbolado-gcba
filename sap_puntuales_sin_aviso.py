"""
=============================================================================
FLUJO PUNTUALES SIN AVISO (fenómeno del Niño) — NO MEZCLAR CON PUNTUALES
=============================================================================

Motor SAP del flujo. Crea la orden SIN aviso y la deja aceptada:

  1. IW31 — ARRE desde cero (Guido, 24/11/2026):
       clase ARRE · ubicación técnica B-VP · título = col A + " PPU"
       Cl.actv.PM = PPU · sin criticidad ni prestación (no hay aviso)
     Las posiciones van como en puntuales (`sap_client`): claves U de cada fila,
     después las V, duración 1; ampliación ARB-DG con especie + altura en cada U;
     Emplaz.: emplazamiento 0022, área de empresa C14 y campo clasif. con el mes.
     Status VERI -> PROG.
  2. IW36 — ARME con referencia a la ARRE: Cl.actv.PM = PPU, grupo plan AR3,
     responsable AR-MA-14, status INIC -> EJEC -> TFIN -> ACEP, liberar, grabar.
  3. Verificar releyendo en IW33 las dos órdenes antes de dar nada por bueno.

La mecánica SAP (IDs, status con scroll hasta ACEP, emplazamiento, verificación)
es la ya calibrada en puntuales y en "Plantaciones" (`sap_aceptar_plantaciones`);
los VALORES de negocio son de este flujo y están acá abajo.
"""

from __future__ import annotations

import logging
import time

from drive_client import Aviso
from sap_client import (
    _get_session, _ir_a_transaccion, _reset_a_menu_principal, _enter, _guardar,
    _pausa, _escribir_campo, _leer_campo, _barra_estado, _tipo_barra,
    _confirmar_advertencias, _descartar_popup_cambios, _extraer_numero_orden,
    _fijar_status_orden, _manejar_popup_texto_estandar, _seleccionar_tab,
    _escribir_titulo_con_sufijo, _ir_a_pestana_oper, _cargar_operaciones,
    _procesar_ampliacion_emplazamiento, _dump_arbol_wnd,
    TABLA_OPER, COL_CLAVE, PAUSA, PAUSA_L, VKEY_ENTER,
)
from sap_aceptar_plantaciones import (
    _fijar_status_orden_scroll, _asegurar_emplazamiento, _buscar_control,
    _leer_status_usuario, _fechas_mes_actual, _mes_anio_actual,
    ID_IW31_CLASE_ORDEN, ID_IW31_UBICACION_TEC, ID_IW31_UBICACION_TEC_ALT,
    HEADER_BASE, KOPF_BASE, ID_AUFNR_LECTURA,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Valores de negocio (Guido, 24/11/2026, salvo donde se indica)
# ---------------------------------------------------------------------------
CLASE_ORDEN_ARRE = "ARRE"
CLASE_ORDEN_ARME = "ARME"
UBICACION_TECNICA = "B-VP"
SUFIJO_TITULO = " PPU"
CL_ACTV_PM = "PPU"            # "la clave de actividad siempre va a ser PPU"
GRUPO_PLAN_ARME = "AR3"       # "modificar el GRP.PLAN a AR3"
STATUS_ARME = ["EJEC", "TFIN", "ACEP"]

# Guido describió el flujo como el de puntuales MENOS lo que da el aviso
# (criticidad, prestación) y con el ARME llevado hasta ACEP y pasado a AR3
# ("modificar el grupo planificador": en puntuales el ARME va en ARC). Lo que no
# nombró queda como en puntuales: posiciones U/V, especie y altura, emplazamiento,
# ARRE VERI -> PROG, ARME liberado. El grupo plan de la ARRE es el de toda orden
# de puntuales (ARP, leído en IW33 sobre 408394013 y 408360464 el 24/11/2026);
# allá lo hereda del aviso y acá, sin aviso, se escribe.
GRUPO_PLAN_ARRE = "ARP"
PUESTO_RESPONSABLE = "C14-0001"
RESPONSABLE_ARME = "AR-MA-14"

# Pestaña Emplaz. (Guido, 24/11/2026, al revisar la orden de prueba 408397018):
# con la ubicación B-VP y sin aviso estos dos vienen VACÍOS — igual que en
# reposiciones (calibrado 10/08/2026) — y hay que escribirlos.
EMPLAZAMIENTO = "0022"        # ILOA-STORT
AREA_EMPRESA = "C14"          # ILOA-BEBER
CAMPOS_EMPLAZ = (("emplazamiento", "ctxtILOA-STORT", EMPLAZAMIENTO),
                 ("área de empresa", "ctxtILOA-BEBER", AREA_EMPRESA))


class OrdenNoCreada(Exception):
    """Falló ANTES de grabar (o SAP rechazó el Grabar): no hay orden que recordar."""


class OrdenIncierta(Exception):
    """Se cortó grabando o grabó sin devolver número: la ARRE PUEDE existir.

    Sin aviso no hay nada en SAP que frene una segunda orden para las mismas
    filas (en puntuales lo frena el aviso), así que el grupo queda trabado en la
    memoria del flujo hasta que alguien verifique en SAP. 04/12/2026: la VPN se
    cayó a las 13:18 justo en el Grabar de un ARME; en el de una ARRE, la
    corrida siguiente habría creado otra.
    """


def _texto_sap(session) -> str:
    return f"[{_tipo_barra(session)}] '{_barra_estado(session)}'"


# ---------------------------------------------------------------------------
# 1. ARRE por IW31
# ---------------------------------------------------------------------------

def _completar_emplazamiento_area(session) -> None:
    """Emplaz.: emplazamiento 0022 y área de empresa C14, sólo si están vacíos.

    Si vienen con otro valor se respeta y se avisa: la verificación en IW33 lo
    marca como problema y la corrida frena antes de seguir.
    """
    if not _seleccionar_tab(session, "tabpILOA"):
        raise RuntimeError("no se pudo abrir la pestaña Emplaz.")
    _confirmar_advertencias(session)
    for nombre, cid, valor in CAMPOS_EMPLAZ:
        ctrl = _buscar_control(session, cid)
        if ctrl is None:
            raise RuntimeError(f"Emplaz.: no se encontró el control de {nombre} ({cid})")
        actual = ctrl.Text.strip()
        if not actual:
            ctrl.Text = valor
            _pausa(0.2)
            logger.info(f"Emplaz.: {nombre} = {valor}")
        elif actual.upper() != valor:
            logger.warning(f"Emplaz.: {nombre} ya venía en '{actual}' (se esperaba {valor})")


def _completar_cabecera(session, fecha_ini: str, fecha_fin: str) -> None:
    campos = (("ctxtCAUFVD-ILART", CL_ACTV_PM), ("ctxtCAUFVD-INGPR", GRUPO_PLAN_ARRE),
              ("ctxtCAUFVD-VAPLZ", PUESTO_RESPONSABLE))
    for nombre, valor in campos:
        try:
            session.findById(f"{HEADER_BASE}/subHEADER:SAPLCOIH:0154/{nombre}").Text = valor
            _pausa(0.2)
        except Exception as e:
            raise RuntimeError(f"IW31: no se pudo escribir {nombre} = {valor} ({e})") from e
    try:
        session.findById(f"{HEADER_BASE}/subTERM:SAPLCOIH:7300/ctxtCAUFVD-GSTRP").Text = fecha_ini
        session.findById(f"{HEADER_BASE}/subTERM:SAPLCOIH:7300/ctxtCAUFVD-GLTRP").Text = fecha_fin
        _pausa(0.2)
    except Exception as e:
        raise RuntimeError(f"IW31: no se pudieron escribir las fechas ({e})") from e
    session.findById("wnd[0]").sendVKey(VKEY_ENTER)
    _pausa(PAUSA_L)
    _confirmar_advertencias(session)
    _descartar_popup_cambios(session)


def crear_arre(aviso: Aviso, titulo_base: str,
               periodo_orden: tuple[str, str, str] | None = None) -> tuple[str, str]:
    """Crea la ARRE en IW31. Devuelve (nº de orden, título escrito).

    `periodo_orden` = (fecha_ini, fecha_fin, 'MM/AAAA') del mes de liquidación de la
    fila (`GrupoSinAviso.periodo`). Sin él, el mes en curso. Jonathan, 04/12/2026:
    una fila de noviembre cargada en diciembre lleva noviembre.

    Levanta `OrdenNoCreada` si falló antes de grabar y `OrdenIncierta` si se
    cortó grabando: quien llama decide distinto en cada caso.
    """
    paso = {"grabando": False}
    try:
        return _crear_arre(aviso, titulo_base, periodo_orden, paso)
    except (OrdenNoCreada, OrdenIncierta):
        raise
    except Exception as e:
        if paso["grabando"]:
            raise OrdenIncierta(f"IW31 se cortó grabando la ARRE: {e}") from e
        raise OrdenNoCreada(f"IW31 no llegó a grabar: {e}") from e


def _crear_arre(aviso: Aviso, titulo_base: str,
                periodo_orden: tuple[str, str, str] | None, paso: dict) -> tuple[str, str]:
    session = _get_session()
    if periodo_orden:
        fecha_ini, fecha_fin, periodo = periodo_orden
    else:
        (fecha_ini, fecha_fin), periodo = _fechas_mes_actual(), _mes_anio_actual()
    logger.info(f"IW31: período de la orden {periodo} ({fecha_ini} a {fecha_fin})")

    _reset_a_menu_principal(session)
    _ir_a_transaccion(session, "IW31")
    _escribir_campo(session, ID_IW31_CLASE_ORDEN, CLASE_ORDEN_ARRE)
    for path in (ID_IW31_UBICACION_TEC, ID_IW31_UBICACION_TEC_ALT):
        try:
            _escribir_campo(session, path, UBICACION_TECNICA)
            break
        except Exception:
            continue
    else:
        _dump_arbol_wnd(session, "wnd[0]", "_sin_aviso_iw31_acceso_dump.txt")
        raise RuntimeError("IW31: no se encontró el campo de ubicación técnica")
    _enter(session, 1)
    _pausa(PAUSA_L)
    _confirmar_advertencias(session)
    _descartar_popup_cambios(session)

    # Si no entramos a la orden nueva, cortar antes de escribir nada.
    try:
        session.findById(f"{KOPF_BASE}/txtCAUFVD-KTEXT")
    except Exception:
        texto = _texto_sap(session)
        _reset_a_menu_principal(session)
        raise RuntimeError(f"IW31 no abrió la orden nueva. SAP dice: {texto}")

    titulo = _escribir_titulo_con_sufijo(
        session, f"{KOPF_BASE}/txtCAUFVD-KTEXT", titulo_base, SUFIJO_TITULO)
    _completar_cabecera(session, fecha_ini, fecha_fin)

    _ir_a_pestana_oper(session)
    _cargar_operaciones(session, aviso)
    _procesar_ampliacion_emplazamiento(session, aviso, periodo)
    _completar_emplazamiento_area(session)

    _seleccionar_tab(session, "tabpIHKZ")
    _fijar_status_orden(session, "VERI")
    _fijar_status_orden(session, "PROG")

    numero = _leer_campo(session, ID_AUFNR_LECTURA).strip()
    paso["grabando"] = True          # desde acá, un corte puede dejar la ARRE grabada
    _guardar(session)
    barra = _texto_sap(session)
    logger.info(f"IW31: tras grabar -> {barra}")
    if not numero or numero.startswith("%"):
        numero = _extraer_numero_orden(_barra_estado(session))
    if not numero:
        rechazo = _tipo_barra(session) in ("E", "A")
        _reset_a_menu_principal(session)
        if rechazo:                  # SAP rechazó el Grabar: no quedó nada
            raise OrdenNoCreada(f"IW31 rechazó el grabado. SAP dice: {barra}")
        raise OrdenIncierta(f"IW31 grabó sin devolver nº de orden. SAP dice: {barra}")
    logger.info(f"IW31: ARRE creada = {numero} ('{titulo}')")
    return numero, titulo


# ---------------------------------------------------------------------------
# 2. ARME por IW36, aceptado
# ---------------------------------------------------------------------------

def crear_arme_aceptado(numero_orden: str, titulo: str, periodo: str | None = None) -> str:
    """Crea el ARME de `numero_orden` y lo pasa a ACEP. Devuelve el nº o ''.

    `periodo` ('MM/AAAA'): el de la ARRE. Sólo se escribe si el ARME no lo heredó.
    """
    session = _get_session()
    _reset_a_menu_principal(session)
    _ir_a_transaccion(session, "IW36")
    session.findById("wnd[0]/usr/ctxtAUFPAR-PM_AUFART").Text = CLASE_ORDEN_ARME
    session.findById("wnd[0]/usr/ctxtCAUFVD-MAUFNR").Text = numero_orden
    try:
        session.findById("wnd[0]/usr/ctxtRC62C-REFNR").Text = numero_orden
    except Exception:
        pass
    _enter(session, 1)
    _pausa(PAUSA_L)
    _manejar_popup_texto_estandar(session)

    header = f"{HEADER_BASE}/subHEADER:SAPLCOIH:0154"
    try:
        base, suf = titulo, ""
        if titulo.upper().endswith(SUFIJO_TITULO):
            base, suf = titulo[:-len(SUFIJO_TITULO)], SUFIJO_TITULO
        _escribir_titulo_con_sufijo(session, f"{KOPF_BASE}/txtCAUFVD-KTEXT", base, suf)
    except Exception as e:
        logger.warning(f"IW36: no se pudo escribir el título del ARME: {e}")
    for nombre, valor in (("ctxtCAUFVD-ILART", CL_ACTV_PM),
                          ("ctxtCAUFVD-INGPR", GRUPO_PLAN_ARME),
                          ("ctxtCAUFVD-VAPLZ", RESPONSABLE_ARME)):
        try:
            session.findById(f"{header}/{nombre}").Text = valor
            _pausa(0.2)
        except Exception as e:
            logger.warning(f"IW36: no se pudo escribir {nombre} = {valor}: {e}")
    _enter(session, 1)
    _confirmar_advertencias(session)
    _manejar_popup_texto_estandar(session)

    _asegurar_emplazamiento(session, periodo or _mes_anio_actual())
    try:
        _completar_emplazamiento_area(session)   # se heredan de la ARRE; por las dudas
    except Exception as e:
        logger.warning(f"ARME de {numero_orden}: {e}")

    _fijar_status_orden_scroll(session, "INIC")
    for codigo in STATUS_ARME:
        if not _fijar_status_orden_scroll(session, codigo):
            logger.warning(f"ARME de {numero_orden}: no se pudo fijar el status {codigo}")

    try:
        session.findById("wnd[0]/mbar/menu[0]/menu[9]/menu[1]").Select()   # Orden > Liberar
        _pausa(PAUSA_L)
    except Exception as e:
        logger.warning(f"ARME de {numero_orden}: no se pudo liberar por menú: {e}")
    try:
        session.findById("wnd[1]").sendVKey(VKEY_ENTER)
        _pausa(PAUSA)
    except Exception:
        pass

    _guardar(session)
    barra = _barra_estado(session)
    logger.info(f"IW36: tras grabar -> {_texto_sap(session)}")
    numero_arme = _extraer_numero_orden(barra)
    if not numero_arme:
        logger.error(f"IW36 no devolvió nº de ARME para la orden {numero_orden}. SAP dice: '{barra}'")
        return ""
    if numero_arme == numero_orden:
        logger.error(f"IW36: el nº leído es el de la orden madre ({numero_orden}) — "
                     "IW36 no abrió la pantalla del ARME")
        return ""
    return numero_arme


# ---------------------------------------------------------------------------
# 3. Verificación releyendo (IW33, sólo visualizar)
# ---------------------------------------------------------------------------

def leer_orden(numero: str) -> dict:
    """Lee en IW33 clase, título, status de usuario, grupo plan y claves de Oper."""
    session = _get_session()
    _reset_a_menu_principal(session)
    _ir_a_transaccion(session, "IW33")
    for cid in ("wnd[0]/usr/ctxtCAUFVD-AUFNR", "wnd[0]/usr/txtCAUFVD-AUFNR"):
        try:
            session.findById(cid).Text = numero
            break
        except Exception:
            continue
    _enter(session, 1)
    _pausa(PAUSA_L)

    def txt(nombre: str) -> str:
        c = _buscar_control(session, nombre)
        try:
            return c.Text.strip() if c is not None else ""
        except Exception:
            return ""

    datos = {
        "aufnr": txt("txtCAUFVD-AUFNR").lstrip("0"),
        "clase": txt("ctxtCAUFVD-AUART"),
        "titulo": txt("txtCAUFVD-KTEXT"),
        "status": _leer_status_usuario(session),
        "ingpr": txt("ctxtCAUFVD-INGPR"),
        "ilart": txt("ctxtCAUFVD-ILART"),
        "claves": [],
    }
    if _seleccionar_tab(session, "tabpILOA"):
        _pausa(PAUSA)
        for _, cid, _ in CAMPOS_EMPLAZ:
            datos[cid.split("-", 1)[1].lower()] = txt(cid)     # stort, beber
    if _seleccionar_tab(session, "tabpVGUE"):
        _pausa(PAUSA)
        for fila in range(12):
            try:
                clave = session.findById(f"{TABLA_OPER}/{COL_CLAVE.format(fila=fila)}").Text.strip()
            except Exception:
                break
            if not clave or clave.startswith("_"):
                break
            datos["claves"].append(clave)
    _reset_a_menu_principal(session)
    return datos


def verificar_arre(numero: str, aviso: Aviso) -> list[str]:
    """Problemas de la ARRE releída ([] = quedó como se cargó)."""
    d = leer_orden(numero)
    logger.info(f"Verificación ARRE {numero}: {d}")
    esperadas = ([p.clave_poda for p in aviso.posiciones]
                 + [p.clave_retiro for p in aviso.posiciones])
    problemas = []
    if d["aufnr"] != numero.lstrip("0"):
        problemas.append(f"IW33 no abrió la orden {numero}")
        return problemas
    if d["clase"] != CLASE_ORDEN_ARRE:
        problemas.append(f"clase '{d['clase']}' en vez de {CLASE_ORDEN_ARRE}")
    if not d["titulo"].upper().endswith(SUFIJO_TITULO.strip()):
        problemas.append(f"título '{d['titulo']}' sin {SUFIJO_TITULO.strip()}")
    if d["ilart"] != CL_ACTV_PM:
        problemas.append(f"Cl.actv.PM '{d['ilart']}' en vez de {CL_ACTV_PM}")
    if [c.upper() for c in d["claves"]] != [c.upper() for c in esperadas]:
        problemas.append(f"claves de Oper {d['claves']} en vez de {esperadas}")
    return problemas + _problemas_emplaz(d)


def _problemas_emplaz(d: dict) -> list[str]:
    return [f"{nombre} '{d.get(cid.split('-', 1)[1].lower(), '')}' en vez de {valor}"
            for nombre, cid, valor in CAMPOS_EMPLAZ
            if d.get(cid.split("-", 1)[1].lower(), "").upper() != valor]


def verificar_arme(numero_arme: str) -> list[str]:
    d = leer_orden(numero_arme)
    logger.info(f"Verificación ARME {numero_arme}: {d}")
    problemas = []
    if d["aufnr"] != numero_arme.lstrip("0"):
        return [f"IW33 no abrió el ARME {numero_arme}"]
    if d["clase"] != CLASE_ORDEN_ARME:
        problemas.append(f"clase '{d['clase']}' en vez de {CLASE_ORDEN_ARME}")
    if "ACEP" not in d["status"].upper():
        problemas.append(f"status '{d['status']}', no ACEP")
    if d["ingpr"] != GRUPO_PLAN_ARME:
        problemas.append(f"grupo plan '{d['ingpr']}' en vez de {GRUPO_PLAN_ARME}")
    return problemas + _problemas_emplaz(d)
