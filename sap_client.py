"""
Automatiza SAP GUI usando la SAP Scripting API (win32com).
Accede a cada campo por su ID interno — no depende de coordenadas ni atajos de teclado.
"""

import time
import logging
import calendar
import re
from datetime import date

import win32com.client

from drive_client import Aviso

logger = logging.getLogger(__name__)

PAUSA = 0.5   # pausa general entre acciones (segundos)
PAUSA_L = 1.2  # pausa larga después de guardar / navegar

# Valores fijos SAP
CLASE_ORDEN_ARRE    = "ARRE"
PUESTO_RESPONSABLE  = "C14-0001"
CLASE_ACTIVIDAD_PM  = "PPU"
CLAVE_AMPLIACION    = "ARB-DG"
CLASE_ORDEN_ARME    = "ARME"
CAMPO_CLAVE_ADD     = "PPU"
GRUPO_PLAN          = "ARC"
RESPONSABLE_ARME    = "AR-MA-14"

# VKeys SAP
VKEY_ENTER  = 0
VKEY_BACK   = 3   # F3
VKEY_SAVE   = 11  # Ctrl+S
VKEY_RELEASE = 8  # F8 (banderita / liberar)


def _get_session():
    sap = win32com.client.GetObject("SAPGUI")
    app = sap.GetScriptingEngine
    conn = app.Children(0)
    return conn.Children(0)


def _pausa(seg: float = PAUSA) -> None:
    time.sleep(seg)


def _ir_a_transaccion(session, tcode: str) -> None:
    session.StartTransaction(tcode)
    _pausa(PAUSA_L)


def _enter(session, veces: int = 1) -> None:
    for _ in range(veces):
        session.findById("wnd[0]").sendVKey(VKEY_ENTER)
        _pausa(PAUSA)


def _volver(session) -> None:
    session.findById("wnd[0]").sendVKey(VKEY_BACK)
    _pausa(PAUSA)


def _guardar(session) -> None:
    session.findById("wnd[0]").sendVKey(VKEY_SAVE)
    _pausa(PAUSA_L)


def _leer_campo(session, id_: str) -> str:
    try:
        return session.findById(id_).Text
    except Exception:
        return ""


def _escribir_campo(session, id_: str, valor: str) -> None:
    session.findById(id_).Text = valor
    _pausa(0.2)


def _presionar_boton(session, id_: str) -> None:
    session.findById(id_).Press()
    _pausa(PAUSA)


def _fechas_mes_actual() -> tuple[str, str]:
    hoy = date.today()
    primer = date(hoy.year, hoy.month, 1)
    ultimo_num = calendar.monthrange(hoy.year, hoy.month)[1]
    ultimo = date(hoy.year, hoy.month, ultimo_num)
    return primer.strftime("%d.%m.%Y"), ultimo.strftime("%d.%m.%Y")


def _mes_anio_actual() -> str:
    return date.today().strftime("%m/%Y")


def _barra_estado(session) -> str:
    try:
        return session.findById("wnd[0]/sbar").Text
    except Exception:
        return ""


def _extraer_numero_orden(texto: str) -> str:
    """Extrae el número de 10 dígitos del mensaje de la barra de estado."""
    match = re.search(r"\b(\d{10})\b", texto)
    if match:
        return match.group(1)
    match = re.search(r"\b(\d{7,12})\b", texto)
    if match:
        return match.group(1)
    return ""


def _fijar_status(session, codigo_status: str) -> None:
    """
    Abre el popup 'Fijar status' y activa el estado indicado (ej: 'INIC', 'VERI', 'PROG').
    """
    _presionar_boton(session, "wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/btnANWENDERSTATUS")
    _pausa(PAUSA_L)

    # El popup de estatus es wnd[1]; buscar la fila del estado y doble-clic
    try:
        tabla = session.findById("wnd[1]/usr/cntlSTATUS_CONTAINER/shellcont/shell")
        filas = tabla.RowCount
        for i in range(filas):
            val = tabla.GetCellValue(i, "STATUS")
            if val.strip().upper() == codigo_status.upper():
                tabla.SelectedRows = str(i)
                tabla.DoubleClickCurrentCell()
                _pausa(PAUSA)
                break
        else:
            logger.warning(f"Estado '{codigo_status}' no encontrado en el popup")
    except Exception as e:
        logger.error(f"Error en popup de estatus: {e}")
        _listar_popup(session)  # debug: muestra qué hay en el popup

    # Confirmar con Enter por si quedó algún popup
    try:
        session.findById("wnd[1]").sendVKey(VKEY_ENTER)
    except Exception:
        pass
    _pausa(PAUSA)


def _fijar_status_orden(session, codigo_status: str) -> None:
    """
    Igual que _fijar_status pero el botón está en la pantalla de la orden (IW22 después de crear).
    """
    _presionar_boton(session, "wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/btnANWENDERSTATUS")
    _pausa(PAUSA_L)
    try:
        tabla = session.findById("wnd[1]/usr/cntlSTATUS_CONTAINER/shellcont/shell")
        filas = tabla.RowCount
        for i in range(filas):
            val = tabla.GetCellValue(i, "STATUS")
            if val.strip().upper() == codigo_status.upper():
                tabla.SelectedRows = str(i)
                tabla.DoubleClickCurrentCell()
                _pausa(PAUSA)
                break
    except Exception as e:
        logger.error(f"Error en popup de estatus (orden): {e}")
    try:
        session.findById("wnd[1]").sendVKey(VKEY_ENTER)
    except Exception:
        pass
    _pausa(PAUSA)


def _listar_popup(session) -> None:
    """Debug: lista todos los elementos del popup wnd[1]."""
    try:
        wnd = session.findById("wnd[1]")
        def listar(obj, n=0):
            try:
                logger.debug("  " * n + f"[{obj.Type}] {obj.Id} | {obj.Text}")
                for i in range(obj.Children.Count):
                    listar(obj.Children(i), n+1)
            except Exception:
                pass
        listar(wnd)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# IW22 — Crear orden ARRE desde un aviso
# ---------------------------------------------------------------------------

def procesar_iw22(aviso: Aviso) -> tuple[str, str]:
    """
    Ejecuta el flujo completo de IW22 para un aviso.
    Devuelve (numero_orden, titulo_con_ppu).
    """
    session = _get_session()
    numero_aviso = aviso.numero
    fecha_ini, fecha_fin = _fechas_mes_actual()
    periodo = _mes_anio_actual()

    logger.info(f"IW22: abriendo aviso {numero_aviso}")
    _ir_a_transaccion(session, "IW22")

    # Campo aviso (pantalla de acceso inicial) — un solo Enter alcanza para entrar al detalle
    _escribir_campo(session, "wnd[0]/usr/ctxtRIWO00-QMNUM", numero_aviso)
    _enter(session, 1)

    # Leer título actual (pantalla de detalle)
    ID_TITULO = "wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/subNOTIF_TYPE:SAPLIQS0:1051/txtVIQMEL-QMTXT"
    titulo_original = _leer_campo(session, ID_TITULO)
    logger.debug(f"Título original: '{titulo_original}'")

    # Agregar PPU al título si no está ya
    if titulo_original.strip().upper().endswith("PPU"):
        titulo_con_ppu = titulo_original.strip()
        logger.debug("Título ya termina en PPU, no se modifica")
    else:
        titulo_con_ppu = titulo_original.strip() + " PPU"
        _escribir_campo(session, ID_TITULO, titulo_con_ppu)

    # El aviso debe avanzar INIC -> PLAN -> VERI antes de habilitar la creación de la orden
    # (confirmado por Guido). Se avanza solo lo que falta según el estado actual.
    estado_actual = _leer_campo(session, "wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/txtRIWO00-ASTXT")
    if "VERI" not in estado_actual:
        if "PLAN" not in estado_actual:
            _fijar_status(session, "PLAN")
        _fijar_status(session, "VERI")

    # Guardar via menú "Aviso PM > Grabar" — SAP vuelve a la pantalla de acceso
    logger.info("IW22: guardando via menu Aviso PM > Grabar")
    session.findById("wnd[0]/mbar/menu[0]/menu[7]").Select()
    _pausa(PAUSA_L)

    # Reabrir el detalle del aviso (el número ya quedó en el campo de acceso) — un solo Enter
    logger.info(f"IW22: reabriendo detalle del aviso {numero_aviso}")
    _enter(session, 1)

    # Crear orden con el ícono al lado del campo "Orden" (NO el menú, que dispara "Asignar orden")
    logger.info("IW22: creando orden con el icono btnXICON_ORDER")
    _presionar_boton(session, "wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/btnXICON_ORDER")
    _pausa(PAUSA_L)

    # Completar popup de clase de orden
    _pausa(PAUSA_L)
    _completar_popup_crear_orden(session)

    # Ahora estamos en la pantalla de la nueva orden
    _pausa(PAUSA_L)

    # Completar campos de la orden
    _completar_campos_orden(session, fecha_ini, fecha_fin)

    # Pestaña Operaciones
    _ir_a_pestana_oper(session)
    _cargar_operaciones(session, aviso)

    # Ampliación y Emplazamiento por cada posición U
    _procesar_ampliacion_emplazamiento(session, aviso, periodo)

    # Cambiar estados VERI y PROG
    _fijar_status_orden(session, "VERI")
    _fijar_status_orden(session, "PROG")

    # Volver y guardar
    _volver(session)
    _guardar(session)

    # Leer número de orden de la barra de estado
    barra = _barra_estado(session)
    logger.debug(f"Barra de estado: '{barra}'")
    numero_orden = _extraer_numero_orden(barra)

    if not numero_orden:
        # Fallback: leer el campo Orden en el aviso
        _ir_a_transaccion(session, "IW22")
        _escribir_campo(session, "wnd[0]/usr/subSCREEN_1:SAPLIQS0:0010/txtVIQMEL-QMNUM", numero_aviso)
        _enter(session, 2)
        numero_orden = _leer_campo(session, "wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/txtVIQMEL-AUFNR").strip()

    logger.info(f"IW22: orden creada = {numero_orden}")
    return numero_orden, titulo_con_ppu


def _completar_popup_crear_orden(session) -> None:
    """Completa el popup de clase de orden y puesto de trabajo."""
    try:
        # Campo clase de orden
        session.findById("wnd[1]/usr/ctxtRIWO00-AUART").Text = CLASE_ORDEN_ARRE
        _pausa(0.2)
        # Campo puesto de trabajo responsable
        session.findById("wnd[1]/usr/ctxtRIWO00-GEWRK").Text = PUESTO_RESPONSABLE
        _pausa(0.2)
        # Continuar
        session.findById("wnd[1]").sendVKey(VKEY_ENTER)
        _pausa(PAUSA_L)
        session.findById("wnd[0]").sendVKey(VKEY_ENTER)
        _pausa(PAUSA_L)
    except Exception as e:
        logger.error(f"Error completando popup de crear orden: {e}")
        _listar_popup(session)


def _completar_campos_orden(session, fecha_ini: str, fecha_fin: str) -> None:
    """Completa Cl. actv. PM, fecha inicio y fin en la pantalla de la orden (pestaña Datos cab.)."""
    base = ("wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1100"
            "/tabsTS_1100/tabpIHKZ/ssubSUB_AUFTRAG:SAPLCOIH:1120")
    try:
        # Cl. actv. PM (clase de actividad)
        session.findById(f"{base}/subHEADER:SAPLCOIH:0154/ctxtCAUFVD-ILART").Text = CLASE_ACTIVIDAD_PM
        _pausa(0.2)
    except Exception as e:
        logger.warning(f"No se pudo escribir Cl. actv. PM: {e}")

    try:
        # Fecha inicio (Inic.extr.) y fecha fin (Fin extr.)
        session.findById(f"{base}/subTERM:SAPLCOIH:7300/ctxtCAUFVD-GSTRP").Text = fecha_ini
        _pausa(0.2)
        session.findById(f"{base}/subTERM:SAPLCOIH:7300/ctxtCAUFVD-GLTRP").Text = fecha_fin
        _pausa(0.2)
    except Exception as e:
        logger.warning(f"No se pudieron escribir fechas: {e}")


# Pestaña Oper y tabla de operaciones (IDs reales calibrados)
TAB_OPER = ("wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1100"
            "/tabsTS_1100/tabpVGUE")
TABLA_OPER = ("wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1107"
              "/tabsTS_1100/tabpVGUE/ssubSUB_AUFTRAG:SAPLCOVG:3010/tblSAPLCOVGTCTRL_3010")
# Columnas: KTSCH = clave modelo (clave U/V), ARBEI = duración
COL_CLAVE = "ctxtAFVGD-KTSCH[5,{fila}]"
COL_DURACION = "txtAFVGD-ARBEI[10,{fila}]"


def _ir_a_pestana_oper(session) -> None:
    """Activa la pestaña Oper. dentro de la orden."""
    try:
        session.findById(TAB_OPER).Select()
        _pausa(PAUSA_L)
    except Exception as e:
        logger.warning(f"Error navegando a pestaña Oper: {e}")


def _cargar_operaciones(session, aviso: Aviso) -> None:
    """Carga todas las claves U primero, luego todas las V (duración 1 cada una)."""
    fila = 0
    for pos in aviso.posiciones:
        _escribir_operacion_fila(session, fila, pos.clave_poda, "1")
        fila += 1
    for pos in aviso.posiciones:
        _escribir_operacion_fila(session, fila, pos.clave_retiro, "1")
        fila += 1
    # Enter para que SAP valide y autocomplete las operaciones
    session.findById("wnd[0]").sendVKey(VKEY_ENTER)
    _pausa(PAUSA_L)


def _escribir_operacion_fila(session, fila: int, clave: str, duracion: str) -> None:
    try:
        session.findById(f"{TABLA_OPER}/{COL_CLAVE.format(fila=fila)}").Text = clave
        _pausa(0.2)
        session.findById(f"{TABLA_OPER}/{COL_DURACION.format(fila=fila)}").Text = duracion
        _pausa(0.2)
    except Exception as e:
        logger.warning(f"Error escribiendo fila {fila} (clave={clave}) en tabla operaciones: {e}")


def _procesar_ampliacion_emplazamiento(session, aviso: Aviso, periodo: str) -> None:
    """Por cada posición (fila U), abre Ampliación y Emplazamiento."""
    for idx, pos in enumerate(aviso.posiciones):
        # Seleccionar fila U (índice idx en la tabla)
        _seleccionar_fila_oper(session, idx)

        # Ampliación
        _abrir_ampliacion(session)
        _completar_ampliacion(session, pos.especie, pos.altura)
        _volver(session)

        # Emplazamiento
        _seleccionar_fila_oper(session, idx)
        _abrir_emplazamiento(session)
        _completar_emplazamiento(session, periodo)
        _volver(session)


def _seleccionar_fila_oper(session, idx: int) -> None:
    """Selecciona la fila idx de la tabla de operaciones."""
    try:
        tabla = session.findById("wnd[0]/usr/subSCREEN_2000:SAPLCOIP:2000/tblSAPLCOIPTAB_OPERATION")
        tabla.GetCell(idx, "LTXA1").setFocus()
        _pausa(0.2)
        # Seleccionar la fila con el botón de selección (columna 0)
        tabla.Rows(idx).Selected = True
        _pausa(0.2)
    except Exception as e:
        logger.warning(f"Error seleccionando fila {idx}: {e}")


def _abrir_ampliacion(session) -> None:
    try:
        session.findById("wnd[0]/usr/subSCREEN_2000:SAPLCOIP:2000/tblSAPLCOIPTAB_OPERATION").contextMenu()
        _pausa(PAUSA)
        # Buscar opción "Ampliación" en el menú contextual
        session.findById("wnd[0]/usr/subSCREEN_2000:SAPLCOIP:2000/tblSAPLCOIPTAB_OPERATION").selectContextMenuItem("ERWEI")
        _pausa(PAUSA_L)
    except Exception as e:
        logger.warning(f"Error abriendo Ampliación: {e}")


def _completar_ampliacion(session, especie: str, altura: str) -> None:
    """Completa la pantalla 'Datos de usuario' de la ampliación de una operación."""
    base = ("wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1200"
            "/subSUB_AVO_TABSTRIP:SAPLCOIH:1205/tabsTS_1205/tabpVGD5/ssubSUB_AVO_DETAIL:SAPLCOIH:1250")
    try:
        # Clave de campo (suele venir precargada con ARB-DG)
        clave_actual = session.findById(f"{base}/ctxtAFVGD-SLWID").Text
        if clave_actual.strip().upper() != CLAVE_AMPLIACION:
            session.findById(f"{base}/ctxtAFVGD-SLWID").Text = CLAVE_AMPLIACION
            session.findById("wnd[0]").sendVKey(VKEY_ENTER)
            _pausa(PAUSA_L)
        # Especie (Comun) = USR00, Altura Copa (poda) = USR05
        session.findById(f"{base}/ctxtAFVGD-USR00").Text = especie
        _pausa(0.2)
        session.findById(f"{base}/ctxtAFVGD-USR05").Text = altura
        _pausa(0.2)
    except Exception as e:
        logger.warning(f"Error completando Ampliación: {e}")


def _abrir_emplazamiento(session) -> None:
    try:
        session.findById("wnd[0]/usr/subSCREEN_2000:SAPLCOIP:2000/tblSAPLCOIPTAB_OPERATION").contextMenu()
        _pausa(PAUSA)
        session.findById("wnd[0]/usr/subSCREEN_2000:SAPLCOIP:2000/tblSAPLCOIPTAB_OPERATION").selectContextMenuItem("STAND")
        _pausa(PAUSA_L)
    except Exception as e:
        logger.warning(f"Error abriendo Emplazamiento: {e}")


def _completar_emplazamiento(session, periodo: str) -> None:
    try:
        # El campo de clasificación (MM/AAAA) — ID a calibrar
        # Navegar hasta el campo con Tab o por ID
        session.findById("wnd[0]/usr/subSCREEN:SAPLCTMS:0210/ctxtBAPIAUSPRA-ATWRT[0,0]").Text = periodo
        _pausa(0.2)
    except Exception as e:
        logger.warning(f"Error completando Emplazamiento: {e}")
        _listar_popup(session)


# ---------------------------------------------------------------------------
# IW36 — Crear ARME vinculado a la orden
# ---------------------------------------------------------------------------

def procesar_iw36(numero_orden: str, titulo_con_ppu: str) -> str:
    """
    Ejecuta el flujo completo de IW36.
    Devuelve el número de ARME generado.
    """
    session = _get_session()
    logger.info(f"IW36: creando ARME para orden {numero_orden}")

    _ir_a_transaccion(session, "IW36")

    # Clase de orden: ARME
    session.findById("wnd[0]/usr/ctxtCOIAB-AUART").Text = CLASE_ORDEN_ARME
    _pausa(0.2)
    # Orden superior
    session.findById("wnd[0]/usr/ctxtCOIAB-AUFNR").Text = numero_orden
    _pausa(0.2)
    # Orden (mismo número)
    try:
        session.findById("wnd[0]/usr/ctxtCOIAB-AUFNR2").Text = numero_orden
        _pausa(0.2)
    except Exception:
        pass
    _enter(session)

    # Título
    try:
        session.findById("wnd[0]/usr/subSCREEN_1000:SAPLCOIH:1010/subSCREEN_1100:SAPLCOIH:1105/txtCOIH-KTEXT").Text = titulo_con_ppu
        _pausa(0.2)
    except Exception as e:
        logger.warning(f"No se pudo escribir título en IW36: {e}")

    # Campo clave add: PPU
    try:
        session.findById("wnd[0]/usr/subSCREEN_1000:SAPLCOIH:1010/subSCREEN_1100:SAPLCOIH:1105/ctxtCOIH-ILART").Text = CAMPO_CLAVE_ADD
        _pausa(0.2)
    except Exception as e:
        logger.warning(f"No se pudo escribir campo clave add: {e}")

    # Grupo plan: ARC
    try:
        session.findById("wnd[0]/usr/subSCREEN_1000:SAPLCOIH:1010/subSCREEN_1100:SAPLCOIH:1105/ctxtCOIH-PGRP").Text = GRUPO_PLAN
        _pausa(0.2)
    except Exception as e:
        logger.warning(f"No se pudo escribir grupo plan: {e}")

    # Responsable puesto de trabajo: AR-MA-14
    try:
        session.findById("wnd[0]/usr/subSCREEN_1000:SAPLCOIH:1010/subSCREEN_1100:SAPLCOIH:1105/ctxtCOIH-GEWRK").Text = RESPONSABLE_ARME
        _pausa(0.2)
    except Exception as e:
        logger.warning(f"No se pudo escribir responsable: {e}")

    # Cambiar estado INIC
    _fijar_status_arme(session, "INIC")
    # Cambiar estado EJEC
    _fijar_status_arme(session, "EJEC")

    # Volver atrás
    _volver(session)

    # Liberar (banderita = F8)
    session.findById("wnd[0]").sendVKey(VKEY_RELEASE)
    _pausa(PAUSA)
    # Confirmar popup si aparece
    try:
        session.findById("wnd[1]").sendVKey(VKEY_ENTER)
        _pausa(PAUSA)
    except Exception:
        pass

    # Guardar
    _guardar(session)

    # Leer número de ARME de la barra de estado
    barra = _barra_estado(session)
    logger.debug(f"Barra de estado IW36: '{barra}'")
    numero_arme = _extraer_numero_orden(barra)
    logger.info(f"IW36: ARME creado = {numero_arme}")
    return numero_arme


def _fijar_status_arme(session, codigo_status: str) -> None:
    """Fija un estado de usuario en la pantalla de la orden/ARME."""
    try:
        # El botón de status en la orden está en la cabecera
        btn = session.findById("wnd[0]/usr/subSCREEN_1000:SAPLCOIH:1010/subSCREEN_1100:SAPLCOIH:1105/btnSTATUS_I")
        btn.Press()
    except Exception:
        try:
            btn = session.findById("wnd[0]/usr/subSCREEN_1000:SAPLCOIH:1010/subSCREEN_1100:SAPLCOIH:1100/btnSTATUS_I")
            btn.Press()
        except Exception as e:
            logger.warning(f"No se encontró botón de status en orden: {e}")
            return
    _pausa(PAUSA_L)

    try:
        tabla = session.findById("wnd[1]/usr/cntlSTATUS_CONTAINER/shellcont/shell")
        filas = tabla.RowCount
        for i in range(filas):
            val = tabla.GetCellValue(i, "STATUS")
            if val.strip().upper() == codigo_status.upper():
                tabla.SelectedRows = str(i)
                tabla.DoubleClickCurrentCell()
                _pausa(PAUSA)
                break
    except Exception as e:
        logger.error(f"Error en popup de status ARME: {e}")
        _listar_popup(session)
    try:
        session.findById("wnd[1]").sendVKey(VKEY_ENTER)
    except Exception:
        pass
    _pausa(PAUSA)
