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

# IDs de botones de la pantalla de ORDEN (calibrados en vivo 29/05/2026)
# El botón de status en la orden es btnBUTTON_STATUS (NO btnANWENDERSTATUS, que es el del aviso)
BTN_STATUS_ORDEN = ("wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1100"
                    "/subSUB_KOPF:SAPLCOIH:1102/btnBUTTON_STATUS")
# Mismo botón cuando la pestaña activa es Oper. (nivel 1107)
BTN_STATUS_ORDEN_OPER = ("wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1107"
                          "/subSUB_KOPF:SAPLCOIH:1108/btnBUTTON_STATUS")
# Botón "Ampliación" en la barra de herramientas de la pestaña Oper. (calibrado en vivo)
BTN_AMPLIACION = ("wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1107"
                  "/tabsTS_1100/tabpVGUE/ssubSUB_AUFTRAG:SAPLCOVG:3010/btnBTN_VGD5")
# Pestaña Emplaz. de la orden (nivel de cabecera 1100) — se hace UNA vez por orden
TAB_EMPLAZ = ("wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1100"
               "/tabsTS_1100/tabpILOA")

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
    # Si SAP abrió un popup de "¿Descartar cambios?" o similar, confirmarlo
    _descartar_popup_cambios(session)


def _reset_a_menu_principal(session) -> None:
    """Manda /n para volver al menú principal y descarta el popup 'Datos no
    grabados' si aparece. Es defensa contra estado residual que pueda haber
    dejado un aviso anterior fallido a mitad de flujo (ej. sub-pantallas
    incompletas que hacen que el siguiente intento falle con mensajes raros).

    Ver sesión 11 (03/06/2026): la primera corrida del día falló porque SAP
    quedaba con residuo de pruebas; al reintentar con SAP limpio anduvo. Para
    que el scheduler diario no dependa de la suerte, aislamos cada aviso.
    """
    try:
        session.findById("wnd[0]/tbar[0]/okcd").Text = "/n"
        session.findById("wnd[0]").sendVKey(VKEY_ENTER)
        _pausa(PAUSA)
        _descartar_popup_cambios(session)
    except Exception as e:
        logger.warning(f"Reset a menú principal falló (sigo igual): {e}")


def _descartar_popup_cambios(session) -> None:
    """Descarta el popup 'Modificaciones no grabadas / ¿Desea continuar?' si aparece."""
    try:
        wnd1 = session.findById("wnd[1]")
        # Buscar botón "Sí" o "No guardar" y presionarlo
        for btn_id in ["btn[5]", "btn[6]", "btn[0]"]:
            try:
                btn = wnd1.findById(f"tbar[0]/{btn_id}")
                txt = btn.Text.strip().lower()
                if txt in ("sí", "si", "yes", "no guardar", "no grabar", "continuar"):
                    btn.Press()
                    _pausa(PAUSA)
                    return
            except Exception:
                pass
        # Fallback: Enter
        wnd1.sendVKey(VKEY_ENTER)
        _pausa(PAUSA)
    except Exception:
        pass


def _confirmar_advertencias(session, max_intentos: int = 3) -> None:
    """
    Reconfirma con Enter los warnings de barra de estado (tipo W) que SAP muestra
    sin abrir popup modal — ej. 'Fecha de inicio se encuentra en el pasado'.
    Un warning consume el primer Enter solo para mostrarse; el segundo lo confirma
    y deja avanzar. Repite hasta que la barra deje de mostrar un warning conocido.
    """
    avisos = ("pasado", "advertencia", "warning")
    for _ in range(max_intentos):
        barra = _barra_estado(session).lower()
        if any(a in barra for a in avisos):
            logger.info(f"Confirmando advertencia de barra de estado: '{barra}'")
            session.findById("wnd[0]").sendVKey(VKEY_ENTER)
            _pausa(PAUSA)
        else:
            break


def _enter(session, veces: int = 1) -> None:
    for _ in range(veces):
        session.findById("wnd[0]").sendVKey(VKEY_ENTER)
        _pausa(PAUSA)


def _volver(session) -> None:
    session.findById("wnd[0]").sendVKey(VKEY_BACK)
    _pausa(PAUSA)


def _guardar(session) -> None:
    """
    Guarda. En las pantallas de orden PM, Ctrl+S (VKEY 11) suele estar deshabilitado;
    en ese caso se usa el menú 'Grabar' (menu[0]/menu[7]).
    """
    try:
        session.findById("wnd[0]").sendVKey(VKEY_SAVE)
    except Exception as e:
        logger.info(f"Ctrl+S no habilitado, guardando por menú Grabar: {e}")
        try:
            session.findById("wnd[0]/mbar/menu[0]/menu[7]").Select()
        except Exception as e2:
            logger.error(f"No se pudo guardar (ni Ctrl+S ni menú): {e2}")
            raise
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


GRUPO_PLANIF_PUNTUAL = "ARP"

# Path calibrado al campo "Grupo planif." (VIQMEL-INGRP) en la pantalla de detalle
# del aviso. Mismo campo que escribe _campana_a_poda.py.
_ID_INGRP_PRIMARY = (
    "wnd[0]/usr/tabsTAB_GROUP_10/tabp10\\TAB01"
    "/ssubSUB_GROUP_10:SAPLIQS0:7235/subCUSTOM_SCREEN:SAPLIQS0:7212"
    "/subSUBSCREEN_2:SAPLIQS0:7326/ctxtVIQMEL-INGRP"
)
_ID_INGRP_FALLBACK = "wnd[0]/usr/ctxtVIQMEL-INGRP"


def _forzar_grupo_planif_puntual(session) -> None:
    """
    Si el aviso viene con Grupo planif. distinto de ARP, lo reescribe a ARP.
    Necesario para puntuales: la prestación 6.06 (poda) solo es válida con ARP;
    si el aviso viene con ARS u otro, SAP dispara el popup "Las Prestaciones no
    corresponden al Grp. Planif seleccionado" al guardar y bloquea todo el flujo.
    Anomalía detectada el 05/06/2026 en avisos nuevos desde SUACI.
    """
    for path in (_ID_INGRP_PRIMARY, _ID_INGRP_FALLBACK):
        try:
            campo = session.findById(path)
            actual = campo.Text.strip()
            if actual == GRUPO_PLANIF_PUNTUAL:
                return
            campo.Text = GRUPO_PLANIF_PUNTUAL
            _pausa(0.3)
            logger.info(f"Grupo planif. reescrito: '{actual}' -> '{GRUPO_PLANIF_PUNTUAL}'")
            return
        except Exception:
            continue
    logger.warning("No se encontro el campo Grupo planif. (VIQMEL-INGRP) — sigo igual")


def _fijar_status(session, codigo_status: str) -> None:
    """
    Fija un estado de usuario del AVISO (INIC/PLAN/VERI). El botón btnANWENDERSTATUS abre
    el popup 'Fijar status de usuario' (wnd[1]) con tabla de radio buttons:
    radJ_STMAINT-ANWS[0,fila]=radio, txtJEST_BUF_E-ETX04[2,fila]=código.
    """
    _presionar_boton(session, "wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/btnANWENDERSTATUS")
    _pausa(PAUSA_L)

    TBL = "wnd[1]/usr/tblSAPLBSVATC_E"
    seleccionado = False
    try:
        tabla = session.findById(TBL)
        for row in range(tabla.RowCount):
            try:
                code = session.findById(f"{TBL}/txtJEST_BUF_E-ETX04[2,{row}]").Text.strip().upper()
            except Exception:
                continue
            if code == codigo_status.upper():
                session.findById(f"{TBL}/radJ_STMAINT-ANWS[0,{row}]").Select()
                seleccionado = True
                logger.info(f"Status aviso: seleccionado {codigo_status} (fila {row})")
                break
        if not seleccionado:
            logger.warning(f"Estado '{codigo_status}' no encontrado en popup de status del aviso")
    except Exception as e:
        logger.error(f"Error en popup de status del aviso: {e}")
        _dump_arbol_wnd(session, "wnd[1]", f"_status_aviso_{codigo_status}_popup.txt")

    # Confirmar el popup (Enter aplica y cierra)
    try:
        session.findById("wnd[1]").sendVKey(VKEY_ENTER)
    except Exception:
        pass
    _pausa(PAUSA)


# Pantalla "Modificar status" de la ORDEN (full screen, NO popup). Tabla de status de
# usuario con núm. clasif.: radJ_STMAINT-ANWS[0,fila]=radio, ETX04[1,fila]=código (INIC/VERI/PROG...)
STATUS_ORDEN_TABLA = ("wnd[0]/usr/tabsTABSTRIP_0300/tabpANWS"
                      "/ssubSUBSCREEN:SAPLBSVA:0302/tblSAPLBSVATC_E")


def _fijar_status_orden(session, codigo_status: str) -> None:
    """
    Fija un estado de usuario de la ORDEN. El botón btnBUTTON_STATUS abre la pantalla
    completa 'Modificar status' (wnd[0], NO popup) con radio buttons por status.
    Se selecciona el radio de la fila cuyo código (ETX04) coincide y se vuelve.
    """
    # Garantizar que estamos en Datos cab. (donde está el botón de status a nivel 1100)
    _seleccionar_tab(session, "tabpIHKZ")
    _confirmar_advertencias(session)

    # Presionar el botón de status y verificar que la pantalla "Modificar status" abrió;
    # si no, reintentar (a veces un warning pendiente se come el primer click).
    abierto = False
    for intento in range(3):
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
            return
        _pausa(PAUSA_L)
        try:
            session.findById(STATUS_ORDEN_TABLA)
            abierto = True
            break
        except Exception:
            barra = _barra_estado(session)
            logger.info(f"Modificar status no abrió (intento {intento}); barra='{barra}'")
            # ¿Apareció un popup (wnd[1]) en vez de la pantalla full?
            try:
                session.findById("wnd[1]")
                _dump_arbol_wnd(session, "wnd[1]", f"_status_arme_{codigo_status}_popup.txt")
            except Exception:
                if intento == 0:
                    _dump_arbol_wnd(session, "wnd[0]", f"_status_arme_{codigo_status}_wnd0.txt")
            _confirmar_advertencias(session)
            _pausa(PAUSA)
    if not abierto:
        logger.warning(f"No se pudo abrir Modificar status para {codigo_status}")
        return

    seleccionado = False
    try:
        tabla = session.findById(STATUS_ORDEN_TABLA)
        for row in range(tabla.RowCount):
            try:
                code = session.findById(
                    f"{STATUS_ORDEN_TABLA}/txtJEST_BUF_E-ETX04[1,{row}]").Text.strip().upper()
            except Exception:
                continue
            if code == codigo_status.upper():
                session.findById(f"{STATUS_ORDEN_TABLA}/radJ_STMAINT-ANWS[0,{row}]").Select()
                seleccionado = True
                logger.info(f"Status orden: seleccionado {codigo_status} (fila {row})")
                break
        if not seleccionado:
            logger.warning(f"Status '{codigo_status}' no encontrado en pantalla Modificar status")
    except Exception as e:
        logger.error(f"Error en pantalla Modificar status: {e}")
        _dump_arbol_wnd(session, "wnd[0]", f"_status_orden_{codigo_status}_wnd0_dump.txt")

    # Confirmar con Enter (aplica el status y normalmente ya vuelve a la orden).
    _enter(session, 1)
    # Si seguimos en la pantalla "Modificar status", recién ahí volver con F3.
    try:
        session.findById(STATUS_ORDEN_TABLA)
        _volver(session)
    except Exception:
        pass  # ya estamos de vuelta en la orden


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
    # Defensa contra estado residual de avisos anteriores fallidos: arrancar
    # cada aviso desde el menú principal limpio. Ver sesión 11.
    _reset_a_menu_principal(session)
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

    # Forzar Grupo planif. = ARP si viene distinto. Defensivo: solo actúa cuando
    # hay anomalía. Ver sesión 13 (05/06/2026): avisos con INGRP=ARS hacen que
    # SAP rechace el guardado por mismatch con la prestación 6.06.
    _forzar_grupo_planif_puntual(session)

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
    try:
        sbar_pre = session.findById("wnd[0]/sbar")
        logger.info(f"  sbar ANTES del click: type='{sbar_pre.MessageType}' text='{sbar_pre.Text}'")
    except Exception:
        pass
    _presionar_boton(session, "wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/btnXICON_ORDER")
    _pausa(PAUSA_L)
    try:
        sbar_post = session.findById("wnd[0]/sbar")
        logger.info(f"  sbar DESPUES del click: type='{sbar_post.MessageType}' text='{sbar_post.Text}'")
        try:
            w1 = session.findById("wnd[1]")
            logger.info(f"  wnd[1] DESPUES del click: '{w1.Text}'")
        except Exception:
            logger.info(f"  wnd[1] DESPUES del click: NO HAY POPUP")
    except Exception:
        pass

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

    # Volver a Datos cab. antes de fijar estados y guardar
    _seleccionar_tab(session, "tabpIHKZ")

    # Cambiar estados VERI y PROG (nivel 1100, botón btnBUTTON_STATUS calibrado)
    _fijar_status_orden(session, "VERI")
    _fijar_status_orden(session, "PROG")

    # Leer número de orden ANTES de guardar (txtCAUFVD-AUFNR, calibrado en vivo 29/05/2026)
    ID_AUFNR = ("wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1100"
                "/subSUB_KOPF:SAPLCOIH:1102/txtCAUFVD-AUFNR")
    numero_orden = _leer_campo(session, ID_AUFNR).strip()
    logger.debug(f"Número de orden leído de pantalla: '{numero_orden}'")

    # Guardar la orden
    _guardar(session)

    # Si el número leído es temporal (%...) o vacío, intentar desde la barra de estado
    if not numero_orden or numero_orden.startswith("%"):
        barra = _barra_estado(session)
        logger.debug(f"Barra de estado: '{barra}'")
        numero_orden = _extraer_numero_orden(barra)

    if not numero_orden:
        # Último recurso: reabrir el aviso y leer el campo Orden vinculado
        _ir_a_transaccion(session, "IW22")
        _escribir_campo(session, "wnd[0]/usr/ctxtRIWO00-QMNUM", numero_aviso)
        _enter(session, 1)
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

    # Enter para que SAP valide los campos antes de navegar a otra pestaña
    session.findById("wnd[0]").sendVKey(VKEY_ENTER)
    _pausa(PAUSA_L)
    # "Fecha de inicio se encuentra en el pasado" es un WARNING de barra de estado:
    # el primer Enter solo lo muestra; hay que reconfirmar con Enter para avanzar.
    _confirmar_advertencias(session)
    # Si apareció algún popup modal de validación, descartarlo también
    _descartar_popup_cambios(session)


# Pestaña Oper y tabla de operaciones (IDs reales calibrados)
TAB_OPER = ("wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1100"
            "/tabsTS_1100/tabpVGUE")
TABLA_OPER = ("wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1107"
              "/tabsTS_1100/tabpVGUE/ssubSUB_AUFTRAG:SAPLCOVG:3010/tblSAPLCOVGTCTRL_3010")
# Columnas: KTSCH = clave modelo (clave U/V), ARBEI = duración
COL_CLAVE = "ctxtAFVGD-KTSCH[5,{fila}]"
# Duración (Guido 29/05): va en columna "Duración" = DAUNO[13], NO en "Trabajo" = ARBEI[10]
COL_DURACION = "txtAFVGD-DAUNO[13,{fila}]"

# El nodo ssubSUB_LEVEL cambia de número según la pestaña activa (1100 Datos cab., 1107 Oper.).
# Para seleccionar pestañas hay que probar ambos niveles.
NIVELES_ORDEN = ["1100", "1107"]


def _seleccionar_tab(session, tab_id: str) -> bool:
    """
    Selecciona una pestaña del tabstrip de la orden sin importar el nivel activo (1100/1107).
    Devuelve True si pudo seleccionarla.
    """
    for level in NIVELES_ORDEN:
        path = (f"wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:{level}"
                f"/tabsTS_1100/{tab_id}")
        try:
            session.findById(path).Select()
            _pausa(PAUSA_L)
            _confirmar_advertencias(session)
            return True
        except Exception:
            continue
    logger.warning(f"No se pudo seleccionar la pestaña {tab_id}")
    return False


def _ir_a_pestana_oper(session) -> None:
    """
    Activa la pestaña Oper. dentro de la orden.
    Como la fecha de inicio es del mes (puede ser pasada) SAP re-dispara el warning
    'Fecha en el pasado' en cada round-trip y aborta el cambio de pestaña. Por eso se
    reintenta el Select hasta que la tabla de operaciones (nivel 1107) exista de verdad.
    """
    # Seleccionar Oper. UNA sola vez. Re-seleccionar re-dispara el warning de fecha y aborta
    # el cambio (loop infinito). El Select queda "pendiente" detrás del warning; alcanza con
    # confirmar el warning (Enter) repetidamente para que el cambio se complete y la tabla cargue.
    if _tabla_oper_disponible(session):
        return True
    try:
        session.findById(TAB_OPER).Select()
        _pausa(PAUSA_L)
    except Exception as e:
        logger.warning(f"Error seleccionando pestaña Oper: {e}")
    for intento in range(15):
        _confirmar_advertencias(session)
        if _tabla_oper_disponible(session):
            logger.info(f"Pestaña Oper. activada (tabla disponible, intento {intento})")
            return True
        # Un Enter "pelado" por si la barra no matchea el texto del warning
        try:
            session.findById("wnd[0]").sendVKey(VKEY_ENTER)
        except Exception:
            pass
        _pausa(PAUSA)
    logger.warning("No se pudo activar la pestaña Oper. tras varios intentos")
    return False


def _dump_arbol_wnd(session, wnd_id: str, path: str) -> None:
    """Vuelca el árbol de la ventana indicada a un archivo (para calibrar IDs en vivo)."""
    lineas = []
    def listar(obj, n=0):
        try:
            try:
                texto = obj.Text
            except Exception:
                texto = ""
            lineas.append("  " * n + f"[{obj.Type}] {obj.Id!r}  texto={texto!r}")
            for i in range(obj.Children.Count):
                listar(obj.Children(i), n + 1)
        except Exception:
            pass
    try:
        listar(session.findById(wnd_id))
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lineas))
        logger.info(f"Árbol de {wnd_id} volcado a {path} ({len(lineas)} líneas)")
    except Exception as e:
        logger.warning(f"No se pudo volcar árbol de {wnd_id} a {path}: {e}")


def _dump_arbol(session, path: str) -> None:
    """Vuelca el árbol completo de wnd[0] a un archivo (para calibrar IDs en vivo)."""
    _dump_arbol_wnd(session, "wnd[0]", path)


def _cargar_operaciones(session, aviso: Aviso) -> None:
    """Carga todas las claves U primero, luego todas las V (duración 1 cada una)."""
    # Garantizar que la pestaña Oper. esté realmente activa (la tabla existe) antes de escribir.
    # El warning de fecha puede demorar la activación: reintentar hasta que la tabla aparezca.
    if not _tabla_oper_disponible(session):
        _ir_a_pestana_oper(session)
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
    # Al validar la clave modelo (KTSCH), SAP puede abrir el popup "Tomar texto estándar"
    _manejar_popup_texto_estandar(session)


def _tabla_oper_disponible(session) -> bool:
    try:
        session.findById(TABLA_OPER)
        return True
    except Exception:
        return False


def _manejar_popup_texto_estandar(session, max_popups: int = 6) -> None:
    """
    Maneja el/los popup(s) 'Tomar texto estándar' que SAP abre al validar una clave
    modelo (KTSCH). El popup tiene botones: btnSPOP-OPTION1='Sí' (reemplazar texto),
    btnSPOP-OPTION2='No' (insertar en txt.expl.), btnSPOP-OPTION_CAN='Cancelar'.
    Guido (29/05): va "Sí" (reemplazar con el texto estándar de la clave).
    """
    for i in range(max_popups):
        try:
            wnd1 = session.findById("wnd[1]")
            titulo = wnd1.Text.strip().lower()
        except Exception:
            return
        if "texto est" not in titulo:
            return  # no es el popup esperado; lo maneja otro handler
        try:
            wnd1.findById("usr/btnSPOP-OPTION1").Press()   # "Sí"
        except Exception:
            try:
                wnd1.sendVKey(VKEY_ENTER)
            except Exception:
                pass
        _pausa(PAUSA)


def _escribir_operacion_fila(session, fila: int, clave: str, duracion: str) -> None:
    try:
        session.findById(f"{TABLA_OPER}/{COL_CLAVE.format(fila=fila)}").Text = clave
        _pausa(0.2)
        session.findById(f"{TABLA_OPER}/{COL_DURACION.format(fila=fila)}").Text = duracion
        _pausa(0.2)
    except Exception as e:
        logger.warning(f"Error escribiendo fila {fila} (clave={clave}) en tabla operaciones: {e}")


def _procesar_ampliacion_emplazamiento(session, aviso: Aviso, periodo: str) -> None:
    """
    Ampliación: por cada posición U, pone foco en la fila, abre Ampliación, completa y vuelve.
    Emplazamiento: una sola vez a nivel de orden (pestaña tabpILOA), no por operación.
    """
    for idx, pos in enumerate(aviso.posiciones):
        _ir_a_pestana_oper(session)          # asegurar que estamos en Oper. antes de seleccionar
        _seleccionar_fila_oper(session, idx)
        _abrir_ampliacion(session)
        _completar_ampliacion(session, pos.especie, pos.altura)
        _volver(session)   # F3 desde Ampliación vuelve a la pestaña Oper.

    # Emplazamiento: navegar a la pestaña Emplaz. de la orden (una sola vez)
    _abrir_emplazamiento(session)
    _completar_emplazamiento(session, periodo)
    # NO usar F3 acá (saca de la orden): volver a Datos cab. seleccionando la pestaña
    _seleccionar_tab(session, "tabpIHKZ")


def _seleccionar_fila_oper(session, idx: int) -> None:
    """
    Selecciona la fila idx de la tabla de operaciones para que btnBTN_VGD5 (Ampliación)
    actúe sobre esa operación. Marca la fila (.Selected) y además posiciona el cursor.
    """
    try:
        tabla = session.findById(TABLA_OPER)
        try:
            tabla.getAbsoluteRow(idx).Selected = True
        except Exception as e:
            logger.debug(f"No se pudo marcar fila {idx} con getAbsoluteRow: {e}")
        # Posicionar el cursor en la celda de clave de esa fila
        session.findById(f"{TABLA_OPER}/{COL_CLAVE.format(fila=idx)}").setFocus()
        _pausa(0.2)
    except Exception as e:
        logger.warning(f"Error seleccionando fila {idx}: {e}")


AMPLIACION_BASE = ("wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1200"
                   "/subSUB_AVO_TABSTRIP:SAPLCOIH:1205/tabsTS_1205/tabpVGD5"
                   "/ssubSUB_AVO_DETAIL:SAPLCOIH:1250")


def _abrir_ampliacion(session) -> None:
    """Presiona el botón 'Ampliación' (btnBTN_VGD5) en la barra de la pestaña Oper."""
    try:
        _presionar_boton(session, BTN_AMPLIACION)
        _pausa(PAUSA_L)
    except Exception as e:
        logger.warning(f"Error abriendo Ampliación (btnBTN_VGD5): {e}")
        return
    # Verificar que la pantalla de Ampliación (nivel 1200) realmente abrió
    try:
        session.findById(AMPLIACION_BASE)
        logger.info("Ampliación abierta (nivel 1200)")
    except Exception:
        logger.warning("Ampliación NO abrió tras btnBTN_VGD5 (sigue en Oper)")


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
    """Navega a la pestaña Emplaz. de la ORDEN (tabpILOA), sin importar el nivel activo."""
    if _seleccionar_tab(session, "tabpILOA"):
        logger.info("Pestaña Emplaz. activada")


def _completar_emplazamiento(session, periodo: str) -> None:
    """
    Completa el campo de clasificación MM/AAAA en la pestaña Emplaz. de la orden.
    El campo es 'Campo clasif.' = ILOA-EQFNR (calibrado en vivo 29/05/2026).
    """
    sub = ("tabsTS_1100/tabpILOA/ssubSUB_AUFTRAG:SAPLCOIH:1150"
           "/subILOA:SAPMILA0:7000/txtILOA-EQFNR")
    for level in NIVELES_ORDEN:
        path = f"wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:{level}/{sub}"
        try:
            session.findById(path).Text = periodo
            _pausa(0.2)
            logger.info(f"Emplazamiento: campo clasificación (EQFNR) = {periodo}")
            return
        except Exception:
            continue
    logger.warning("No se pudo escribir el campo clasificación (EQFNR) en Emplaz.")
    _listar_wnd(session)


def _listar_wnd(session) -> None:
    """Debug: lista los elementos de la ventana principal (útil para calibrar IDs)."""
    try:
        wnd = session.findById("wnd[0]/usr")
        def listar(obj, n=0):
            try:
                logger.debug("  " * n + f"[{obj.Type}] {obj.Id} | '{obj.Text}'")
                for i in range(obj.Children.Count):
                    listar(obj.Children(i), n+1)
            except Exception:
                pass
        listar(wnd)
    except Exception:
        pass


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

    # Pantalla de acceso "Crear Suborden: Acceso" (IDs calibrados 29/05/2026)
    # Clase de orden: ARME
    session.findById("wnd[0]/usr/ctxtAUFPAR-PM_AUFART").Text = CLASE_ORDEN_ARME
    _pausa(0.2)
    # Orden superior = número de la orden ARRE
    session.findById("wnd[0]/usr/ctxtCAUFVD-MAUFNR").Text = numero_orden
    _pausa(0.2)
    # Modelo > Orden = mismo número (crear la suborden tomando la orden como modelo)
    try:
        session.findById("wnd[0]/usr/ctxtRC62C-REFNR").Text = numero_orden
        _pausa(0.2)
    except Exception:
        pass
    _enter(session)

    # El ARME es una orden PM (Orden de Medición) con la MISMA estructura SAPLCOIH que la
    # orden ARRE → se reusan los mismos IDs de cabecera y el botón de status (radio screen).
    KOPF = ("wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1100"
            "/subSUB_KOPF:SAPLCOIH:1102")
    HEADER = ("wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1100"
              "/tabsTS_1100/tabpIHKZ/ssubSUB_AUFTRAG:SAPLCOIH:1120/subHEADER:SAPLCOIH:0154")

    # Título (con PPU)
    try:
        session.findById(f"{KOPF}/txtCAUFVD-KTEXT").Text = titulo_con_ppu
        _pausa(0.2)
    except Exception as e:
        logger.warning(f"No se pudo escribir título en IW36: {e}")

    # Campo clave add (Cl.actv.PM): PPU
    try:
        session.findById(f"{HEADER}/ctxtCAUFVD-ILART").Text = CAMPO_CLAVE_ADD
        _pausa(0.2)
    except Exception as e:
        logger.warning(f"No se pudo escribir campo clave add (ILART): {e}")

    # Grupo plan: ARC
    try:
        session.findById(f"{HEADER}/ctxtCAUFVD-INGPR").Text = GRUPO_PLAN
        _pausa(0.2)
    except Exception as e:
        logger.warning(f"No se pudo escribir grupo plan (INGPR): {e}")

    # Responsable puesto de trabajo: AR-MA-14
    try:
        session.findById(f"{HEADER}/ctxtCAUFVD-VAPLZ").Text = RESPONSABLE_ARME
        _pausa(0.2)
    except Exception as e:
        logger.warning(f"No se pudo escribir responsable (VAPLZ): {e}")

    # Validar los campos
    _enter(session, 1)
    _confirmar_advertencias(session)
    # Al validar, SAP puede abrir el popup "Tomar texto estándar" (queda bloqueando el status)
    _manejar_popup_texto_estandar(session)

    # Estados del ARME: INIC y EJEC (mismo mecanismo de pantalla 'Modificar status' que la orden)
    _fijar_status_orden(session, "INIC")
    _fijar_status_orden(session, "EJEC")

    # Liberar via menú Orden > Liberar (F8 da "virtual key not enabled" en esta pantalla)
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

    # Guardar
    _guardar(session)

    # Leer número de ARME de la barra de estado
    barra = _barra_estado(session)
    logger.debug(f"Barra de estado IW36: '{barra}'")
    numero_arme = _extraer_numero_orden(barra)
    logger.info(f"IW36: ARME creado = {numero_arme}")
    return numero_arme
