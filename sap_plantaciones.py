"""
=============================================================================
FLUJO PLANTACIONES — NO MEZCLAR CON PUNTUALES NI CAMPAÑA
=============================================================================

Automatización SAP del flujo de PLANTACIONES (apertura y cierre de plantera).

Este módulo es exclusivo del flujo de PLANTACIONES. NO se usa para puntuales
(ver `sap_client.py`) ni para campaña (ver `_campana_a_poda.py`). Cuando el
usuario pida "corrida de plantaciones" se usa este archivo y `main_plantaciones.py`.

Cubre tres sub-casos (decidido por `FilaPlantacion.caso()`):

  Caso A — IW31 (crear orden ARRE desde cero) + IW36 (crear ARME)
  Caso B — IW22 (crear orden ARRE desde un aviso) + IW36 (crear ARME)
  Caso C — solo IW36 (la orden ARRE ya existe en col D)

Constantes SAP del flujo (confirmadas con Guido 05/06/2026):
  - Clase de orden:                    ARRE / ARME
  - Ubicación técnica (IW31):          B-VP (texto fijo)
  - Puesto de trabajo responsable:     C14-0001
  - Clave actividad PM (Cl.actv.PM):   MT1
  - Grupo planificador ARRE (INGPR):   AR1
  - Grupo planificador ARME:           ARC
  - Responsable pto. trab. ARME:       AR-MA-14
  - Status orden ARRE:                 INIC → VERI → PROG
  - Status ARME:                       INIC → EJEC + liberar (menú) + grabar
  - Emplazamiento (IW31):              0022 área empresas C14 (precargado)
                                       + Campo clasif. = MM/AAAA del mes actual
  - Sin Ampliación (NO se entra a la pantalla Ampliación)
  - Sin parche defensivo de INGRP del aviso (Caso B): Guido no lo mencionó —
    si SAP llega a dispararlo, se reevalúa
  - Título de la orden = literal de col B del Drive (sin sufijo).
    En Caso B (con aviso) NO se modifica el título del aviso.
"""

import logging
import time
import calendar
from datetime import date

# Reutilizamos helpers genéricos (sesión, vkeys, status de orden, popups,
# advertencias, lectura de barra, dump de árbol). Esos helpers ya están
# probados en producción para puntuales y no contienen lógica específica de
# ese flujo — son utilitarios neutros.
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
    # Vinculación de avisos (Guido 21/08/2026): cuando la col C trae 2 o 3
    # avisos, los extra se pegan en la pestaña Objetos de la orden. Se importan
    # de sap_client igual que el resto de los helpers de pantalla de este módulo.
    _preparar_aviso_secundario,
    _vincular_avisos,
    verificar_vinculacion,
    _fijar_status_orden,     # status de la ORDEN / ARME (pantalla completa)
    _manejar_popup_texto_estandar,
    _seleccionar_tab,
    _seleccionar_fila_oper,
    _tabla_oper_disponible,
    _dump_arbol_wnd,
    PAUSA,
    PAUSA_L,
    VKEY_ENTER,
    VKEY_BACK,
    VKEY_SAVE,
    TABLA_OPER,
    COL_CLAVE,
    COL_DURACION,
    NIVELES_ORDEN,
)

from plantaciones_client import FilaPlantacion

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Constantes SAP — FLUJO PLANTACIONES
# ---------------------------------------------------------------------------

CLASE_ORDEN_ARRE        = "ARRE"
CLASE_ORDEN_ARME        = "ARME"
UBICACION_TECNICA       = "B-VP"      # IW31 — texto fijo
PUESTO_RESPONSABLE      = "C14-0001"
CL_ACTV_PM              = "MT1"       # Cl.actv.PM / ILART (ARRE y ARME)
GRUPO_PLAN_ARRE         = "AR1"       # INGPR de la ARRE
GRUPO_PLAN_ARME         = "ARC"       # INGPR del ARME
RESPONSABLE_ARME        = "AR-MA-14"  # VAPLZ del ARME

# IDs reusados (puntuales los calibró sesión 5/6; misma estructura SAPLCOIH
# para órdenes PM en general, así que los reusamos para plantaciones).
ID_AUFNR_LECTURA = (
    "wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1100"
    "/subSUB_KOPF:SAPLCOIH:1102/txtCAUFVD-AUFNR"
)

# Pantalla "Crear Orden: Acceso" (IW31) — IDs calibrados en vivo 05/06/2026
# (dump `_iw31_acceso_dump.txt`). El campo de clase de orden usa el MISMO ID que
# IW36 (PM_AUFART). El campo de ubic. técnica está dentro de la sub-pantalla
# SAPLCOIH:7100, NO directo en /usr.
ID_IW31_CLASE_ORDEN     = "wnd[0]/usr/ctxtAUFPAR-PM_AUFART"
ID_IW31_UBICACION_TEC   = "wnd[0]/usr/subOBJECT:SAPLCOIH:7100/ctxtCAUFVD-TPLNR"
# Fallback por si en otro entorno la sub-pantalla varía:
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
    """
    Limpia el título antes de pegarlo en SAP.

    Algunas filas (las cargadas vía la nueva planilla de Sharon/Guido) traen
    col B con TABs internos como separador de subcampos (ej.
    `'Sevilla\\t2961\\tExacta'`). Las filas viejas traen texto plano
    (`'Gorriti 5464 LD1'`). Reemplazamos tabs por espacio y colapsamos
    espacios múltiples para que ambos formatos terminen igual en SAP.
    """
    if not texto:
        return ""
    return " ".join(texto.replace("\t", " ").split())


def _escribir_titulo_orden(session, titulo: str) -> None:
    """Escribe el título (KTEXT) de la orden recién abierta."""
    titulo = _normalizar_titulo(titulo)
    try:
        session.findById(f"{KOPF_BASE}/txtCAUFVD-KTEXT").Text = titulo
        _pausa(0.2)
    except Exception as e:
        logger.warning(f"No se pudo escribir título de la orden: {e}")


def _completar_cabecera_orden(session, fecha_ini: str, fecha_fin: str) -> None:
    """
    Cl.actv.PM = MT1, Grupo plan (INGPR) = AR1, Resp.pto.trab. (VAPLZ) = C14-0001,
    Fecha de inicio / fin del mes. Solo aplica a la pantalla de la ORDEN ARRE.
    """
    try:
        session.findById(f"{HEADER_BASE}/subHEADER:SAPLCOIH:0154/ctxtCAUFVD-ILART").Text = CL_ACTV_PM
        _pausa(0.2)
    except Exception as e:
        logger.warning(f"No se pudo escribir Cl.actv.PM: {e}")

    # Grupo planif. y responsable (mismos campos que en ARME — ver puntuales sesión 5)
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

    # Validar con Enter (puede disparar warning "fecha en pasado") y confirmar
    session.findById("wnd[0]").sendVKey(VKEY_ENTER)
    _pausa(PAUSA_L)
    _confirmar_advertencias(session)
    _descartar_popup_cambios(session)


def _ir_a_pestana_oper(session) -> bool:
    """Activa la pestaña Oper. tolerando el warning de fecha (igual que puntuales)."""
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


def _cargar_operaciones_plantacion(session, fila: FilaPlantacion) -> None:
    """
    Carga las dos claves de operaciones del Drive en la pestaña Oper.:
      - fila 0: clave_1 (col Y) con duración cant_1 (col X)
      - fila 1: clave_2 (col AB) con duración cant_2 (col AA)
    Si alguna de las dos viene vacía, se omite (no se escribe esa fila).
    """
    if not _tabla_oper_disponible(session):
        _ir_a_pestana_oper(session)

    siguiente = 0
    if fila.clave_1.strip() and fila.cant_1.strip():
        _escribir_operacion_fila(session, siguiente, fila.clave_1.strip(), fila.cant_1.strip())
        siguiente += 1
    else:
        logger.info(f"Fila {fila.row_index}: clave_1/cant_1 vacías — omitida en Oper")

    if fila.clave_2.strip() and fila.cant_2.strip():
        _escribir_operacion_fila(session, siguiente, fila.clave_2.strip(), fila.cant_2.strip())
        siguiente += 1
    else:
        logger.info(f"Fila {fila.row_index}: clave_2/cant_2 vacías — omitida en Oper")

    if siguiente == 0:
        logger.warning(
            f"Fila {fila.row_index}: NINGUNA clave/cantidad para cargar en Oper "
            "— la orden quedará sin operaciones"
        )
        return

    # Validar (puede disparar el popup "Tomar texto estándar")
    session.findById("wnd[0]").sendVKey(VKEY_ENTER)
    _pausa(PAUSA_L)
    _manejar_popup_texto_estandar(session)


def _completar_emplazamiento(session, periodo: str) -> None:
    """
    Pestaña Emplaz. de la orden — el campo precargado 0022 (C14) se respeta.
    Solo se escribe el campo clasif. con MM/AAAA del mes actual.
    """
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


def _leer_numero_orden(session) -> str:
    """Lee el nº de orden (CAUFVD-AUFNR) — antes de guardar trae temporal '%...'."""
    return _leer_campo(session, ID_AUFNR_LECTURA).strip()


# ---------------------------------------------------------------------------
# Caso A — IW31: crear orden ARRE desde cero
# ---------------------------------------------------------------------------

def crear_orden_iw31(fila: FilaPlantacion) -> str:
    """
    Crea una orden ARRE en IW31 desde cero (sin aviso). Devuelve el nº de orden.
    Usado para Caso A.
    """
    session = _get_session()
    fecha_ini, fecha_fin = _fechas_mes_actual()
    periodo = _mes_anio_actual()
    titulo = fila.direccion.strip()

    logger.info(f"PLANTACIONES IW31: creando orden ARRE para fila {fila.row_index} ('{titulo}')")
    _reset_a_menu_principal(session)
    _ir_a_transaccion(session, "IW31")

    # Pantalla "Crear Orden: Acceso"
    try:
        _escribir_campo(session, ID_IW31_CLASE_ORDEN, CLASE_ORDEN_ARRE)
    except Exception as e:
        logger.error(f"IW31: no se pudo escribir clase de orden: {e}")
        _dump_arbol_wnd(session, "wnd[0]", "_iw31_acceso_dump.txt")
        raise

    # Ubicación técnica = B-VP (texto fijo). Probar IDs alternativos por si cambia.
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
        _dump_arbol_wnd(session, "wnd[0]", "_iw31_ubic_tec_dump.txt")
        raise RuntimeError("Ubicación técnica no escrita en IW31")

    _enter(session, 1)
    _pausa(PAUSA_L)
    _confirmar_advertencias(session)
    _descartar_popup_cambios(session)

    # Pantalla de la orden — completar cabecera
    _escribir_titulo_orden(session, titulo)
    _completar_cabecera_orden(session, fecha_ini, fecha_fin)

    # Pestaña Oper.
    _ir_a_pestana_oper(session)
    _cargar_operaciones_plantacion(session, fila)

    # Emplazamiento
    _completar_emplazamiento(session, periodo)

    # Volver a Datos cab. para fijar status
    _seleccionar_tab(session, "tabpIHKZ")

    # Status orden: INIC → VERI → PROG
    _fijar_status_orden(session, "VERI")
    _fijar_status_orden(session, "PROG")

    # Leer número antes de guardar
    numero_orden = _leer_numero_orden(session)

    # Grabar
    _guardar(session)

    # Si el nº venía temporal, sacarlo de la barra de estado
    if not numero_orden or numero_orden.startswith("%"):
        numero_orden = _extraer_numero_orden(_barra_estado(session))

    logger.info(f"PLANTACIONES IW31: orden creada = {numero_orden}")
    return numero_orden


# ---------------------------------------------------------------------------
# Caso B — IW22: crear orden ARRE desde un aviso existente
# ---------------------------------------------------------------------------

def crear_orden_desde_aviso(fila: FilaPlantacion) -> str:
    """
    Caso B — la fila trae un nº de aviso en col C pero no hay orden todavía.
    Flujo:
      1. IW22 → abrir aviso → INIC→PLAN→VERI → guardar → reabrir
      2. Ícono crear orden (btnXICON_ORDER) → popup clase orden (ARRE / C14-0001)
      3. Completar la orden (cabecera + Oper + Emplaz + status) — igual que Caso A
         pero arrancando desde la pantalla de la orden ya abierta.

    NO se modifica el título original del aviso (decisión confirmada con Guido).
    """
    session = _get_session()
    fecha_ini, fecha_fin = _fechas_mes_actual()
    periodo = _mes_anio_actual()
    aviso = fila.aviso.strip()

    logger.info(f"PLANTACIONES IW22: creando orden desde aviso {aviso} (fila {fila.row_index})")

    # Avisos extra de la col C (Guido 21/08/2026): se llevan a VERI ANTES de
    # tocar el principal, así sabemos con cuáles contamos. Los que no lleguen a
    # VERI no se vinculan y salen en el informe de Guido; la orden se crea igual
    # con los que sí (decisión 21/08/2026).
    crear_orden_desde_aviso._ultimos_vinculados = []      # type: ignore[attr-defined]
    crear_orden_desde_aviso._ultimos_no_vinculados = []   # type: ignore[attr-defined]
    a_vincular = []
    for extra in getattr(fila, "avisos_secundarios", []):
        estado_sec = _preparar_aviso_secundario(session, extra)
        if estado_sec == "ok":
            a_vincular.append(extra)
        else:
            motivo = ("ya tiene orden propia o está cerrado en SAP"
                      if estado_sec == "skip"
                      else "no se pudo llevar a VERI (ver el detalle arriba)")
            crear_orden_desde_aviso._ultimos_no_vinculados.append(  # type: ignore[attr-defined]
                (extra, motivo))
            logger.warning(f"El aviso {extra} no se va a vincular: {motivo}")

    _reset_a_menu_principal(session)
    _ir_a_transaccion(session, "IW22")

    # Campo aviso en pantalla de acceso
    _escribir_campo(session, "wnd[0]/usr/ctxtRIWO00-QMNUM", aviso)
    _enter(session, 1)

    # Avanzar status del aviso INIC → PLAN → VERI (si hace falta)
    estado_actual = _leer_campo(
        session, "wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/txtRIWO00-ASTXT"
    )
    if "VERI" not in estado_actual:
        if "PLAN" not in estado_actual:
            _fijar_status(session, "PLAN")
        _fijar_status(session, "VERI")

    # Guardar aviso por menú Aviso PM > Grabar
    logger.info("IW22: guardando aviso (menú Aviso PM > Grabar)")
    session.findById("wnd[0]/mbar/menu[0]/menu[7]").Select()
    _pausa(PAUSA_L)

    # Reabrir el aviso (el número quedó en el campo de acceso)
    _enter(session, 1)

    # Crear orden desde el ícono al lado del campo "Orden"
    try:
        sbar_pre = session.findById("wnd[0]/sbar")
        logger.info(f"  sbar ANTES btnXICON_ORDER: type='{sbar_pre.MessageType}' text='{sbar_pre.Text}'")
    except Exception:
        pass
    _presionar_boton(session, "wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/btnXICON_ORDER")
    _pausa(PAUSA_L)
    try:
        sbar_post = session.findById("wnd[0]/sbar")
        logger.info(f"  sbar DESPUES btnXICON_ORDER: type='{sbar_post.MessageType}' text='{sbar_post.Text}'")
    except Exception:
        pass

    # Popup clase de orden (ARRE / C14-0001) — mismos IDs que puntuales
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
        logger.error(f"Popup clase de orden falló: {e}")
        _dump_arbol_wnd(session, "wnd[1]", "_plant_iw22_popup_clase_dump.txt")
        raise

    # Ahora estamos en la pantalla de la orden. NO se reescribe título
    # (Guido: en Caso B no se toca el título del aviso).
    _completar_cabecera_orden(session, fecha_ini, fecha_fin)
    _ir_a_pestana_oper(session)
    _cargar_operaciones_plantacion(session, fila)
    _completar_emplazamiento(session, periodo)
    if a_vincular:
        vinculados = _vincular_avisos(session, a_vincular)
        crear_orden_desde_aviso._ultimos_vinculados = vinculados  # type: ignore[attr-defined]
        for pendiente in [a for a in a_vincular if a not in vinculados]:
            crear_orden_desde_aviso._ultimos_no_vinculados.append(  # type: ignore[attr-defined]
                (pendiente, "SAP no lo aceptó en la lista de objetos de la orden"))

    _seleccionar_tab(session, "tabpIHKZ")

    _fijar_status_orden(session, "VERI")
    _fijar_status_orden(session, "PROG")

    numero_orden = _leer_numero_orden(session)
    _guardar(session)
    if not numero_orden or numero_orden.startswith("%"):
        numero_orden = _extraer_numero_orden(_barra_estado(session))

    if a_vincular and numero_orden:
        confirmados = verificar_vinculacion(session, numero_orden, a_vincular)
        crear_orden_desde_aviso._ultimos_vinculados = confirmados  # type: ignore[attr-defined]
        for perdido in [a for a in a_vincular if a not in confirmados]:
            crear_orden_desde_aviso._ultimos_no_vinculados.append(  # type: ignore[attr-defined]
                (perdido, "no quedó en la lista de objetos al releer la orden grabada"))

    logger.info(f"PLANTACIONES IW22: orden creada = {numero_orden}")
    return numero_orden


# ---------------------------------------------------------------------------
# IW36 — crear ARME (común a los 3 casos)
# ---------------------------------------------------------------------------

def crear_arme_iw36(numero_orden: str, titulo: str) -> str:
    """
    Crea el ARME vinculado a `numero_orden` en IW36. Para plantaciones:
      - Cl.actv.PM (ILART)         = MT1
      - Grupo plan (INGPR)         = ARC
      - Resp. pto. trab. (VAPLZ)   = AR-MA-14
      - Status: INIC → EJEC → liberar (menú Orden > Liberar) → grabar.

    Devuelve el nº de ARME, validando que no coincida con el nº de orden
    (defensa contra el falso positivo de sesión 12).
    """
    session = _get_session()
    logger.info(f"PLANTACIONES IW36: creando ARME para orden {numero_orden}")

    _ir_a_transaccion(session, "IW36")

    # Pantalla "Crear Suborden: Acceso"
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
        _dump_arbol_wnd(session, "wnd[0]", "_plant_iw36_acceso_dump.txt")
        raise

    _enter(session, 1)
    _pausa(PAUSA_L)
    # Popup "Tomar texto estándar" puede aparecer ya acá — Guido: siempre "Sí"
    _manejar_popup_texto_estandar(session)

    KOPF = KOPF_BASE
    HEADER = HEADER_BASE + "/subHEADER:SAPLCOIH:0154"

    # Título (literal de col B, normalizado: tabs -> espacios, colapso espacios)
    titulo_limpio = _normalizar_titulo(titulo)
    try:
        session.findById(f"{KOPF}/txtCAUFVD-KTEXT").Text = titulo_limpio
        _pausa(0.2)
    except Exception as e:
        logger.warning(f"No se pudo escribir título del ARME: {e}")

    # Cl.actv.PM = MT1
    try:
        session.findById(f"{HEADER}/ctxtCAUFVD-ILART").Text = CL_ACTV_PM
        _pausa(0.2)
    except Exception as e:
        logger.warning(f"No se pudo escribir Cl.actv.PM del ARME: {e}")

    # Grupo plan = ARC
    try:
        session.findById(f"{HEADER}/ctxtCAUFVD-INGPR").Text = GRUPO_PLAN_ARME
        _pausa(0.2)
    except Exception as e:
        logger.warning(f"No se pudo escribir Grupo plan del ARME: {e}")

    # Responsable = AR-MA-14
    try:
        session.findById(f"{HEADER}/ctxtCAUFVD-VAPLZ").Text = RESPONSABLE_ARME
        _pausa(0.2)
    except Exception as e:
        logger.warning(f"No se pudo escribir Responsable del ARME: {e}")

    # Validar
    _enter(session, 1)
    _confirmar_advertencias(session)
    _manejar_popup_texto_estandar(session)

    # Status ARME: INIC → EJEC
    _fijar_status_orden(session, "INIC")
    _fijar_status_orden(session, "EJEC")

    # Liberar (menú Orden > Liberar — F8 no anda, ver puntuales sesión 6)
    try:
        session.findById("wnd[0]/mbar/menu[0]/menu[9]/menu[1]").Select()
        _pausa(PAUSA_L)
        logger.info("ARME: liberación disparada por menú Orden > Liberar")
    except Exception as e:
        logger.warning(f"No se pudo liberar el ARME via menú: {e}")
    # Confirmar popup si aparece
    try:
        session.findById("wnd[1]").sendVKey(VKEY_ENTER)
        _pausa(PAUSA)
    except Exception:
        pass

    # Grabar
    _guardar(session)

    barra = _barra_estado(session)
    logger.debug(f"Barra estado IW36: '{barra}'")
    numero_arme = _extraer_numero_orden(barra)

    # Defensa contra falso positivo de sesión 12: ARME no puede ser igual a la orden
    if numero_arme and numero_arme == numero_orden:
        logger.error(
            f"PLANTACIONES IW36: nº de ARME leído coincide con nº de orden "
            f"({numero_orden}) — IW36 probablemente no abrió la pantalla del ARME. "
            "Devuelvo string vacío para que el caller aborte sin tocar Drive."
        )
        return ""

    logger.info(f"PLANTACIONES IW36: ARME creado = {numero_arme}")
    return numero_arme


# ---------------------------------------------------------------------------
# Punto de entrada por fila — el orquestador llama a esto
# ---------------------------------------------------------------------------

def procesar_fila(fila: FilaPlantacion) -> tuple[str, str]:
    """
    Despacha al sub-flujo correcto según `fila.caso()`. Devuelve
    (numero_orden, numero_arme). Si algo falla, devuelve strings vacíos en lo
    que no se haya podido obtener — el orquestador decide si tocar Drive o no.
    """
    caso = fila.caso()
    logger.info(f"Fila {fila.row_index}: caso = {caso}")

    if caso == "A":
        numero_orden = crear_orden_iw31(fila)
        if not numero_orden:
            return "", ""
        numero_arme = crear_arme_iw36(numero_orden, fila.direccion.strip())
        return numero_orden, numero_arme

    if caso == "B":
        numero_orden = crear_orden_desde_aviso(fila)
        if not numero_orden:
            return "", ""
        # Avisos extra de la col C (Guido 21/08/2026). Los que no se pudieron
        # vincular NO son falla del robot: es un dato que alguien tiene que
        # resolver, así que van al informe semanal de Guido, no a Telegram.
        for _num, _motivo in getattr(crear_orden_desde_aviso, "_ultimos_no_vinculados", []):
            logger.warning(
                f"Fila {fila.row_index} ({fila.direccion or 'sin direccion'}, aviso "
                f"{fila.aviso}): el aviso {_num} no se pudo vincular a la orden "
                f"{numero_orden} porque {_motivo}. Hay que vincularlo a mano en la "
                f"pestaña Objetos, o dejarlo en una fila propia del Drive."
            )
        _vinc = getattr(crear_orden_desde_aviso, "_ultimos_vinculados", [])
        if _vinc:
            logger.info(
                f"Fila {fila.row_index}: avisos vinculados a la orden "
                f"{numero_orden}: {', '.join(_vinc)}"
            )
        # En Caso B el título del ARME es el título de la orden (= título del
        # aviso, que NO modificamos). Como no lo leímos explícitamente, usamos
        # la dirección de col B como aproximación; SAP heredará igual.
        numero_arme = crear_arme_iw36(numero_orden, fila.direccion.strip())
        return numero_orden, numero_arme

    if caso == "C":
        # Solo ARME — la orden ARRE ya existe en col D.
        numero_orden = fila.arre.strip()
        numero_arme = crear_arme_iw36(numero_orden, fila.direccion.strip())
        return numero_orden, numero_arme

    raise ValueError(
        f"Fila {fila.row_index}: caso indefinido (aviso='{fila.aviso}', "
        f"ARRE='{fila.arre}', ARME='{fila.arme}'). Revisar Drive."
    )
