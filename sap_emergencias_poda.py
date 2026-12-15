"""
=============================================================================
FLUJO EMERGENCIAS DE PODA — NO MEZCLAR CON PODA LINEAL NI CON PUNTUALES
=============================================================================

Motor SAP del flujo. Crea la orden SIN aviso y la deja aceptada. Alexis
(15/12/2026): "es igual a cualquiera de los que creás la orden desde el IW31,
solamente cambia el puesto responsable [y] la clave de actividad". Valores
leídos de las capturas de la videollamada (orden de la reunión: ARRE 408407324,
ARME 408407325) — `docs/flujo-emergencias-poda.md`.

  1. IW31 — ARRE: clase ARRE · ubicación técnica B-VP
       título = calle + chapa + ubicación + " - EME PODA"
       Cl.actv.PM EME · grupo plan AR1 · responsable C14-0001
       fechas = primer y último día del MES DE LIQUIDACIÓN
     Oper: 0010 = clave de poda (col W), 0020 = clave de retiro (col X), dur. 1.
     Ampliación de la 0010: ARB-DG + especie (USR00) / altura (USR05) / DAP (USR04).
     Emplaz.: 0022 · C14 · campo clasif. = MM/AAAA del mes de liquidación.
     Status VERI -> PROG.
  2. IW36 — ARME: orden superior = modelo = ARRE · AR3 · AR-MA-14 · EME ·
     INIC -> EJEC -> TFIN -> ACEP · liberar · grabar.
  3. Verificar releyendo en IW33 las dos órdenes.

La mecánica (tabla Oper con scroll, salir sin grabar, status con scroll hasta
ACEP, emplazamiento) es la calibrada en poda lineal y en "Plantaciones"; acá
están los VALORES de este flujo.
"""

from __future__ import annotations

import logging

from emergencias_poda_client import FilaEmergencia
from sap_client import (
    _get_session, _ir_a_transaccion, _reset_a_menu_principal, _enter, _guardar,
    _pausa, _escribir_campo, _leer_campo, _barra_estado, _tipo_barra,
    _confirmar_advertencias, _descartar_popup_cambios, _extraer_numero_orden,
    _fijar_status_orden, _manejar_popup_texto_estandar, _seleccionar_tab,
    _escribir_titulo_con_sufijo, _ir_a_pestana_oper, _presionar_boton,
    _escribir_campo_ampliacion, _dump_arbol_wnd, TABLA_OPER, BTN_AMPLIACION,
    AMPLIACION_BASE, PAUSA, PAUSA_L, VKEY_ENTER,
)
from sap_aceptar_plantaciones import (
    _fijar_status_orden_scroll, _asegurar_emplazamiento, _buscar_control,
    _leer_status_usuario,
    ID_IW31_CLASE_ORDEN, ID_IW31_UBICACION_TEC, ID_IW31_UBICACION_TEC_ALT,
    HEADER_BASE, KOPF_BASE, ID_AUFNR_LECTURA,
)
from sap_poda_lineal import (
    escribir_operaciones, leer_operaciones, salir_sin_grabar, _texto_sap,
    KOPF_KTSCH_DETALLE, BTN_PRIMERA_OPERACION, BTN_VOLVER_A_OPERACIONES,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Valores de negocio (capturas de la videollamada del 15/12/2026)
# ---------------------------------------------------------------------------
CLASE_ORDEN_ARRE = "ARRE"
CLASE_ORDEN_ARME = "ARME"
UBICACION_TECNICA = "B-VP"
SUFIJO_TITULO = " - EME PODA"
CL_ACTV_PM = "EME"               # "Emergencias Desc…" (captura 12:05)
GRUPO_PLAN_ARRE = "AR1"
PUESTO_RESPONSABLE = "C14-0001"
GRUPO_PLAN_ARME = "AR3"          # "como directamente lo vas a aceptar, ya le ponés AR3"
RESPONSABLE_ARME = "AR-MA-14"
STATUS_ARRE = ["VERI", "PROG"]
STATUS_ARME = ["EJEC", "TFIN", "ACEP"]
CLAVE_AMPLIACION = "ARB-DG"

EMPLAZAMIENTO = "0022"           # ILOA-STORT
AREA_EMPRESA = "C14"             # ILOA-BEBER
CAMPOS_EMPLAZ = (("emplazamiento", "ctxtILOA-STORT", EMPLAZAMIENTO),
                 ("área de empresa", "ctxtILOA-BEBER", AREA_EMPRESA))

# Ampliación ARB-DG (mismos campos que corte de raíz / extracciones).
CAMPOS_AMPLIACION = (("Especie", "USR00", "especie"),
                     ("Altura de copa", "USR05", "altura"),
                     ("DAP", "USR04", "dap"))


class OrdenNoCreada(Exception):
    """Falló ANTES de grabar (o SAP rechazó el Grabar): no hay orden que recordar."""


class OrdenIncierta(Exception):
    """Se cortó grabando o grabó sin devolver número: la ARRE PUEDE existir."""


def operaciones_de(f: FilaEmergencia) -> list[tuple[str, str]]:
    """[(clave, destinatario)] para `escribir_operaciones`: sin destinatario."""
    return [(c, "") for c in f.operaciones()]


# ---------------------------------------------------------------------------
# Ampliación de la operación de poda (0010)
# ---------------------------------------------------------------------------

def _como_numero(s: str) -> float | None:
    try:
        return float(s.strip().replace(",", "."))
    except ValueError:
        return None


def mismo_valor_ampliacion(leido: str, escrito: str) -> bool:
    """SAP devuelve altura y DAP formateados: se escribe '7' y se relee '7,000'
    (Julian Alvarez 1205, 15/12/2026: frenó la ARRE antes de grabar). Si los dos son número se comparan como número."""
    a, b = _como_numero(leido), _como_numero(escrito)
    if a is not None and b is not None:
        return abs(a - b) < 1e-6
    return leido.strip().upper() == escrito.strip().upper()


def ampliacion_poda(session, f: FilaEmergencia) -> None:
    """Abre la Ampliación de la 1ª operación, verifica que sea la clave de poda,
    pone ARB-DG y los datos del árbol (recortados al MaxLength), y relee.
    Cualquier diferencia CORTA: una orden sin datos del árbol se liquida igual."""
    _ir_a_pestana_oper(session)
    t = session.findById(TABLA_OPER)
    try:
        t.GetAbsoluteRow(0).Selected = True
    except Exception as e:
        raise RuntimeError(f"Ampliación: no se pudo marcar la operación de poda: {e}") from e
    _pausa(PAUSA)
    _presionar_boton(session, BTN_AMPLIACION)
    _pausa(PAUSA_L)
    try:
        session.findById(AMPLIACION_BASE)
    except Exception:
        raise RuntimeError(f"Ampliación no abrió. SAP dice: {_texto_sap(session)}")
    try:
        session.findById(BTN_PRIMERA_OPERACION).press()
        _pausa(PAUSA)
    except Exception:
        pass

    try:
        abierta = session.findById(KOPF_KTSCH_DETALLE).Text.strip().upper()
    except Exception:
        abierta = ""
    if abierta != f.clave_poda.upper():
        raise RuntimeError(f"Ampliación: se abrió '{abierta or '(nada)'}' y se esperaba la "
                           f"clave de poda '{f.clave_poda}' — no escribo en la equivocada")
    campo = session.findById(f"{AMPLIACION_BASE}/ctxtAFVGD-SLWID")
    # Hay que mandar Enter aunque venga precargado: activa los campos de usuario.
    if campo.Text.strip().upper() != CLAVE_AMPLIACION:
        campo.Text = CLAVE_AMPLIACION
    session.findById("wnd[0]").sendVKey(VKEY_ENTER)
    _pausa(PAUSA)
    _confirmar_advertencias(session)

    escritos = {}
    for etiqueta, usr, attr in CAMPOS_AMPLIACION:
        valor = getattr(f, attr)
        if not valor:
            continue                              # "la orden siempre carga"
        try:
            escritos[usr] = _escribir_campo_ampliacion(
                session, f"{AMPLIACION_BASE}/ctxtAFVGD-{usr}", valor, etiqueta)
        except Exception as e:
            raise RuntimeError(f"Ampliación: SAP rechazó {etiqueta} = '{valor}': {e}") from e
        _pausa(0.2)
    session.findById("wnd[0]").sendVKey(VKEY_ENTER)
    _pausa(PAUSA)
    if _tipo_barra(session) in ("E", "A"):
        raise RuntimeError(f"Ampliación: SAP rechazó los datos del árbol: {_texto_sap(session)}")
    for usr, esperado in escritos.items():
        leido = session.findById(f"{AMPLIACION_BASE}/ctxtAFVGD-{usr}").Text.strip()
        if not mismo_valor_ampliacion(leido, esperado):
            raise RuntimeError(f"Ampliación: {usr} quedó en '{leido}' y se escribió '{esperado}'")
    session.findById(BTN_VOLVER_A_OPERACIONES).press()
    _pausa(PAUSA_L)
    _confirmar_advertencias(session)
    logger.info(f"Ampliación: {CLAVE_AMPLIACION} en {f.clave_poda} — {escritos}")


# ---------------------------------------------------------------------------
# 1. ARRE por IW31
# ---------------------------------------------------------------------------

def _completar_emplazamiento_area(session) -> None:
    """Emplaz.: 0022 y C14, sólo si están vacíos (si vienen con otro, se avisa)."""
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
        elif actual.upper() != valor:
            logger.warning(f"Emplaz.: {nombre} ya venía en '{actual}' (se esperaba {valor})")


def _completar_cabecera(session, fecha_ini: str, fecha_fin: str) -> None:
    for nombre, valor in (("ctxtCAUFVD-ILART", CL_ACTV_PM), ("ctxtCAUFVD-INGPR", GRUPO_PLAN_ARRE),
                          ("ctxtCAUFVD-VAPLZ", PUESTO_RESPONSABLE)):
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


def crear_arre(f: FilaEmergencia, guardar: bool = True) -> tuple[str, str]:
    """Crea la ARRE en IW31. Devuelve (nº de orden, título).

    Con guardar=False arma todo, relee la tabla Oper y sale SIN grabar
    (devuelve ('', título)). Levanta `OrdenNoCreada` si falló antes de grabar y
    `OrdenIncierta` si se cortó grabando.
    """
    paso = {"grabando": False}
    try:
        return _crear_arre(f, guardar, paso)
    except (OrdenNoCreada, OrdenIncierta):
        raise
    except Exception as e:
        if paso["grabando"]:
            raise OrdenIncierta(f"IW31 se cortó grabando la ARRE: {e}") from e
        try:
            salir_sin_grabar(_get_session())     # nunca el 'Sí' ciego del reset
        except Exception as e2:
            logger.error(f"IW31: no pude salir limpio de la orden a medio armar: {e2}")
        raise OrdenNoCreada(f"IW31 no llegó a grabar: {e}") from e


def _crear_arre(f: FilaEmergencia, guardar: bool, paso: dict) -> tuple[str, str]:
    session = _get_session()
    fecha_ini, fecha_fin, periodo = f.periodo()
    logger.info(f"IW31: {f.titulo_base()} — {f.operaciones()}, período {periodo}")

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
        _dump_arbol_wnd(session, "wnd[0]", "_emergencias_iw31_acceso_dump.txt")
        raise RuntimeError("IW31: no se encontró el campo de ubicación técnica")
    _enter(session, 1)
    _pausa(PAUSA_L)
    _confirmar_advertencias(session)
    _descartar_popup_cambios(session)
    try:
        session.findById(f"{KOPF_BASE}/txtCAUFVD-KTEXT")
    except Exception:
        raise RuntimeError(f"IW31 no abrió la orden nueva. SAP dice: {_texto_sap(session)}")

    titulo = _escribir_titulo_con_sufijo(
        session, f"{KOPF_BASE}/txtCAUFVD-KTEXT", f.titulo_base(), SUFIJO_TITULO)
    _completar_cabecera(session, fecha_ini, fecha_fin)

    escribir_operaciones(session, operaciones_de(f))
    ampliacion_poda(session, f)

    _asegurar_emplazamiento(session, periodo)
    _completar_emplazamiento_area(session)

    _seleccionar_tab(session, "tabpIHKZ")
    for codigo in STATUS_ARRE:
        _fijar_status_orden(session, codigo)

    if not guardar:
        leidas = [c for c, _ in leer_operaciones(session)]
        logger.info(f"SIN GRABAR — Oper releída: {leidas}")
        if leidas != f.operaciones():
            logger.error(f"SIN GRABAR — Oper NO coincide con lo esperado: {f.operaciones()}")
        salir_sin_grabar(session)
        return "", titulo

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
        if rechazo:
            raise OrdenNoCreada(f"IW31 rechazó el grabado. SAP dice: {barra}")
        raise OrdenIncierta(f"IW31 grabó sin devolver nº de orden. SAP dice: {barra}")
    logger.info(f"IW31: ARRE creada = {numero} ('{titulo}')")
    return numero, titulo


# ---------------------------------------------------------------------------
# 2. ARME por IW36, aceptado
# ---------------------------------------------------------------------------

def crear_arme_aceptado(numero_orden: str, titulo: str, periodo: str) -> str:
    """Crea el ARME de `numero_orden` y lo pasa a ACEP. Devuelve el nº o ''."""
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
    _manejar_popup_texto_estandar(session, max_popups=20)

    header = f"{HEADER_BASE}/subHEADER:SAPLCOIH:0154"
    try:
        base, suf = titulo, ""
        if titulo.upper().endswith(SUFIJO_TITULO.upper()):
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
    _manejar_popup_texto_estandar(session, max_popups=20)

    _asegurar_emplazamiento(session, periodo)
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
    """Lee en IW33 cabecera, emplazamiento y las operaciones."""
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
        "vaplz": txt("ctxtCAUFVD-VAPLZ"),
        "ilart": txt("ctxtCAUFVD-ILART"),
        "gstrp": txt("ctxtCAUFVD-GSTRP"),
        "gltrp": txt("ctxtCAUFVD-GLTRP"),
        "operaciones": [],
    }
    if datos["aufnr"] and _seleccionar_tab(session, "tabpILOA"):
        _pausa(PAUSA)
        for _, cid, _ in CAMPOS_EMPLAZ:
            datos[cid.split("-", 1)[1].lower()] = txt(cid)     # stort, beber
        datos["eqfnr"] = txt("txtILOA-EQFNR")
    if datos["aufnr"]:
        try:
            datos["operaciones"] = [c for c, _ in leer_operaciones(session)]
        except Exception as e:
            logger.warning(f"IW33 {numero}: no se pudo leer la tabla Oper: {e}")
    _reset_a_menu_principal(session)
    return datos


def problemas_orden(d: dict, f: FilaEmergencia, clase: str, grupo: str,
                    responsable: str) -> list[str]:
    """Diferencias entre la orden leída y lo que se cargó ([] = OK). Sin SAP: se testea."""
    fecha_ini, fecha_fin, periodo = f.periodo()
    problemas = []
    if d.get("clase") != clase:
        problemas.append(f"clase '{d.get('clase')}' en vez de {clase}")
    if not d.get("titulo", "").upper().endswith(SUFIJO_TITULO.strip().upper()):
        problemas.append(f"título '{d.get('titulo')}' sin '{SUFIJO_TITULO.strip()}'")
    for campo, esperado, nombre in (("ilart", CL_ACTV_PM, "Cl.actv.PM"),
                                    ("ingpr", grupo, "grupo plan"),
                                    ("vaplz", responsable, "responsable"),
                                    ("gstrp", fecha_ini, "fecha inicio"),
                                    ("gltrp", fecha_fin, "fecha fin")):
        if d.get(campo, "") != esperado:
            problemas.append(f"{nombre} '{d.get(campo, '')}' en vez de {esperado}")
    for nombre, cid, valor in CAMPOS_EMPLAZ:
        leido = d.get(cid.split("-", 1)[1].lower(), "")
        if leido.upper() != valor:
            problemas.append(f"{nombre} '{leido}' en vez de {valor}")
    if d.get("eqfnr", "") != periodo:
        problemas.append(f"campo clasif. '{d.get('eqfnr', '')}' en vez de {periodo}")
    if d.get("operaciones") != f.operaciones():
        problemas.append(f"operaciones {d.get('operaciones')} en vez de {f.operaciones()}")
    return problemas


def verificar_arre(numero: str, f: FilaEmergencia) -> list[str]:
    d = leer_orden(numero)
    logger.info(f"Verificación ARRE {numero}: {d}")
    if d["aufnr"] != numero.lstrip("0"):
        return [f"IW33 no abrió la orden {numero}"]
    return problemas_orden(d, f, CLASE_ORDEN_ARRE, GRUPO_PLAN_ARRE, PUESTO_RESPONSABLE)


def verificar_arme(numero_arme: str, f: FilaEmergencia) -> list[str]:
    d = leer_orden(numero_arme)
    logger.info(f"Verificación ARME {numero_arme}: {d}")
    if d["aufnr"] != numero_arme.lstrip("0"):
        return [f"IW33 no abrió el ARME {numero_arme}"]
    problemas = problemas_orden(d, f, CLASE_ORDEN_ARME, GRUPO_PLAN_ARME, RESPONSABLE_ARME)
    if "ACEP" not in d["status"].upper():
        problemas.append(f"status '{d['status']}', no ACEP")
    return problemas
