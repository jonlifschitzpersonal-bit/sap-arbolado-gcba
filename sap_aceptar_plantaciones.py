"""
=============================================================================
FLUJO ACEPTAR PLANTACIONES — NO MEZCLAR CON PLANTACIONES, PUNTUALES NI CAMPAÑA
=============================================================================

Automatización SAP del flujo "ACEPTAR PLANTACIONES" (solapa PLANTACIONES del
Drive, columna K = Mes de Liquidación). Son órdenes ya listas para liquidar y
pagar: además de crear la ARRE + el ARME, se ACEPTA la orden en el mismo paso.

Es un flujo SEPARADO del de plantaciones "normal" (`sap_plantaciones.py`).
Diferencias clave vs ese flujo (confirmadas con Guido 24/06/2026):
  - Entra a la pantalla Ampliación: ARB-DG → especie (col T) sobre la 1ª clave.
  - Claves de Oper. en col V (1ª) y col W (2ª); duración SIEMPRE 1.
  - ARME: grupo plan = AR3 (no ARC), status INIC → EJEC → TFIN → ACEP + liberar.
  - Título en IW31 (Caso A) = col B + " PLAN".

Cubre tres sub-casos (decidido por `FilaAceptarPlantacion.caso()`):
  Caso A — IW31 (crear orden ARRE desde cero) + IW36 (crear ARME y aceptar)
  Caso B — IW22 (crear orden ARRE desde un aviso) + IW36 (crear ARME y aceptar)
  Caso C — solo IW36 (la orden ARRE ya existe en col D)

Constantes SAP del flujo:
  - Clase de orden:                    ARRE / ARME
  - Ubicación técnica (IW31):          B-VP (texto fijo)
  - Puesto de trabajo responsable:     C14-0001
  - Clave actividad PM (Cl.actv.PM):   MT1
  - Grupo planificador ARRE (INGPR):   AR1
  - Grupo planificador ARME (INGPR):   AR3   <-- distinto del flujo normal (ARC)
  - Responsable pto. trab. ARME:       AR-MA-14
  - Status orden ARRE:                 INIC → VERI → PROG
  - Status ARME (aceptación):          INIC → EJEC → TFIN → ACEP + liberar (menú)
  - Emplazamiento (IW31):              0022 área empresas C14 (precargado)
                                       + Campo clasif. = MM/AAAA del mes actual
  - Ampliación:                        ARB-DG → especie (col T) en la 1ª clave
"""

import logging
import calendar
from datetime import date

# Helpers genéricos reusados del motor base (probados en producción).
from sap_client import (
    _get_session,
    _ir_a_transaccion,
    _reset_a_menu_principal,
    _enter,
    _volver,
    _guardar,
    _pausa,
    _escribir_campo,
    _leer_campo,
    _presionar_boton,
    _barra_estado,
    _confirmar_advertencias,
    _descartar_popup_cambios,
    _extraer_numero_orden,
    _fijar_status,           # status del AVISO (popup) — usado en Caso B
    _fijar_status_orden,     # status de la ORDEN / ARME (pantalla completa)
    _manejar_popup_texto_estandar,
    _seleccionar_tab,
    _seleccionar_fila_oper,
    _tabla_oper_disponible,
    _abrir_ampliacion,       # Ampliación (btnBTN_VGD5) — del flujo de puntuales
    _dump_arbol_wnd,
    CLAVE_AMPLIACION,        # "ARB-DG"
    BTN_STATUS_ORDEN,
    BTN_STATUS_ORDEN_OPER,
    STATUS_ORDEN_TABLA,
    PAUSA,
    PAUSA_L,
    VKEY_ENTER,
    TABLA_OPER,
    COL_CLAVE,
    COL_DURACION,
    NIVELES_ORDEN,
)

from aceptar_plantaciones_client import FilaAceptarPlantacion, DURACION_OPER

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Constantes SAP — FLUJO ACEPTAR PLANTACIONES
# ---------------------------------------------------------------------------

CLASE_ORDEN_ARRE        = "ARRE"
CLASE_ORDEN_ARME        = "ARME"
UBICACION_TECNICA       = "B-VP"      # IW31 — texto fijo
PUESTO_RESPONSABLE      = "C14-0001"
CL_ACTV_PM              = "MT1"       # Cl.actv.PM / ILART (ARRE y ARME)
GRUPO_PLAN_ARRE         = "AR1"       # INGPR de la ARRE
GRUPO_PLAN_ARME         = "AR3"       # INGPR del ARME (acepta la orden)
RESPONSABLE_ARME        = "AR-MA-14"  # VAPLZ del ARME

SUFIJO_TITULO_IW31      = " PLAN"     # Caso A: título = col B + " PLAN"

# Secuencia de status del ARME para ACEPTAR la orden (estatus de usuario).
# INIC es el inicial; vamos EJEC → TFIN → ACEP. 'ACEP' es nuevo en el proyecto:
# si SAP no lo expone como radio de status de usuario en la orden ARME,
# `_fijar_status_orden` logueará un warning (calibrar en vivo con Guido).
STATUS_ARME_ACEPTAR     = ["EJEC", "TFIN", "ACEP"]

# IDs reusados (misma estructura SAPLCOIH para órdenes PM — calibrados sesión 5/6).
ID_AUFNR_LECTURA = (
    "wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1100"
    "/subSUB_KOPF:SAPLCOIH:1102/txtCAUFVD-AUFNR"
)

# Pantalla "Crear Orden: Acceso" (IW31)
ID_IW31_CLASE_ORDEN     = "wnd[0]/usr/ctxtAUFPAR-PM_AUFART"
ID_IW31_UBICACION_TEC   = "wnd[0]/usr/subOBJECT:SAPLCOIH:7100/ctxtCAUFVD-TPLNR"
ID_IW31_UBICACION_TEC_ALT = "wnd[0]/usr/ctxtCAUFVD-TPLNR"

# Pantalla de detalle de la orden — cabecera (Datos cab.)
HEADER_BASE = (
    "wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1100"
    "/tabsTS_1100/tabpIHKZ/ssubSUB_AUFTRAG:SAPLCOIH:1120"
)
KOPF_BASE = (
    "wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1100"
    "/subSUB_KOPF:SAPLCOIH:1102"
)

# Pantalla de Ampliación (nivel 1200) — mismos IDs que puntuales.
AMPLIACION_BASE = (
    "wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1200"
    "/subSUB_AVO_TABSTRIP:SAPLCOIH:1205/tabsTS_1205/tabpVGD5"
    "/ssubSUB_AVO_DETAIL:SAPLCOIH:1250"
)


# ---------------------------------------------------------------------------
# Helpers locales
# ---------------------------------------------------------------------------

def _fechas_mes_actual() -> tuple[str, str]:
    hoy = date.today()
    primer = date(hoy.year, hoy.month, 1)
    ultimo_num = calendar.monthrange(hoy.year, hoy.month)[1]
    ultimo = date(hoy.year, hoy.month, ultimo_num)
    return primer.strftime("%d.%m.%Y"), ultimo.strftime("%d.%m.%Y")


def _mes_anio_actual() -> str:
    return date.today().strftime("%m/%Y")


def _normalizar_titulo(texto: str) -> str:
    """Tabs → espacio + colapso de espacios (igual que el flujo de plantaciones)."""
    if not texto:
        return ""
    return " ".join(texto.replace("\t", " ").split())


def _titulo_iw31(direccion: str) -> str:
    """Caso A: título de la orden = col B normalizada + ' PLAN'."""
    return _normalizar_titulo(direccion) + SUFIJO_TITULO_IW31


def _set_ktext(session, path: str, titulo: str) -> None:
    """
    Escribe un Texto breve (KTEXT) truncándolo al MaxLength del campo. KTEXT de la
    orden tiene tope 40: títulos más largos (dirección larga + ' PLAN') hacían
    fallar el .Text con "invalid argument", dejando la orden sin título y a SAP en
    "Cabecera central: complete campos obligatorios" (calibrado 24/06).
    """
    campo = session.findById(path)
    valor = titulo
    try:
        maxlen = int(campo.MaxLength)
        if maxlen and len(valor) > maxlen:
            logger.warning(
                f"Título '{titulo}' ({len(titulo)}) supera el máx del campo ({maxlen}) "
                f"— se trunca a '{titulo[:maxlen]}'"
            )
            valor = valor[:maxlen]
    except Exception:
        pass
    campo.Text = valor
    _pausa(0.2)


def _escribir_titulo_orden(session, titulo: str) -> None:
    """Escribe el título (KTEXT) de la orden recién abierta (truncado a MaxLength)."""
    try:
        _set_ktext(session, f"{KOPF_BASE}/txtCAUFVD-KTEXT", titulo)
    except Exception as e:
        logger.warning(f"No se pudo escribir título de la orden: {e}")


def _completar_cabecera_orden(session, fecha_ini: str, fecha_fin: str) -> None:
    """Cl.actv.PM = MT1, Grupo plan (INGPR) = AR1, Resp.pto.trab. = C14-0001, fechas."""
    try:
        session.findById(f"{HEADER_BASE}/subHEADER:SAPLCOIH:0154/ctxtCAUFVD-ILART").Text = CL_ACTV_PM
        _pausa(0.2)
    except Exception as e:
        logger.warning(f"No se pudo escribir Cl.actv.PM: {e}")

    try:
        session.findById(f"{HEADER_BASE}/subHEADER:SAPLCOIH:0154/ctxtCAUFVD-INGPR").Text = GRUPO_PLAN_ARRE
        _pausa(0.2)
    except Exception as e:
        logger.warning(f"No se pudo escribir Grupo plan (INGPR): {e}")

    try:
        session.findById(f"{HEADER_BASE}/subHEADER:SAPLCOIH:0154/ctxtCAUFVD-VAPLZ").Text = PUESTO_RESPONSABLE
        _pausa(0.2)
    except Exception as e:
        logger.warning(f"No se pudo escribir Resp.pto.trab. (VAPLZ): {e}")

    try:
        session.findById(f"{HEADER_BASE}/subTERM:SAPLCOIH:7300/ctxtCAUFVD-GSTRP").Text = fecha_ini
        _pausa(0.2)
        session.findById(f"{HEADER_BASE}/subTERM:SAPLCOIH:7300/ctxtCAUFVD-GLTRP").Text = fecha_fin
        _pausa(0.2)
    except Exception as e:
        logger.warning(f"No se pudieron escribir fechas: {e}")

    session.findById("wnd[0]").sendVKey(VKEY_ENTER)
    _pausa(PAUSA_L)
    _confirmar_advertencias(session)
    _descartar_popup_cambios(session)


def _ir_a_pestana_oper(session) -> bool:
    """Activa la pestaña Oper. tolerando el warning de fecha."""
    tab = (
        "wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1100"
        "/tabsTS_1100/tabpVGUE"
    )
    if _tabla_oper_disponible(session):
        return True
    try:
        session.findById(tab).Select()
        _pausa(PAUSA_L)
    except Exception as e:
        logger.warning(f"Error seleccionando pestaña Oper: {e}")
    for intento in range(15):
        _confirmar_advertencias(session)
        if _tabla_oper_disponible(session):
            logger.info(f"Pestaña Oper. activada (intento {intento})")
            return True
        try:
            session.findById("wnd[0]").sendVKey(VKEY_ENTER)
        except Exception:
            pass
        _pausa(PAUSA)
    logger.warning("No se pudo activar la pestaña Oper.")
    return False


def _escribir_operacion_fila(session, fila: int, clave: str, duracion: str) -> None:
    try:
        session.findById(f"{TABLA_OPER}/{COL_CLAVE.format(fila=fila)}").Text = clave
        _pausa(0.2)
        session.findById(f"{TABLA_OPER}/{COL_DURACION.format(fila=fila)}").Text = duracion
        _pausa(0.2)
    except Exception as e:
        logger.warning(f"Error escribiendo fila {fila} (clave={clave}, dur={duracion}): {e}")


def _cargar_operaciones(session, fila: FilaAceptarPlantacion) -> int:
    """
    Carga las dos claves del Drive en Oper., duración SIEMPRE 1:
      - fila 0: clave_1 (col V)
      - fila 1: clave_2 (col W)
    Devuelve cuántas filas se escribieron. La 1ª (col V) es la que lleva la
    ampliación después.
    """
    if not _tabla_oper_disponible(session):
        _ir_a_pestana_oper(session)

    siguiente = 0
    if fila.clave_1.strip():
        _escribir_operacion_fila(session, siguiente, fila.clave_1.strip(), DURACION_OPER)
        siguiente += 1
    else:
        logger.warning(f"Fila {fila.row_index}: clave_1 (col V) vacía — omitida en Oper")

    if fila.clave_2.strip():
        _escribir_operacion_fila(session, siguiente, fila.clave_2.strip(), DURACION_OPER)
        siguiente += 1
    else:
        logger.info(f"Fila {fila.row_index}: clave_2 (col W) vacía — omitida en Oper")

    if siguiente == 0:
        logger.warning(
            f"Fila {fila.row_index}: NINGUNA clave para cargar en Oper "
            "— la orden quedará sin operaciones"
        )
        return 0

    session.findById("wnd[0]").sendVKey(VKEY_ENTER)
    _pausa(PAUSA_L)
    _manejar_popup_texto_estandar(session)
    return siguiente


def _primera_fila_oper_vacia(session, max_filas: int = 20) -> int:
    """
    Devuelve el índice de la 1ª fila SIN clave en la tabla Oper. Si no puede
    leer ninguna celda (tabla recién dibujada), asume 0.
    """
    for i in range(max_filas):
        try:
            valor = session.findById(f"{TABLA_OPER}/{COL_CLAVE.format(fila=i)}").Text.strip()
        except Exception:
            return i
        if not valor:
            return i
    return max_filas


def _agregar_clave_oper(session, clave: str) -> bool:
    """
    Agrega una clave de operación (duración 1) en la 1ª fila vacía de Oper.
    Usado en Caso C para sumar la clave de col W al ARME (Guido 24/06/2026:
    "se puede poner la clave tranquilamente desde el ARME").
    Devuelve True si la escribió.
    """
    if not _ir_a_pestana_oper(session):
        logger.warning("No se pudo abrir Oper para agregar la clave de col W")
        return False
    idx = _primera_fila_oper_vacia(session)
    _escribir_operacion_fila(session, idx, clave, DURACION_OPER)
    session.findById("wnd[0]").sendVKey(VKEY_ENTER)
    _pausa(PAUSA_L)
    _manejar_popup_texto_estandar(session)
    logger.info(f"ARME: clave de col W '{clave}' agregada en Oper fila {idx} (dur {DURACION_OPER})")
    return True


def _completar_ampliacion_especie(session, especie: str) -> None:
    """
    Completa la pantalla 'Datos de usuario' de la ampliación: clave de campo
    ARB-DG y especie (USR00). NO toca altura/DAP (a diferencia de puntuales).
    """
    try:
        # Poner la clave de campo ARB-DG y SIEMPRE mandar Enter: aunque venga
        # precargada, el Enter es lo que ACTIVA los campos de usuario (USR00…).
        # Si no, escribir USR00 falla con "invalid argument" (calibrado 24/06).
        session.findById(f"{AMPLIACION_BASE}/ctxtAFVGD-SLWID").Text = CLAVE_AMPLIACION
        session.findById("wnd[0]").sendVKey(VKEY_ENTER)
        _pausa(PAUSA_L)
        campo = session.findById(f"{AMPLIACION_BASE}/ctxtAFVGD-USR00")
        # USR00 ("Especie común") tiene largo máximo: si la especie lo supera,
        # SAP rechaza el .Text con "invalid argument". Truncamos al MaxLength.
        valor = especie
        try:
            maxlen = int(campo.MaxLength)
            if maxlen and len(valor) > maxlen:
                logger.warning(
                    f"Especie '{especie}' ({len(especie)}) supera el máx del campo "
                    f"({maxlen}) — se trunca a '{especie[:maxlen]}'"
                )
                valor = valor[:maxlen]
        except Exception:
            pass
        campo.Text = valor
        _pausa(0.2)
        logger.info(f"Ampliación: ARB-DG · especie (USR00, máx {getattr(campo,'MaxLength','?')}) = '{valor}'")
    except Exception as e:
        logger.warning(f"Error completando Ampliación (especie): {e}")
        _dump_arbol_wnd(session, "wnd[0]", "_acept_ampliacion_fail_dump.txt")


def _cargar_ampliacion_primera_clave(session, especie: str) -> None:
    """
    Abre la Ampliación sobre la 1ª fila de Oper. (col V) y carga la especie.
    Si no hay especie, no hace nada.
    """
    if not especie.strip():
        logger.info("Sin especie (col T) — se omite la Ampliación")
        return
    _ir_a_pestana_oper(session)
    _seleccionar_fila_oper(session, 0)
    _abrir_ampliacion(session)
    _completar_ampliacion_especie(session, especie.strip())
    _volver(session)  # F3 desde Ampliación vuelve a la pestaña Oper.


def _completar_emplazamiento(session, periodo: str) -> None:
    """Pestaña Emplaz.: respeta 0022/C14 precargado, escribe campo clasif. = MM/AAAA."""
    if not _seleccionar_tab(session, "tabpILOA"):
        logger.warning("No se pudo abrir pestaña Emplaz.")
        return
    sub = (
        "tabsTS_1100/tabpILOA/ssubSUB_AUFTRAG:SAPLCOIH:1150"
        "/subILOA:SAPMILA0:7000/txtILOA-EQFNR"
    )
    for level in NIVELES_ORDEN:
        path = (
            f"wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:{level}/{sub}"
        )
        try:
            session.findById(path).Text = periodo
            _pausa(0.2)
            logger.info(f"Emplazamiento: campo clasif. (EQFNR) = {periodo}")
            return
        except Exception:
            continue
    logger.warning("No se pudo escribir EQFNR en Emplaz.")


def _asegurar_emplazamiento(session, periodo: str) -> None:
    """
    Garantiza que el campo clasif. (ILOA-EQFNR, MM/AAAA) de la pestaña Emplaz. esté
    cargado ANTES de grabar. Solo escribe si está vacío — si la orden lo heredó de
    su superior, se respeta lo que trajo.

    Hace falta en el ARME: normalmente lo hereda de la ARRE, pero cuando la ARRE es
    de un mes viejo el ARME nace con el campo vacío y SAP rechaza el Grabar con
    "Campo clasificación (solapa emplazamiento) obligatorio." — con la orden ya
    creada en pantalla y sin número, lo que se leía como "ARME vacío / falso
    positivo IW36" (calibrado 27/07/2026 contra la ARRE 408313149, de abril).
    """
    if not _seleccionar_tab(session, "tabpILOA"):
        logger.warning("No se pudo abrir pestaña Emplaz. para revisar el campo clasif.")
        return
    _confirmar_advertencias(session)
    campo = _buscar_control(session, "txtILOA-EQFNR")
    if campo is None:
        logger.warning("No se encontró el campo clasif. (ILOA-EQFNR) en Emplaz.")
    else:
        try:
            actual = campo.Text.strip()
            if actual:
                logger.info(f"Emplazamiento: campo clasif. ya venía en '{actual}' — se respeta")
            else:
                campo.Text = periodo
                _pausa(0.2)
                logger.info(f"Emplazamiento: campo clasif. estaba vacío -> '{periodo}'")
        except Exception as e:
            logger.warning(f"No se pudo revisar/escribir el campo clasif.: {e}")
    _seleccionar_tab(session, "tabpIHKZ")   # volver a Datos cab.


def _leer_numero_orden(session) -> str:
    """Lee el nº de orden (CAUFVD-AUFNR) — antes de guardar trae temporal '%...'."""
    return _leer_campo(session, ID_AUFNR_LECTURA).strip()


def _fijar_status_orden_scroll(session, codigo_status: str) -> bool:
    """
    Igual que `_fijar_status_orden` (sap_client) pero SCROLLEA la tabla de status
    para alcanzar códigos fuera de la ventana visible. Hace falta para `ACEP`
    ("Medición Aceptada", núm 80) en el ARME: aparece recién después de pasar a
    TFIN y queda debajo de CANC, fuera de las primeras filas visibles (calibrado
    24/06/2026). Devuelve True si seleccionó el status.
    """
    _seleccionar_tab(session, "tabpIHKZ")
    _confirmar_advertencias(session)

    abierto = False
    for _ in range(3):
        presionado = False
        for path in (BTN_STATUS_ORDEN, BTN_STATUS_ORDEN_OPER):
            try:
                session.findById(path).Press()
                presionado = True
                break
            except Exception:
                continue
        if not presionado:
            logger.error("No se encontró botón de status en la orden")
            return False
        _pausa(PAUSA_L)
        try:
            session.findById(STATUS_ORDEN_TABLA)
            abierto = True
            break
        except Exception:
            _confirmar_advertencias(session)
            _pausa(PAUSA)
    if not abierto:
        logger.warning(f"No se pudo abrir Modificar status para {codigo_status}")
        return False

    seleccionado = False
    try:
        tabla = session.findById(STATUS_ORDEN_TABLA)
        total = tabla.RowCount
        pos = 0
        while pos < total and not seleccionado:
            try:
                tabla.verticalScrollbar.Position = pos
            except Exception:
                pass
            _pausa(0.3)
            tabla = session.findById(STATUS_ORDEN_TABLA)
            vis = max(tabla.VisibleRowCount, 1)
            for r in range(vis):
                try:
                    code = session.findById(
                        f"{STATUS_ORDEN_TABLA}/txtJEST_BUF_E-ETX04[1,{r}]").Text.strip().upper()
                except Exception:
                    continue
                if code == codigo_status.upper():
                    session.findById(
                        f"{STATUS_ORDEN_TABLA}/radJ_STMAINT-ANWS[0,{r}]").Select()
                    seleccionado = True
                    logger.info(
                        f"Status orden (scroll): seleccionado {codigo_status} (abs {pos + r})")
                    break
            pos += vis
        if not seleccionado:
            logger.warning(f"Status '{codigo_status}' no encontrado (con scroll)")
    except Exception as e:
        logger.error(f"Error en Modificar status (scroll): {e}")
        _dump_arbol_wnd(session, "wnd[0]", f"_acept_status_{codigo_status}_dump.txt")

    _enter(session, 1)
    try:
        session.findById(STATUS_ORDEN_TABLA)
        _volver(session)
    except Exception:
        pass
    return seleccionado


# ---------------------------------------------------------------------------
# Caso A — IW31: crear orden ARRE desde cero
# ---------------------------------------------------------------------------

def crear_orden_iw31(fila: FilaAceptarPlantacion) -> str:
    """Crea una orden ARRE en IW31 desde cero (sin aviso). Devuelve el nº de orden."""
    session = _get_session()
    fecha_ini, fecha_fin = _fechas_mes_actual()
    periodo = _mes_anio_actual()
    titulo = _titulo_iw31(fila.direccion)

    logger.info(f"ACEPTAR PLANT. IW31: creando ARRE para fila {fila.row_index} ('{titulo}')")
    _reset_a_menu_principal(session)
    _ir_a_transaccion(session, "IW31")

    try:
        _escribir_campo(session, ID_IW31_CLASE_ORDEN, CLASE_ORDEN_ARRE)
    except Exception as e:
        logger.error(f"IW31: no se pudo escribir clase de orden: {e}")
        _dump_arbol_wnd(session, "wnd[0]", "_acept_iw31_acceso_dump.txt")
        raise

    escrita = False
    for path in (ID_IW31_UBICACION_TEC, ID_IW31_UBICACION_TEC_ALT):
        try:
            _escribir_campo(session, path, UBICACION_TECNICA)
            escrita = True
            break
        except Exception:
            continue
    if not escrita:
        logger.error("IW31: no se pudo escribir Ubicación técnica — dump")
        _dump_arbol_wnd(session, "wnd[0]", "_acept_iw31_ubic_tec_dump.txt")
        raise RuntimeError("Ubicación técnica no escrita en IW31")

    _enter(session, 1)
    _pausa(PAUSA_L)
    _confirmar_advertencias(session)
    _descartar_popup_cambios(session)

    _escribir_titulo_orden(session, titulo)
    _completar_cabecera_orden(session, fecha_ini, fecha_fin)

    _ir_a_pestana_oper(session)
    _cargar_operaciones(session, fila)
    _cargar_ampliacion_primera_clave(session, fila.especie)

    _completar_emplazamiento(session, periodo)

    _seleccionar_tab(session, "tabpIHKZ")
    _fijar_status_orden(session, "VERI")
    _fijar_status_orden(session, "PROG")

    numero_orden = _leer_numero_orden(session)
    _guardar(session)
    if not numero_orden or numero_orden.startswith("%"):
        numero_orden = _extraer_numero_orden(_barra_estado(session))

    logger.info(f"ACEPTAR PLANT. IW31: orden creada = {numero_orden}")
    return numero_orden


# ---------------------------------------------------------------------------
# Caso B — IW22: crear orden ARRE desde un aviso existente
# ---------------------------------------------------------------------------

def crear_orden_desde_aviso(fila: FilaAceptarPlantacion) -> str:
    """
    Caso B — la fila trae nº de aviso en col C pero no hay orden todavía.
      1. IW22 → abrir aviso → INIC→PLAN→VERI → guardar → reabrir
      2. Ícono crear orden → popup clase orden (ARRE / C14-0001)
      3. Completar la orden igual que Caso A (cabecera + Oper + ampliación +
         emplaz + status), arrancando desde la pantalla de la orden ya abierta.
    NO se modifica el título original del aviso.
    """
    session = _get_session()
    fecha_ini, fecha_fin = _fechas_mes_actual()
    periodo = _mes_anio_actual()
    aviso = fila.aviso.strip()

    logger.info(f"ACEPTAR PLANT. IW22: creando orden desde aviso {aviso} (fila {fila.row_index})")
    _reset_a_menu_principal(session)
    _ir_a_transaccion(session, "IW22")

    _escribir_campo(session, "wnd[0]/usr/ctxtRIWO00-QMNUM", aviso)
    _enter(session, 1)

    estado_actual = _leer_campo(
        session, "wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/txtRIWO00-ASTXT"
    )
    if "VERI" not in estado_actual:
        if "PLAN" not in estado_actual:
            _fijar_status(session, "PLAN")
        _fijar_status(session, "VERI")

    logger.info("IW22: guardando aviso (menú Aviso PM > Grabar)")
    session.findById("wnd[0]/mbar/menu[0]/menu[7]").Select()
    _pausa(PAUSA_L)

    _enter(session, 1)

    # Crear orden desde el ícono. El popup de clase de orden (wnd[1]) a veces tarda
    # o queda tapado por una advertencia intermedia → reintentar esperándolo, y
    # re-apretar el ícono si todavía no apareció (idempotente: abre el mismo popup).
    _presionar_boton(session, "wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/btnXICON_ORDER")
    _pausa(PAUSA_L)

    popup_ok = False
    for intento in range(5):
        _confirmar_advertencias(session)
        try:
            session.findById("wnd[1]/usr/ctxtRIWO00-AUART")
            popup_ok = True
            break
        except Exception:
            pass
        logger.info(f"Popup clase de orden aún no aparece (intento {intento}) — reintentando")
        try:
            _presionar_boton(session, "wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/btnXICON_ORDER")
        except Exception:
            pass
        _pausa(PAUSA_L)

    if not popup_ok:
        logger.error(f"Popup clase de orden no apareció para el aviso {aviso} (5 intentos)")
        _dump_arbol_wnd(session, "wnd[0]", "_acept_iw22_sin_popup_wnd0.txt")
        raise RuntimeError(f"No apareció el popup de clase de orden para el aviso {aviso}")

    try:
        session.findById("wnd[1]/usr/ctxtRIWO00-AUART").Text = CLASE_ORDEN_ARRE
        _pausa(0.2)
        session.findById("wnd[1]/usr/ctxtRIWO00-GEWRK").Text = PUESTO_RESPONSABLE
        _pausa(0.2)
        session.findById("wnd[1]").sendVKey(VKEY_ENTER)
        _pausa(PAUSA_L)
        session.findById("wnd[0]").sendVKey(VKEY_ENTER)
        _pausa(PAUSA_L)
    except Exception as e:
        logger.error(f"Popup clase de orden falló al completarlo: {e}")
        _dump_arbol_wnd(session, "wnd[0]", "_acept_iw22_popup_clase_dump.txt")
        raise

    # NO se reescribe título (Caso B: no se toca el título del aviso).
    _completar_cabecera_orden(session, fecha_ini, fecha_fin)
    _ir_a_pestana_oper(session)
    _cargar_operaciones(session, fila)
    _cargar_ampliacion_primera_clave(session, fila.especie)
    _completar_emplazamiento(session, periodo)
    _seleccionar_tab(session, "tabpIHKZ")

    _fijar_status_orden(session, "VERI")
    _fijar_status_orden(session, "PROG")

    numero_orden = _leer_numero_orden(session)
    _guardar(session)
    if not numero_orden or numero_orden.startswith("%"):
        numero_orden = _extraer_numero_orden(_barra_estado(session))

    logger.info(f"ACEPTAR PLANT. IW22: orden creada = {numero_orden}")
    return numero_orden


# ---------------------------------------------------------------------------
# IW36 — crear ARME y ACEPTAR (común a los 3 casos)
# ---------------------------------------------------------------------------

def crear_arme_iw36_aceptado(numero_orden: str, titulo: str, clave_extra: str = "") -> str:
    """
    Crea el ARME vinculado a `numero_orden` y lo ACEPTA. Para aceptar plantaciones:
      - Cl.actv.PM (ILART)         = MT1
      - Grupo plan (INGPR)         = AR3   (acepta la orden)
      - Resp. pto. trab. (VAPLZ)   = AR-MA-14
      - Status: INIC → EJEC → TFIN → ACEP → liberar (menú Orden > Liberar) → grabar.

    `clave_extra` (opcional): clave de operación a agregar en la Oper del ARME.
    Se usa en Caso C para sumar la clave de col W sin tocar la ARRE (Guido
    24/06/2026: "se puede poner la clave tranquilamente desde el ARME"). En
    Caso A/B se deja vacío (las claves V+W ya van en la ARRE).

    Devuelve el nº de ARME, validando que no coincida con el nº de orden
    (defensa contra el falso positivo de sesión 12 — [[feedback_arme_falso_positivo]]).
    """
    session = _get_session()
    logger.info(f"ACEPTAR PLANT. IW36: creando ARME (a aceptar) para orden {numero_orden}")

    _reset_a_menu_principal(session)
    _ir_a_transaccion(session, "IW36")

    try:
        session.findById("wnd[0]/usr/ctxtAUFPAR-PM_AUFART").Text = CLASE_ORDEN_ARME
        _pausa(0.2)
        session.findById("wnd[0]/usr/ctxtCAUFVD-MAUFNR").Text = numero_orden
        _pausa(0.2)
        try:
            session.findById("wnd[0]/usr/ctxtRC62C-REFNR").Text = numero_orden
            _pausa(0.2)
        except Exception:
            pass
    except Exception as e:
        logger.error(f"IW36 acceso: error escribiendo campos: {e}")
        _dump_arbol_wnd(session, "wnd[0]", "_acept_iw36_acceso_dump.txt")
        raise

    _enter(session, 1)
    _pausa(PAUSA_L)
    _manejar_popup_texto_estandar(session)

    KOPF = KOPF_BASE
    HEADER = HEADER_BASE + "/subHEADER:SAPLCOIH:0154"

    titulo_limpio = _normalizar_titulo(titulo)
    try:
        _set_ktext(session, f"{KOPF}/txtCAUFVD-KTEXT", titulo_limpio)
    except Exception as e:
        logger.warning(f"No se pudo escribir título del ARME: {e}")

    try:
        session.findById(f"{HEADER}/ctxtCAUFVD-ILART").Text = CL_ACTV_PM
        _pausa(0.2)
    except Exception as e:
        logger.warning(f"No se pudo escribir Cl.actv.PM del ARME: {e}")

    try:
        session.findById(f"{HEADER}/ctxtCAUFVD-INGPR").Text = GRUPO_PLAN_ARME
        _pausa(0.2)
    except Exception as e:
        logger.warning(f"No se pudo escribir Grupo plan del ARME: {e}")

    try:
        session.findById(f"{HEADER}/ctxtCAUFVD-VAPLZ").Text = RESPONSABLE_ARME
        _pausa(0.2)
    except Exception as e:
        logger.warning(f"No se pudo escribir Responsable del ARME: {e}")

    _enter(session, 1)
    _confirmar_advertencias(session)
    _manejar_popup_texto_estandar(session)

    # Caso C: agregar la clave de col W en la Oper del ARME (sin tocar la ARRE).
    if clave_extra and clave_extra.strip() and not clave_extra.strip().startswith("#"):
        _agregar_clave_oper(session, clave_extra.strip())
        _seleccionar_tab(session, "tabpIHKZ")  # volver a Datos cab. para el status
    elif clave_extra:
        logger.info(f"ARME: clave extra '{clave_extra}' inválida/vacía — no se agrega")

    # El campo clasif. de Emplaz. es obligatorio para grabar. Normalmente el ARME
    # lo hereda de la ARRE; si la ARRE es de un mes viejo puede venir vacío y el
    # Grabar se rechaza dejando la orden sin número (ver `_asegurar_emplazamiento`).
    _asegurar_emplazamiento(session, _mes_anio_actual())

    # Status ARME para ACEPTAR: INIC → EJEC → TFIN → ACEP.
    # Se usa el setter con scroll porque ACEP (núm 80) aparece después de TFIN
    # y queda fuera de las filas visibles de la tabla de status.
    _fijar_status_orden_scroll(session, "INIC")
    for codigo in STATUS_ARME_ACEPTAR:
        _fijar_status_orden_scroll(session, codigo)

    # Liberar (menú Orden > Liberar — F8 no anda, ver puntuales sesión 6)
    try:
        session.findById("wnd[0]/mbar/menu[0]/menu[9]/menu[1]").Select()
        _pausa(PAUSA_L)
        logger.info("ARME: liberación disparada por menú Orden > Liberar")
    except Exception as e:
        logger.warning(f"No se pudo liberar el ARME via menú: {e}")
    try:
        session.findById("wnd[1]").sendVKey(VKEY_ENTER)
        _pausa(PAUSA)
    except Exception:
        pass

    _guardar(session)

    barra = _barra_estado(session)
    logger.debug(f"Barra estado IW36: '{barra}'")
    numero_arme = _extraer_numero_orden(barra)

    if not numero_arme:
        # Sin número = SAP no grabó. El motivo está en la barra (ej. "Campo
        # clasificación (solapa emplazamiento) obligatorio.") — loguearlo es lo
        # que evita tener que reproducir el fallo a mano para diagnosticarlo.
        logger.error(f"IW36 no devolvió nº de ARME. Mensaje de SAP: '{barra}'")

    if numero_arme and numero_arme == numero_orden:
        logger.error(
            f"ACEPTAR PLANT. IW36: nº de ARME leído coincide con nº de orden "
            f"({numero_orden}) — IW36 probablemente no abrió la pantalla del ARME. "
            "Devuelvo string vacío para que el caller aborte sin tocar Drive."
        )
        return ""

    logger.info(f"ACEPTAR PLANT. IW36: ARME creado y aceptado = {numero_arme}")
    return numero_arme


# ---------------------------------------------------------------------------
# Caso D — IW32: aceptar un ARME que YA existe
# ---------------------------------------------------------------------------

def _buscar_control(session, nombre_id: str, raiz: str = "wnd[0]/usr"):
    """
    Busca un control por el último tramo de su Id (ej. 'ctxtCAUFVD-INGPR')
    recorriendo el árbol de la pantalla. Evita hardcodear el nivel de subpantalla
    (1100/1107) y el `subHEADER`, que cambian según cómo se llegó a la orden
    (IW31 recién creada vs. IW32 sobre una orden existente).
    """
    try:
        pila = [session.findById(raiz)]
    except Exception:
        return None
    while pila:
        nodo = pila.pop()
        try:
            if nodo.Id.rsplit("/", 1)[-1] == nombre_id:
                return nodo
        except Exception:
            pass
        try:
            for i in range(nodo.Children.Count):
                pila.append(nodo.Children(i))
        except Exception:
            pass
    return None


def _leer_status_usuario(session) -> str:
    """Status de usuario de la orden abierta (CAUFVD-ASTTX). '' si no se puede leer."""
    ctrl = _buscar_control(session, "txtCAUFVD-ASTTX")
    try:
        return ctrl.Text.strip() if ctrl is not None else ""
    except Exception:
        return ""


def _abrir_orden_iw32(session, numero_orden: str) -> bool:
    """Abre `numero_orden` en IW32 (modificar). True si entró al detalle."""
    _reset_a_menu_principal(session)
    _ir_a_transaccion(session, "IW32")
    escrito = False
    for cid in ("wnd[0]/usr/ctxtCAUFVD-AUFNR", "wnd[0]/usr/txtCAUFVD-AUFNR"):
        try:
            session.findById(cid).Text = numero_orden
            escrito = True
            break
        except Exception:
            continue
    if not escrito:
        logger.error(f"IW32: no se encontró el campo de acceso para la orden {numero_orden}")
        _dump_arbol_wnd(session, "wnd[0]", "_acept_iw32_acceso_dump.txt")
        return False
    _enter(session, 1)
    _pausa(PAUSA_L)
    _confirmar_advertencias(session)
    leido = _buscar_control(session, "txtCAUFVD-AUFNR")
    try:
        abierta = leido is not None and leido.Text.strip().lstrip("0") == numero_orden.strip().lstrip("0")
    except Exception:
        abierta = False
    if not abierta:
        logger.error(
            f"IW32: no se abrió el detalle de la orden {numero_orden} "
            f"(barra: '{_barra_estado(session)}')"
        )
        return False
    return True


def _verificar_arme_aceptado(numero_arme: str) -> bool:
    """
    Reabre el ARME en IW33 (visualizar) y confirma que el status de usuario quedó
    en ACEP. Defensa anti falso positivo: sin esto, un ACEP que no commitea deja
    el Drive marcado REOK con SAP sin aceptar (mismo patrón de las sesiones 12 y 20).
    """
    session = _get_session()
    _reset_a_menu_principal(session)
    _ir_a_transaccion(session, "IW33")
    for cid in ("wnd[0]/usr/ctxtCAUFVD-AUFNR", "wnd[0]/usr/txtCAUFVD-AUFNR"):
        try:
            session.findById(cid).Text = numero_arme
            break
        except Exception:
            continue
    _enter(session, 1)
    _pausa(PAUSA_L)
    estado = _leer_status_usuario(session)
    logger.info(f"Verificación ARME {numero_arme}: status usuario = '{estado}'")
    return "ACEP" in estado.upper()


def aceptar_arme_existente(fila: FilaAceptarPlantacion) -> str:
    """
    Caso D — la fila ya tiene ARRE (col D) y ARME (col E): los creó "agrandar
    plantera" (`main_plantaciones.py`), que deja el ARME en status EJEC, con grupo
    planificador ARC y SIN la ampliación ARB-DG. Acá no se crea nada: se abre ese
    ARME en IW32 y se lo acepta.

    Secuencia confirmada por Guido (27/07/2026):
        1. agregar la especie del árbol (ampliación ARB-DG, col T) desde IW32;
        2. recién ahí cambiar el grupo planificador a AR3;
        3. y después el paso de status EJEC → TFIN → ACEP.

    NO se libera: estos ARMEs ya vienen con status de sistema LIB (verificado en
    IW33 sobre 408333153 y 408333155 el 27/07/2026).

    Devuelve el nº de ARME si quedó verificado en ACEP, o "" si no (para que el
    orquestador NO marque REOK en el Drive).
    """
    session = _get_session()
    arme = fila.arme.strip()
    logger.info(f"ACEPTAR PLANT. IW32: aceptando ARME existente {arme} (fila {fila.row_index})")

    if not _abrir_orden_iw32(session, arme):
        return ""

    estado_previo = _leer_status_usuario(session)
    logger.info(f"ARME {arme}: status de usuario al abrir = '{estado_previo}'")
    if "ACEP" in estado_previo.upper():
        logger.info(f"ARME {arme} ya estaba en ACEP — nada que hacer, se marca REOK")
        return arme

    # 1. Especie (ampliación ARB-DG) sobre la 1ª operación.
    if fila.especie.strip():
        _cargar_ampliacion_primera_clave(session, fila.especie)
    else:
        logger.warning(
            f"Fila {fila.row_index}: col T (Especie) vacía — no se puede cargar la "
            "ampliación ARB-DG. Si el ARME no la tiene ya, SAP va a rechazar el ACEP."
        )

    # 2. Grupo planificador -> AR3 (los ARMEs de 'agrandar plantera' vienen en ARC).
    _seleccionar_tab(session, "tabpIHKZ")
    _confirmar_advertencias(session)
    ctrl_ingpr = _buscar_control(session, "ctxtCAUFVD-INGPR")
    if ctrl_ingpr is None:
        logger.error(f"ARME {arme}: no se encontró el campo Grupo plan (INGPR)")
        _dump_arbol_wnd(session, "wnd[0]", "_acept_iw32_ingpr_dump.txt")
        return ""
    try:
        actual = ctrl_ingpr.Text.strip()
        if actual.upper() != GRUPO_PLAN_ARME:
            ctrl_ingpr.Text = GRUPO_PLAN_ARME
            _pausa(0.2)
            _enter(session, 1)
            _confirmar_advertencias(session)
            logger.info(f"ARME {arme}: grupo plan '{actual}' -> '{GRUPO_PLAN_ARME}'")
        else:
            logger.info(f"ARME {arme}: grupo plan ya estaba en {GRUPO_PLAN_ARME}")
    except Exception as e:
        logger.error(f"ARME {arme}: no se pudo escribir el grupo plan: {e}")
        return ""

    # 3. Campo clasif. de Emplaz. (obligatorio para grabar) si viniera vacío.
    _asegurar_emplazamiento(session, _mes_anio_actual())

    # 4. Status EJEC -> TFIN -> ACEP (ACEP queda fuera de la ventana visible: scroll).
    for codigo in STATUS_ARME_ACEPTAR:
        if not _fijar_status_orden_scroll(session, codigo):
            logger.warning(f"ARME {arme}: no se pudo fijar el status {codigo}")

    _guardar(session)
    _confirmar_advertencias(session)
    logger.info(f"ARME {arme}: grabado. Barra: '{_barra_estado(session)}'")

    if not _verificar_arme_aceptado(arme):
        logger.error(
            f"ARME {arme}: NO quedó en ACEP después de grabar. No se toca el Drive "
            "(la fila se reintenta en la próxima corrida)."
        )
        return ""

    logger.info(f"ACEPTAR PLANT. IW32: ARME {arme} aceptado y verificado en ACEP")
    return arme


# ---------------------------------------------------------------------------
# Punto de entrada por fila — el orquestador llama a esto
# ---------------------------------------------------------------------------

def procesar_fila(fila: FilaAceptarPlantacion) -> tuple[str, str]:
    """
    Despacha al sub-flujo correcto según `fila.caso()`. Devuelve
    (numero_orden, numero_arme). Si algo falla, devuelve strings vacíos.
    """
    caso = fila.caso()
    logger.info(f"Fila {fila.row_index}: caso = {caso}")

    if caso == "A":
        numero_orden = crear_orden_iw31(fila)
        if not numero_orden:
            return "", ""
        # El título del ARME es el de la orden = col B + " PLAN".
        numero_arme = crear_arme_iw36_aceptado(numero_orden, _titulo_iw31(fila.direccion))
        return numero_orden, numero_arme

    if caso == "B":
        numero_orden = crear_orden_desde_aviso(fila)
        if not numero_orden:
            return "", ""
        # Caso B: el título del aviso no se toca; usamos la dirección como
        # aproximación para el ARME (SAP hereda igual).
        numero_arme = crear_arme_iw36_aceptado(numero_orden, fila.direccion.strip())
        return numero_orden, numero_arme

    if caso == "C":
        # La ARRE ya existe (con la clave de col V). La clave de col W se agrega
        # en la Oper del ARME (Guido 24/06/2026), no en la ARRE.
        numero_orden = fila.arre.strip()
        numero_arme = crear_arme_iw36_aceptado(
            numero_orden, fila.direccion.strip(), clave_extra=fila.clave_2
        )
        return numero_orden, numero_arme

    if caso == "D":
        # Ya está todo creado ("agrandar plantera"): solo aceptar el ARME.
        # Devolvemos la ARRE como nº de orden para que el orquestador vea el par
        # completo; ninguna de las dos se reescribe en el Drive.
        numero_arme = aceptar_arme_existente(fila)
        return fila.arre.strip(), numero_arme

    raise ValueError(
        f"Fila {fila.row_index}: caso indefinido (aviso='{fila.aviso}', "
        f"ARRE='{fila.arre}', ARME='{fila.arme}'). Revisar Drive."
    )
