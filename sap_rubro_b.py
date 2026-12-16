"""
=============================================================================
FLUJO RUBRO B ARBOLADO — NO MEZCLAR CON EMERGENCIAS NI CON "RUBRO B: ESPACIOS VERDES"
=============================================================================

Motor SAP del flujo. Crea la orden DESDE EL AVISO y la deja aceptada. Alexis
(16/12/2026): "Rubro B es igual a emergencia de poda; lo único diferente es que
acá sí tenés número de aviso". Valores leídos de las capturas de la
videollamada (fila 96, CERVIÑO AV. 4747, aviso S01338295/26: ARRE 408407815,
ARME 408407816) — `docs/flujo-rubro-b.md`.

  1. IW22 sobre el aviso:
       - si ya tiene orden o está cerrado: NO se toca (va al informe);
       - título + " - RUBRO B";
       - status INIC -> PLAN -> VERI;
       - si la prestación es 6.11 (ARBOL: SOLICITUD DE EXTRACCIÓN): Criticidad
         -> Riesgo = "Riesgo Bajo" ("es la única prestación con la que vas a
         tener que poner la criticidad"); sin eso SAP no graba;
       - grabar, y releer: VERI + título con el sufijo.
  2. Crear orden desde el aviso (popup 'Abrir orden': ARRE + C14-0001).
     Cabecera: AR1 · C14-0001 · Cl.actv.PM MT1 · fechas = 1º y último día del
     MES DE LIQUIDACIÓN. Oper: UNA operación, clave de CLAVE MODELO (N) con
     Dur. = CANT (M); 'Tomar texto estándar' -> Sí. Emplaz.: 0022 · C14 ·
     campo clasif. MM/AAAA. Status VERI -> PROG. Grabar.
  3. IW36 — ARME: orden superior = modelo = ARRE · MT1 · AR3 · AR-MA-14 ·
     INIC -> EJEC -> TFIN -> ACEP · liberar · grabar.
  4. Verificar releyendo en IW33 las dos órdenes.

Sin Ampliación (ARB-DG): en el video no se cargó (pregunta abierta a Guido).

La mecánica de IW22 es la calibrada en extracciones (`sap_extracciones`: status
del aviso, criticidad, botón Crear orden, popups); la de la orden, la de
emergencias de poda y "Plantaciones". Acá están los VALORES de este flujo.
"""

from __future__ import annotations

import logging

import sap_extracciones as ext
from rubro_b_client import FilaRubroB
from sap_client import (
    _get_session, _ir_a_transaccion, _reset_a_menu_principal, _enter, _guardar,
    _pausa, _escribir_campo, _leer_campo, _barra_estado, _tipo_barra,
    _confirmar_advertencias, _descartar_popup_cambios, _extraer_numero_orden,
    _fijar_status_orden, _manejar_popup_texto_estandar, _seleccionar_tab,
    _escribir_titulo_con_sufijo, _ir_a_pestana_oper,
    ID_AVISO_ORDEN, ID_AVISO_TITULO, ID_AVISO_ESTADO, PAUSA, PAUSA_L, VKEY_ENTER, VKEY_SAVE,
)
from sap_aceptar_plantaciones import (
    _fijar_status_orden_scroll, _asegurar_emplazamiento, _buscar_control,
    _leer_status_usuario, HEADER_BASE, KOPF_BASE, ID_AUFNR_LECTURA,
)
from sap_poda_lineal import (
    salir_sin_grabar, _texto_sap, _tabla, _llevar_a_la_vista, columnas_oper,
    _validar_operaciones,
)
from sap_intervencion import _leer_prestaciones

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Valores de negocio (capturas de la videollamada del 16/12/2026)
# ---------------------------------------------------------------------------
CLASE_ORDEN_ARRE = "ARRE"
CLASE_ORDEN_ARME = "ARME"
SUFIJO_TITULO = " - RUBRO B"          # "al título le vas a agregar Rubro B"
CL_ACTV_PM = "MT1"                    # 09:44:17 (emergencias usa EME)
GRUPO_PLAN_ARRE = "AR1"
PUESTO_RESPONSABLE = "C14-0001"
GRUPO_PLAN_ARME = "AR3"
RESPONSABLE_ARME = "AR-MA-14"
STATUS_ARRE = ["VERI", "PROG"]
STATUS_ARME = ["EJEC", "TFIN", "ACEP"]
ESTADOS_AVISO_SIN_ORDEN = ("INIC", "PLAN", "VERI")

PRESTACION_EXTRACCION = "6.11"        # ARBOL: SOLICITUD DE EXTRACCIÓN (09:42:37)
CRITICIDAD_EXTRACCION = "bajo"        # -> 'Riesgo Bajo' (ext.CRITICIDAD_CODIGO_SAP)

EMPLAZAMIENTO = "0022"
AREA_EMPRESA = "C14"
CAMPOS_EMPLAZ = (("emplazamiento", "ctxtILOA-STORT", EMPLAZAMIENTO),
                 ("área de empresa", "ctxtILOA-BEBER", AREA_EMPRESA))


class NoSeCarga(Exception):
    """El dato no deja crear la orden (aviso con orden, cerrado, SAP rechaza el
    grabado del aviso por un campo). Va al PDF de Guido. No hay orden creada."""


class OrdenNoCreada(Exception):
    """Falló ANTES de grabar la orden: no hay orden que recordar."""


class OrdenIncierta(Exception):
    """Se cortó grabando la orden o grabó sin devolver número: la ARRE PUEDE existir."""


def _salir(session) -> None:
    try:
        salir_sin_grabar(session)          # nunca el 'Sí' ciego del reset
    except Exception as e:
        logger.error(f"No pude salir limpio sin grabar: {e}")


# ---------------------------------------------------------------------------
# 1. Aviso (IW22)
# ---------------------------------------------------------------------------

def _abrir_aviso(session, f: FilaRubroB) -> None:
    _reset_a_menu_principal(session)
    _ir_a_transaccion(session, "IW22")
    _escribir_campo(session, ext.ID_IW22_QMNUM, f.aviso)
    _enter(session, 1)
    _pausa(PAUSA_L)
    barra = _barra_estado(session)
    if _tipo_barra(session) in ("E", "A"):
        if "bloquead" in barra.lower() or "tratando" in barra.lower():
            raise RuntimeError(f"Aviso {f.aviso}: lo tiene abierto otra sesión de SAP "
                               f"('{ext._neutralizar_aviso(barra)}') — que lo cierren o "
                               f"liberarlo con SM12")
        raise NoSeCarga(f"{f.ident()}: SAP no abre el reclamo: "
                        f"'{ext._neutralizar_aviso(barra)}'")
    _confirmar_advertencias(session)
    if _buscar_control(session, "txtVIQMEL-QMTXT") is None:
        raise RuntimeError(f"Aviso {f.aviso}: IW22 no abrió el detalle. SAP dice: "
                           f"{_texto_sap(session)}")


def _titulo_aviso(session) -> str:
    return (_leer_campo(session, ID_AVISO_TITULO) or "").strip()


def preparar_aviso(session, f: FilaRubroB, guardar: bool = True) -> str:
    """Título + VERI (+ criticidad si es 6.11) y grabar. Devuelve el título.

    Antes de tocar nada: si el aviso ya tiene orden o está cerrado, NoSeCarga.
    Con guardar=False hace todo en pantalla y sale SIN grabar."""
    _abrir_aviso(session, f)
    orden = (_leer_campo(session, ID_AVISO_ORDEN) or "").strip().lstrip("0")
    estado = (_leer_campo(session, ID_AVISO_ESTADO) or "").strip().upper()
    logger.info(f"Aviso {f.aviso}: estado '{estado}', orden '{orden or '-'}', "
                f"título '{_titulo_aviso(session)}'")
    if orden:
        _salir(session)
        raise NoSeCarga(f"{f.ident()}: el reclamo ya tiene la orden {orden} en SAP — "
                        f"no se crea otra; anotarla en la col ARRE (y su ARME)")
    if estado and not any(e in estado for e in ESTADOS_AVISO_SIN_ORDEN):
        _salir(session)
        raise NoSeCarga(f"{f.ident()}: el reclamo está en '{estado}' en SAP (no INIC, PLAN "
                        f"ni VERI) — no se le crea orden; revisar")

    prestaciones = _leer_prestaciones(session)
    codigos = [c for _, c, _ in prestaciones]
    logger.info(f"Aviso {f.aviso}: prestaciones {prestaciones}")
    con_riesgo = PRESTACION_EXTRACCION in codigos

    titulo = _titulo_aviso(session)
    if not titulo.upper().endswith(SUFIJO_TITULO.strip().upper()):
        titulo = _escribir_titulo_con_sufijo(session, ID_AVISO_TITULO, titulo, SUFIJO_TITULO)
        logger.info(f"Aviso {f.aviso}: título -> '{titulo}'")
    if "VERI" not in estado:
        for codigo in (["PLAN"] if "PLAN" not in estado else []) + ["VERI"]:
            if not ext._fijar_status_aviso(session, codigo):
                _salir(session)
                raise RuntimeError(f"Aviso {f.aviso}: no se pudo fijar el status {codigo}")
    if con_riesgo and not ext._setear_criticidad(session, CRITICIDAD_EXTRACCION, f.aviso):
        motivo = ext.ultimo_error() or "no se pudo poner Riesgo Bajo"
        _salir(session)
        if "read-only" in motivo:
            raise NoSeCarga(f"{f.ident()}: {motivo}")
        raise RuntimeError(motivo)

    if not guardar:
        logger.info(f"SIN GRABAR — aviso {f.aviso}: título '{titulo}', VERI"
                    + (", Riesgo Bajo" if con_riesgo else ", sin criticidad (no es 6.11)"))
        _salir(session)
        return titulo

    try:
        session.findById(ext.ID_IW22_MENU_GRABAR).Select()
    except Exception:
        session.findById("wnd[0]").sendVKey(VKEY_SAVE)
    _pausa(PAUSA_L)
    barra, tipo = _barra_estado(session), _tipo_barra(session)
    logger.info(f"IW22: tras grabar -> [{tipo}] '{barra}'")
    if tipo in ("E", "A"):
        _salir(session)
        # Causa conocida (un campo que exige SAP): es del área, va al PDF.
        raise NoSeCarga(f"Aviso {f.aviso}: SAP rechazó el grabado del reclamo: "
                        f"'{ext._neutralizar_aviso(barra)}'. Lo tiene que corregir el área — "
                        f"el robot no le puede crear la orden ({f.direccion})")

    # Releer: el "grabado" de la barra no es evidencia. Enter reabre el detalle.
    _enter(session, 1)
    _confirmar_advertencias(session)
    estado2 = (_leer_campo(session, ID_AVISO_ESTADO) or "").upper()
    titulo2 = _titulo_aviso(session)
    if "VERI" not in estado2 or not titulo2.upper().endswith(SUFIJO_TITULO.strip().upper()):
        _salir(session)
        raise RuntimeError(f"Aviso {f.aviso}: después de grabar quedó en '{estado2}' con "
                           f"título '{titulo2}' — no se crea la orden")
    return titulo2


def _abrir_orden_desde_aviso(session, f: FilaRubroB) -> None:
    """Ícono Crear orden -> popup 'Abrir orden' (ARRE + C14-0001). Tres caminos,
    como extracciones: el popup esperado, OTRO popup (se corta con lo que dice y
    se cierra con F12) o ninguno (SAP dejó el motivo en la barra)."""
    try:
        session.findById(ext.ID_IW22_BTN_ORDEN).Press()
    except Exception as e:
        raise RuntimeError(f"Aviso {f.aviso}: no se pudo presionar Crear orden ({type(e).__name__})")
    _pausa(PAUSA_L)
    try:
        titulo_popup = (session.findById("wnd[1]").Text or "").strip()
    except Exception:
        barra = _barra_estado(session).strip()
        raise RuntimeError(f"Aviso {f.aviso}: SAP no abrió el popup de crear orden"
                           + (f". Dice: {ext._neutralizar_aviso(barra)}" if barra
                              else " y no dejó ningún mensaje en la barra"))
    if not any(t in titulo_popup.lower() for t in ext.TITULOS_POPUP_CREAR_ORDEN):
        detalle = ext._texto_popup(session)
        info = ext._detalle_popup(session)
        ext._cerrar_popup(session, numero_aviso=f.aviso)
        raise NoSeCarga(f"Aviso {f.aviso}: SAP no deja crear la orden y abre "
                        f"'{titulo_popup}'. Dice: {detalle or '(popup sin texto legible)'}"
                        + (f". Detalle: {info}" if info else ""))
    session.findById(ext.ID_POPUP_CO_AUART).Text = CLASE_ORDEN_ARRE
    session.findById(ext.ID_POPUP_CO_GEWRK).Text = PUESTO_RESPONSABLE
    _pausa(0.2)
    session.findById("wnd[1]").sendVKey(VKEY_ENTER)
    _pausa(PAUSA_L)
    _confirmar_advertencias(session)
    _manejar_popup_texto_estandar(session)
    try:
        session.findById(f"{KOPF_BASE}/txtCAUFVD-KTEXT")
    except Exception:
        raise RuntimeError(f"Aviso {f.aviso}: no se abrió la orden nueva. SAP dice: "
                           f"{_texto_sap(session)}")


# ---------------------------------------------------------------------------
# 2. ARRE
# ---------------------------------------------------------------------------

def _completar_cabecera(session, fecha_ini: str, fecha_fin: str) -> None:
    for nombre, valor in (("ctxtCAUFVD-ILART", CL_ACTV_PM), ("ctxtCAUFVD-INGPR", GRUPO_PLAN_ARRE),
                          ("ctxtCAUFVD-VAPLZ", PUESTO_RESPONSABLE)):
        try:
            session.findById(f"{HEADER_BASE}/subHEADER:SAPLCOIH:0154/{nombre}").Text = valor
            _pausa(0.2)
        except Exception as e:
            raise RuntimeError(f"orden: no se pudo escribir {nombre} = {valor} ({e})") from e
    try:
        session.findById(f"{HEADER_BASE}/subTERM:SAPLCOIH:7300/ctxtCAUFVD-GSTRP").Text = fecha_ini
        session.findById(f"{HEADER_BASE}/subTERM:SAPLCOIH:7300/ctxtCAUFVD-GLTRP").Text = fecha_fin
        _pausa(0.2)
    except Exception as e:
        raise RuntimeError(f"orden: no se pudieron escribir las fechas ({e})") from e
    session.findById("wnd[0]").sendVKey(VKEY_ENTER)
    _pausa(PAUSA_L)
    _confirmar_advertencias(session)
    _descartar_popup_cambios(session)


def _escribir_operacion(session, clave: str, duracion: str) -> None:
    """UNA operación (fila 0): clave + Dur. = CANT. El 'Tomar texto estándar'
    se contesta Sí (la operación queda con el texto de la clave, como en el video)."""
    _ir_a_pestana_oper(session)
    cols = columnas_oper(_tabla(session))
    t, rel = _llevar_a_la_vista(session, 0)
    try:
        t.GetCell(rel, cols["clave"]).Text = clave
        t.GetCell(rel, cols["duracion"]).Text = duracion
    except Exception as e:
        raise RuntimeError(f"tabla Oper: no se pudo escribir {clave} = {duracion}: {e}") from e
    _validar_operaciones(session, n_popups=3)
    logger.info(f"Oper: {clave} (dur. {duracion})")


def leer_operaciones_dur(session) -> list[tuple[str, str]]:
    """[(clave, duración)] de toda la tabla Oper, con scroll. Para verificar."""
    _ir_a_pestana_oper(session)
    t = _tabla(session)
    cols = columnas_oper(t)
    filas: dict[int, tuple[str, str]] = {}
    t.VerticalScrollbar.Position = 0
    _pausa(PAUSA)
    for _ in range(10):
        t = _tabla(session)
        base, vis = t.VerticalScrollbar.Position, t.VisibleRowCount
        for r in range(vis):
            try:
                clave = t.GetCell(r, cols["clave"]).Text.strip()
                dur = t.GetCell(r, cols["duracion"]).Text.strip()
            except Exception:
                continue
            if clave and not clave.startswith("_"):
                filas[base + r] = (clave.upper(), dur)
        maximo = t.VerticalScrollbar.Maximum
        if base >= maximo:
            break
        t.VerticalScrollbar.Position = min(base + vis, maximo)
        _pausa(PAUSA)
    return [filas[k] for k in sorted(filas)]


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


def crear_arre(f: FilaRubroB, guardar: bool = True) -> tuple[str, str]:
    """Aviso + ARRE desde el aviso. Devuelve (nº de orden, título).

    Con guardar=False prepara el aviso en pantalla y sale SIN grabar nada
    (devuelve ('', título)). Levanta `NoSeCarga` (dato, al PDF), `OrdenNoCreada`
    si falló antes de grabar la orden y `OrdenIncierta` si se cortó grabándola.
    """
    paso = {"grabando": False}
    try:
        return _crear_arre(f, guardar, paso)
    except (NoSeCarga, OrdenNoCreada, OrdenIncierta):
        raise
    except Exception as e:
        if paso["grabando"]:
            raise OrdenIncierta(f"se cortó grabando la ARRE: {e}") from e
        _salir(_get_session())
        raise OrdenNoCreada(f"no llegó a grabar la ARRE: {e}") from e


def _crear_arre(f: FilaRubroB, guardar: bool, paso: dict) -> tuple[str, str]:
    session = _get_session()
    fecha_ini, fecha_fin, periodo = f.periodo()
    logger.info(f"IW22: {f.ident()} — {f.clave} x {f.duracion()}, período {periodo}")

    titulo = preparar_aviso(session, f, guardar)
    if not guardar:
        return "", titulo

    _abrir_orden_desde_aviso(session, f)
    titulo_orden = (_leer_campo(session, f"{KOPF_BASE}/txtCAUFVD-KTEXT") or "").strip()
    if not titulo_orden.upper().endswith(SUFIJO_TITULO.strip().upper()):
        base = titulo_orden or titulo[:-len(SUFIJO_TITULO)]
        titulo_orden = _escribir_titulo_con_sufijo(
            session, f"{KOPF_BASE}/txtCAUFVD-KTEXT", base, SUFIJO_TITULO)
    _completar_cabecera(session, fecha_ini, fecha_fin)
    _escribir_operacion(session, f.clave, f.duracion())
    _asegurar_emplazamiento(session, periodo)
    _completar_emplazamiento_area(session)
    _seleccionar_tab(session, "tabpIHKZ")
    for codigo in STATUS_ARRE:
        _fijar_status_orden(session, codigo)

    numero = _leer_campo(session, ID_AUFNR_LECTURA).strip()
    paso["grabando"] = True          # desde acá, un corte puede dejar la ARRE grabada
    _guardar(session)
    barra = _texto_sap(session)
    logger.info(f"ARRE: tras grabar -> {barra}")
    if not numero or numero.startswith("%"):
        numero = _extraer_numero_orden(_barra_estado(session))
    if not numero:
        rechazo = _tipo_barra(session) in ("E", "A")
        _salir(session)
        if rechazo:
            raise OrdenNoCreada(f"SAP rechazó el grabado de la ARRE. Dice: {barra}")
        raise OrdenIncierta(f"la ARRE se grabó sin devolver nº de orden. SAP dice: {barra}")
    logger.info(f"ARRE creada = {numero} ('{titulo_orden}') desde el reclamo {f.aviso}")
    return numero, titulo_orden


# ---------------------------------------------------------------------------
# 3. ARME por IW36, aceptado (copia de emergencias con los valores de acá)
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
# 4. Verificación releyendo (IW33, sólo visualizar)
# ---------------------------------------------------------------------------

def leer_orden(numero: str) -> dict:
    """Lee en IW33 cabecera, emplazamiento y operaciones (con duración)."""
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
            datos["operaciones"] = leer_operaciones_dur(session)
        except Exception as e:
            logger.warning(f"IW33 {numero}: no se pudo leer la tabla Oper: {e}")
    _reset_a_menu_principal(session)
    return datos


def _misma_cantidad(a: str, b: str) -> bool:
    try:
        return abs(float(a.replace(",", ".")) - float(b.replace(",", "."))) < 1e-9
    except ValueError:
        return False


def problemas_orden(d: dict, f: FilaRubroB, clase: str, grupo: str,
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
    ops = d.get("operaciones") or []
    if [c for c, _ in ops] != [f.clave] or not _misma_cantidad(ops[0][1], f.duracion()):
        problemas.append(f"operaciones {ops} en vez de [({f.clave!r}, {f.duracion()!r})]")
    return problemas


def verificar_arre(numero: str, f: FilaRubroB) -> list[str]:
    d = leer_orden(numero)
    logger.info(f"Verificación ARRE {numero}: {d}")
    if d["aufnr"] != numero.lstrip("0"):
        return [f"IW33 no abrió la orden {numero}"]
    problemas = problemas_orden(d, f, CLASE_ORDEN_ARRE, GRUPO_PLAN_ARRE, PUESTO_RESPONSABLE)
    if "PROG" not in d["status"].upper():
        problemas.append(f"status '{d['status']}', no PROG")
    return problemas


def verificar_arme(numero_arme: str, f: FilaRubroB) -> list[str]:
    d = leer_orden(numero_arme)
    logger.info(f"Verificación ARME {numero_arme}: {d}")
    if d["aufnr"] != numero_arme.lstrip("0"):
        return [f"IW33 no abrió el ARME {numero_arme}"]
    problemas = problemas_orden(d, f, CLASE_ORDEN_ARME, GRUPO_PLAN_ARME, RESPONSABLE_ARME)
    if "ACEP" not in d["status"].upper():
        problemas.append(f"status '{d['status']}', no ACEP")
    return problemas
