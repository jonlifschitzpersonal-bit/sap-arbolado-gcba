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


class OrdenYaExiste(Exception):
    r"""El aviso ya tiene una orden vinculada en SAP: no hay que crearle otra.

    No es una falla del robot ni de SAP — es un caso a destrabar del lado del
    dato — así que el motivo se redacta en castellano y va al PDF de Guido, no
    a la alerta técnica de Telegram. Ver `..\_alertas\README.md`.
    """


class AvisoCerradoEnSap(Exception):
    r"""El Sheet tiene el aviso para cargar, pero en SAP ya está cerrado o cancelado.

    Mismo canal que `OrdenYaExiste`: el robot hizo lo correcto al frenar y el
    caso lo destraba Guido/Ale (reabrir el aviso en SAP, o pasar la fila a CANC).
    Caso que la estrenó: 13-14/10/2026, S01059175/26 — dos filas del mismo aviso,
    una aceptada y otra denegada; se canceló por la denegada, borraron esa fila
    y la aceptada quedó en INIC contra un aviso CANC / MEAB.
    """


class SapRechazaOrden(Exception):
    """SAP abrió OTRO popup en vez del de crear orden. El motivo es el texto de
    SAP, sin el `repr` de COM: `main.py` lo loguea sin traceback para que el
    clasificador lea lo que dijo SAP (ver `_cortar_por_popup_inesperado`)."""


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

# Campo "Orden" de la cabecera del aviso en IW22: dice si el aviso YA tiene una
# orden vinculada. Lo usan la guarda anti-duplicado y la lectura de último recurso
# del número de orden.
ID_AVISO_ORDEN = "wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/txtVIQMEL-AUFNR"

# VKeys SAP
VKEY_ENTER  = 0
VKEY_BACK   = 3   # F3
VKEY_SAVE   = 11  # Ctrl+S
VKEY_RELEASE = 8  # F8 (banderita / liberar)
VKEY_CANCEL = 12  # F12


def _get_session():
    sap = win32com.client.GetObject("SAPGUI")
    app = sap.GetScriptingEngine
    conn = app.Children(0)
    return conn.Children(0)


def _pausa(seg: float = PAUSA) -> None:
    time.sleep(seg)


class SapNoAbrioPantalla(Exception):
    """Tras StartTransaction, SAP no mostró la pantalla inicial esperada."""


def _diagnostico_pantalla(session) -> str:
    """Foto de texto de dónde está SAP: tx, programa, barra de estado y popup.

    Todo en try: es diagnóstico y no puede romper nada. Existe porque el 02/11/2026
    puntuales y cancelaciones fallaron 0/N con 'control could not be found by id'
    y no quedó nada que dijera en qué pantalla estaba SAP.
    """
    partes = []
    try:
        info = session.Info
        partes.append(f"tx={info.Transaction!r} programa={info.Program!r} pantalla={info.ScreenNumber}")
    except Exception as e:
        partes.append(f"info no disponible ({type(e).__name__})")
    try:
        sbar = session.findById("wnd[0]/sbar")
        partes.append(f"barra=[{sbar.MessageType}] {sbar.Text!r}")
    except Exception:
        partes.append("barra no disponible")
    try:
        partes.append(f"ventanas={session.Children.Count}")
        wnd1 = session.findById("wnd[1]")
        partes.append(f"POPUP titulo={wnd1.Text!r}")
        try:
            partes.append(f"popup_texto={wnd1.findById('usr').Text!r}")
        except Exception:
            pass
    except Exception:
        pass
    return " | ".join(partes)


def _ir_a_transaccion(session, tcode: str) -> None:
    session.StartTransaction(tcode)
    _pausa(PAUSA_L)
    # Si SAP abrió un popup de "¿Descartar cambios?" o similar, confirmarlo
    _descartar_popup_cambios(session)
    if tcode == "IW22":
        _verificar_pantalla_iw22(session)


def _verificar_pantalla_iw22(session) -> None:
    """IW22 arranca siempre en la pantalla con el campo del número de aviso."""
    try:
        session.findById("wnd[0]/usr/ctxtRIWO00-QMNUM")
        return
    except Exception:
        diag = _diagnostico_pantalla(session)
        logger.error(f"[diag] IW22 no abrio en la pantalla inicial: {diag}")
        raise SapNoAbrioPantalla(f"IW22 no abrio en la pantalla inicial ({diag})")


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


def _escribir_titulo_con_sufijo(session, id_: str, base: str, sufijo: str) -> str:
    """Escribe `base + sufijo` recortando la BASE, nunca el sufijo. Devuelve lo escrito.

    Los títulos de SAP topan en 40 (QMTXT del aviso, KTEXT de la orden) y pasarse
    hace fallar el `.Text` con "invalid argument" (error 613). El 24/08/2026 el
    aviso S00919343/26 venía con el título ya en 40/40 —'SANTA FE AV. Y CARRANZA,
    ANGEL JUSTINIAN', que SUACI ya había cortado— y agregarle ' PPU' lo dejaba en
    44: la corrida de puntuales de las 17:00 murió ahí, 0/1 avisos.

    Truncar el resultado entero, que es lo que hace `_set_ktext` en plantaciones,
    acá NO sirve y es peor que no hacer nada: cortar 'SANTA FE ... JUSTINIAN PPU'
    a 40 devuelve exactamente el título original, sin el sufijo. Como el flujo
    decide si ya procesó un aviso con `endswith("PPU")`, ese aviso volvería a
    procesarse en cada corrida, para siempre. Por eso se recorta la base y el
    sufijo se preserva entero.

    Si no se puede leer el `MaxLength` del campo, se escribe sin recortar: es el
    comportamiento de antes, y un `.Text` que falla avisa, mientras que un
    truncado inventado sobre un largo adivinado corrompe el dato en silencio.
    """
    base = base.strip()
    campo = session.findById(id_)
    valor = base + sufijo
    try:
        maxlen = int(campo.MaxLength)
    except Exception:
        maxlen = 0
    if maxlen and len(valor) > maxlen and maxlen > len(sufijo):
        valor = base[:maxlen - len(sufijo)].strip() + sufijo
        logger.warning(
            f"Título '{base}' ({len(base)}) + '{sufijo}' no entra en el campo "
            f"({maxlen}) — se recorta la base y queda '{valor}'"
        )
    campo.Text = valor
    _pausa(0.2)
    return valor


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

def msg_orden_ya_en_sap(fila, direccion: str, aviso: str, orden: str) -> str:
    """Texto del salteo por orden ya vinculada en SAP. Va al PDF de Guido."""
    return (
        f"Fila {fila} ({direccion or 'sin direccion'} / {aviso}): en SAP ya tiene "
        f"vinculada la orden {orden} — se OMITE para no duplicar la orden. Revisar con "
        "Guido/Ale si corresponde copiar ese número a la col C y marcar la col E."
    )


def msg_aviso_cerrado_en_sap(fila, direccion: str, aviso: str,
                             estado_usr: str, estado_sis: str) -> str:
    """Texto del salteo por aviso cerrado/cancelado en SAP. Va al PDF de Guido.

    Sin `aviso ` en minúscula seguido de palabra: `RE_AVISO_INVALIDO` lo leería
    como un campo Aviso mal cargado (ver `..\\_alertas\\README.md`).
    """
    return (
        f"Fila {fila} ({direccion or 'sin direccion'} / {aviso}): el Sheet lo tiene "
        f"para cargar, pero en SAP está cerrado (status '{estado_usr or '-'}', "
        f"sistema '{estado_sis or '-'}') y no admite orden — se OMITE. Revisar con "
        "Guido/Ale: si corresponde cargarlo, hay que reabrirlo en SAP; si no, "
        "marcar la col E como CANC."
    )


# Estados de usuario con los que el aviso todavía puede recibir orden. Mismo
# criterio que `_preparar_aviso_secundario`.
ESTADOS_AVISO_ABIERTO = ("INIC", "PLAN", "VERI")
# Status de sistema de aviso concluido: SAP no le deja crear orden. `MEAB` NO va:
# es "Mensaje abierto" (docs/decisiones.md) y lo tienen los avisos sanos — con él
# acá, del 14 al 16/10/2026 puntuales frenó todo (0 órdenes, 8 avisos INIC). El
# cancelado lo da el status de usuario (CANC). Sin un código de cerrado leído en
# SAP, esto queda vacío.
STATUS_SISTEMA_CERRADO: tuple[str, ...] = ()


def aviso_cerrado(estado_usr: str, estado_sis: str) -> bool:
    """True si el aviso no puede recibir orden. Un campo que no se pudo leer
    ('') no cuenta como cerrado: ante la duda sigue el flujo de siempre."""
    usr = (estado_usr or "").strip().upper()
    sis = (estado_sis or "").strip().upper().split()
    if usr and not any(e in usr for e in ESTADOS_AVISO_ABIERTO):
        return True
    return any(s in sis for s in STATUS_SISTEMA_CERRADO)


# El ícono Crear orden abre 'Abrir orden' (238 de 238 en el log al 14/10/2026).
TITULOS_POPUP_CREAR_ORDEN = ("abrir orden", "crear orden")


def _neutralizar_aviso(texto: str) -> str:
    """'Aviso' en mayúscula en un texto que redacta SAP (RE_AVISO_INVALIDO).
    Copia de `sap_extracciones._neutralizar_aviso`."""
    return re.sub(r"\baviso\b", "Aviso", texto)


def _texto_popup(session, wnd_id: str = "wnd[1]") -> str:
    """El CONTENIDO de un popup en una línea: los textos de sus controles, sin
    repetir y acotados. Copia de `sap_extracciones._texto_popup`."""
    textos: list[str] = []

    def recorrer(obj, nivel: int = 0) -> None:
        if nivel > 6 or len(textos) >= 25:
            return
        try:
            texto = (obj.Text or "").strip()
        except Exception:
            texto = ""
        if len(texto) > 2 and texto not in textos:
            textos.append(texto)
        try:
            for j in range(obj.Children.Count):
                recorrer(obj.Children(j), nivel + 1)
        except Exception:
            pass

    try:
        recorrer(session.findById(wnd_id))
    except Exception:
        return ""
    return _neutralizar_aviso(" | ".join(textos))


def _boton_por_texto(session, wnd_id: str, fragmento: str):
    """El primer botón del popup cuyo texto contenga `fragmento`, o None."""
    hallado = []

    def recorrer(obj, nivel: int = 0) -> None:
        if nivel > 6 or hallado:
            return
        try:
            if ("button" in str(obj.Type).lower()
                    and fragmento in (obj.Text or "").lower()):
                hallado.append(obj)
                return
            for j in range(obj.Children.Count):
                recorrer(obj.Children(j), nivel + 1)
        except Exception:
            pass

    try:
        recorrer(session.findById(wnd_id))
    except Exception:
        return None
    return hallado[0] if hallado else None


def _detalle_popup(session, wnd_id: str = "wnd[1]") -> str:
    """Lo que hay detrás de 'Info detallada': donde SAP nombra el status que
    prohíbe la operación. Botón informativo, no graba. Copia de
    `sap_extracciones._detalle_popup`."""
    boton = _boton_por_texto(session, wnd_id, "info detallada")
    if boton is None:
        return ""
    antes = _texto_popup(session, wnd_id)
    try:
        boton.Press()
        _pausa(PAUSA)
    except Exception as e:
        logger.warning(f"No se pudo abrir 'Info detallada' del popup: {e}")
        return ""
    detalle = _texto_popup(session, "wnd[2]")
    if detalle:
        _cerrar_popup(session, "wnd[2]")
        return detalle
    ahora = _texto_popup(session, wnd_id)
    return ahora if ahora and ahora != antes else ""


def _cerrar_popup(session, wnd_id: str = "wnd[1]", numero_aviso: str = "") -> None:
    """Cierra un popup inesperado con Cancelar (F12), NUNCA con 'Sí' ni Enter:
    sobre un aviso a medio cargar el 'Sí' puede grabar."""
    try:
        session.findById(wnd_id).sendVKey(VKEY_CANCEL)
        _pausa(PAUSA)
    except Exception as e:
        quien = f"Aviso {numero_aviso}: " if numero_aviso else ""
        logger.warning(f"{quien}no se pudo cerrar el popup {wnd_id} con Cancelar: {e}")


def _cortar_por_popup_inesperado(session, numero_aviso: str) -> None:
    """Si el ícono Crear orden abrió OTRO popup, corta con lo que ese popup dice.

    Sin esto se escribía a ciegas en `RIWO00-AUART` y el caso moría con un
    'control could not be found by id' reportado como "probablemente ya existe
    una orden" (13-14/10/2026, popup 'Defecto en insp.status'). Mismo arreglo
    que extracciones y corte de raíz. Sin popup no hace nada: ese camino sigue
    en `_completar_popup_crear_orden`.
    """
    try:
        titulo = (session.findById("wnd[1]").Text or "").strip()
    except Exception:
        return
    if not titulo or any(t in titulo.lower() for t in TITULOS_POPUP_CREAR_ORDEN):
        return
    detalle = _texto_popup(session)
    info = _detalle_popup(session)
    # Sin reset acá, como el camino de error de siempre: el aviso siguiente
    # arranca con `_reset_a_menu_principal`.
    _cerrar_popup(session, numero_aviso=numero_aviso)
    raise SapRechazaOrden(
        f"SAP no deja crear la orden y abre '{titulo}'. "
        f"Dice: {detalle or '(popup sin texto legible)'}"
        + (f". Detalle: {info}" if info else "")
    )


# ---------------------------------------------------------------------------
# Vinculación de avisos (Guido 21/08/2026)
# ---------------------------------------------------------------------------
# Cuando la col B trae dos o tres avisos, no es un error: se vinculan. Todos
# tienen que estar en VERI, se le crea la orden al primero como siempre, y los
# demás se pegan en la columna Aviso de la pestaña Objetos de esa orden.
# IDs calibrados el 21/08/2026 — ver docs/ids-sap-calibrados.md.
TAB_OBJETOS = "tabpIOLU"
TBL_OBJETOS = ("wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1107"
               "/tabsTS_1100/tabpIOLU/ssubSUB_AUFTRAG:SAPLIWOL:0300"
               "/tblSAPLIWOLOBJK_120")
COL_OBJ_AVISO = 9      # ctxtRIWOL-IHNUM
COL_OBJ_UBIC  = 7      # ctxtRIWOL-TPLNR — lo completa SAP
COL_OBJ_DESC  = 10     # txtRIWOL-QMTXT  — lo completa SAP

ID_AVISO_QMNUM_ACCESO = "wnd[0]/usr/ctxtRIWO00-QMNUM"
ID_AVISO_ESTADO = "wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/txtRIWO00-ASTXT"
# Status de sistema del aviso ('MEAB MEAB' en uno cancelado). Leído en vivo en
# IW23 el 14/10/2026 sobre S01059175/26.
ID_AVISO_STATUS_SISTEMA = "wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/txtRIWO00-STTXT"
ID_AVISO_TITULO = ("wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/subNOTIF_TYPE:SAPLIQS0:1051"
                   "/txtVIQMEL-QMTXT")


def _celda_objetos(campo: str, col: int, fila: int) -> str:
    return f"{TBL_OBJETOS}/{campo}[{col},{fila}]"


def _texto_celda(session, campo: str, col: int, fila: int) -> str:
    """Texto de una celda de la lista de objetos, ya sin el placeholder.

    Una celda vacía NO devuelve '': devuelve subrayados ('____________'), así
    que sin limpiarlos toda fila parecería ocupada.
    """
    try:
        return (session.findById(_celda_objetos(campo, col, fila)).Text or "").replace("_", "").strip()
    except Exception:
        return ""


def _tipo_barra(session) -> str:
    """Tipo del mensaje de la barra ('S', 'W', 'E', 'A', o '')."""
    try:
        return (session.findById("wnd[0]/sbar").MessageType or "").upper()
    except Exception:
        return ""


def _hay_popup(session) -> bool:
    try:
        session.findById("wnd[1]")
        return True
    except Exception:
        return False


def _barra_es_error(session) -> bool:
    return _tipo_barra(session) in ("E", "A")


def _ir_a_objetos(session) -> bool:
    """Activa la pestaña Objetos de la orden y espera a que la tabla exista."""
    for _ in range(10):
        try:
            session.findById(_celda_objetos("ctxtRIWOL-IHNUM", COL_OBJ_AVISO, 0))
            return True
        except Exception:
            pass
        _seleccionar_tab(session, TAB_OBJETOS)
        _confirmar_advertencias(session)
        try:
            session.findById(_celda_objetos("ctxtRIWOL-IHNUM", COL_OBJ_AVISO, 0))
            return True
        except Exception:
            try:
                session.findById("wnd[0]").sendVKey(VKEY_ENTER)
            except Exception:
                pass
            _pausa(PAUSA)
    return False


def _avisos_en_objetos(session) -> list:
    """Los avisos que hoy figuran en la lista de objetos de la orden."""
    presentes = []
    try:
        filas = session.findById(TBL_OBJETOS).VisibleRowCount
    except Exception:
        return presentes
    for f in range(filas):
        av = _texto_celda(session, "ctxtRIWOL-IHNUM", COL_OBJ_AVISO, f)
        if av:
            presentes.append(av.upper())
    return presentes


def _preparar_aviso_secundario(session, numero_aviso: str) -> str:
    """
    Lleva un aviso SECUNDARIO a VERI para poder vincularlo después.

    No le crea orden ni le toca el título: sólo el status, que es lo que SAP pide
    para aceptarlo en la lista de objetos. Devuelve "ok" / "skip" (ya tiene orden
    propia o está cerrado) / "error".

    Deja el título del aviso en `_preparar_aviso_secundario.ultimo_titulo`: es lo
    que le dice a Guido de qué aviso se trata cuando no se puede vincular.
    """
    logger.info(f"IW22: preparando aviso secundario {numero_aviso} (llevar a VERI)")
    _preparar_aviso_secundario.ultimo_titulo = ""  # type: ignore[attr-defined]
    # Lo que contestó SAP al rechazar el grabado, para que el renglón de Guido
    # diga qué corregir y no sólo "no lo dejó pasar" (18/11/2026).
    _preparar_aviso_secundario.ultimo_motivo = ""  # type: ignore[attr-defined]
    _reset_a_menu_principal(session)
    _ir_a_transaccion(session, "IW22")
    _escribir_campo(session, ID_AVISO_QMNUM_ACCESO, numero_aviso)
    _enter(session, 1)
    try:
        titulo = (_leer_campo(session, ID_AVISO_TITULO) or "").strip()
    except Exception:
        titulo = ""
    _preparar_aviso_secundario.ultimo_titulo = titulo  # type: ignore[attr-defined]
    logger.info(f"Título del aviso secundario {numero_aviso}: '{titulo}'")

    # Si ya tiene orden vinculada, no corresponde tocarlo: la misma guarda
    # anti-duplicado que protege al aviso principal.
    try:
        orden_vinculada = _leer_campo(session, ID_AVISO_ORDEN).strip()
    except Exception:
        orden_vinculada = ""
    if orden_vinculada:
        logger.warning(
            f"El aviso {numero_aviso} ya tiene la orden {orden_vinculada} — no se vincula."
        )
        return "skip"

    estado_actual = _leer_campo(session, ID_AVISO_ESTADO)
    logger.info(f"Estado del aviso secundario {numero_aviso} al abrir: '{estado_actual}'")
    estado_norm = estado_actual.strip().upper()
    if estado_norm and not any(e in estado_norm for e in ("INIC", "PLAN", "VERI")):
        logger.warning(
            f"El aviso {numero_aviso} está en estado '{estado_actual}': ya tiene orden "
            f"propia o está cerrado/cancelado. No se vincula."
        )
        return "skip"

    if "VERI" in estado_norm:
        logger.info(f"El aviso {numero_aviso} ya estaba en VERI — listo para vincular")
        return "ok"

    try:
        if "PLAN" not in estado_norm:
            _fijar_status(session, "PLAN")
        _fijar_status(session, "VERI")
    except Exception as e:
        logger.error(f"No se pudo avanzar el status del aviso {numero_aviso}: {e}")
        return "error"

    try:
        session.findById("wnd[0]/mbar/menu[0]/menu[7]").Select()
        _pausa(PAUSA_L)
    except Exception as e:
        logger.error(f"No se pudo grabar el aviso {numero_aviso}: {e}")
        return "error"

    # Lo que dijo SAP al grabar, SIEMPRE: sin esto el 17/11/2026 el grabado de
    # S01223625/26 falló tres veces seguidas sin dejar rastro de por qué.
    barra_grabado = _neutralizar_aviso(_barra_estado(session))
    tipo_grabado = _tipo_barra(session)
    logger.info(
        f"IW22: tras grabar el secundario {numero_aviso} -> "
        f"barra=[{tipo_grabado}] '{barra_grabado}'"
    )
    if _hay_popup(session):
        try:
            titulo_popup = (session.findById("wnd[1]").Text or "").strip()
        except Exception:
            titulo_popup = ""
        texto_popup = _texto_popup(session)
        _preparar_aviso_secundario.ultimo_motivo = (  # type: ignore[attr-defined]
            titulo_popup or (texto_popup or "")[:150]).strip()
        # Cancelar (F12), nunca 'Sí': sobre un aviso a medio cargar puede grabar.
        _cerrar_popup(session, numero_aviso=numero_aviso)
        logger.error(
            f"La grabación del aviso {numero_aviso} en VERI no llegó a completarse: "
            f"SAP abrió '{titulo_popup}'. Dice: "
            f"{texto_popup or '(popup sin texto legible)'} — no se vincula."
        )
        _reset_a_menu_principal(session)
        return "error"

    if tipo_grabado in ("E", "A"):
        _preparar_aviso_secundario.ultimo_motivo = barra_grabado  # type: ignore[attr-defined]
        logger.error(
            f"SAP rechazó el grabar del aviso {numero_aviso}: '{barra_grabado}'"
        )
        _reset_a_menu_principal(session)
        return "error"

    # Verificar releyendo DESDE CERO, en IW23 (visualizar, no bloquea). Releer la
    # misma pantalla no prueba nada: si el Grabar no se completó, el detalle sigue
    # abierto mostrando el VERI que se acaba de marcar. Así el 17/11/2026 el log
    # dijo "quedó en VERI" tres veces sobre un aviso que en SAP seguía en INIC.
    _reset_a_menu_principal(session)
    try:
        _ir_a_transaccion(session, "IW23")
        _escribir_campo(session, ID_AVISO_QMNUM_ACCESO, numero_aviso)
        _enter(session, 1)
        estado_post = _leer_campo(session, ID_AVISO_ESTADO)
    except Exception as e:
        estado_post = f"<no leído: {e}>"
    finally:
        _reset_a_menu_principal(session)
    if "VERI" not in estado_post.upper():
        logger.error(
            f"Releído el aviso {numero_aviso} en IW23 después de grabar, quedó en "
            f"'{estado_post}' y no en VERI: la grabación no llegó a completarse "
            f"— no se vincula. Tras grabar, la barra decía: [{tipo_grabado}] "
            f"'{barra_grabado}'"
        )
        return "error"

    logger.info(f"El aviso {numero_aviso} quedó en VERI ('{estado_post}', releído en IW23)")
    return "ok"


def _vincular_avisos(session, avisos: list) -> list:
    """
    Pega los avisos secundarios en la pestaña Objetos de la orden abierta.

    Devuelve los que quedaron en la lista, releídos de SAP. Nunca pisa una fila
    ocupada: la orden creada desde un aviso ya trae el principal en la fila 0.
    """
    if not avisos:
        return []
    if not _ir_a_objetos(session):
        logger.error(
            f"No se pudo abrir la pestaña Objetos — quedan sin vincular: {', '.join(avisos)}"
        )
        return []

    ya_presentes = _avisos_en_objetos(session)
    logger.info(f"  Objetos: la lista ya trae {ya_presentes or 'nada'}")
    try:
        max_filas = session.findById(TBL_OBJETOS).VisibleRowCount
    except Exception as e:
        logger.error(f"No se pudo leer la lista de objetos: {e}")
        return []

    for aviso_extra in avisos:
        if aviso_extra.upper() in ya_presentes:
            logger.info(f"  Objetos: {aviso_extra} ya estaba vinculado — no se repite")
            continue
        destino = None
        for f in range(max_filas):
            if not _texto_celda(session, "ctxtRIWOL-IHNUM", COL_OBJ_AVISO, f):
                destino = f
                break
        if destino is None:
            logger.error(
                f"  Objetos: no hay fila libre en la lista para {aviso_extra} — sin vincular"
            )
            continue
        try:
            session.findById(
                _celda_objetos("ctxtRIWOL-IHNUM", COL_OBJ_AVISO, destino)
            ).Text = aviso_extra
            _pausa(0.2)
            _enter(session, 1)
            _confirmar_advertencias(session)
        except Exception as e:
            logger.error(f"  Objetos: error pegando {aviso_extra} en la fila {destino}: {e}")
            continue
        # SAP también rechaza con un POPUP, no sólo con la barra (17/11/2026:
        # 'Defecto en insp.status — Asignar orden'). Si queda abierto tapa todo lo
        # que sigue y la orden muere sin grabarse con un "orden vacía" que no dice
        # nada. Se cierra con Cancelar y se corta SIN grabar: sacar el aviso de la
        # lista no está calibrado, y una orden a medias no se graba.
        if _hay_popup(session):
            try:
                titulo_popup = (session.findById("wnd[1]").Text or "").strip()
            except Exception:
                titulo_popup = ""
            texto_popup = _texto_popup(session)
            info = _detalle_popup(session)
            _cerrar_popup(session, numero_aviso=aviso_extra)
            raise SapRechazaOrden(
                f"SAP no acepta el aviso {aviso_extra} en la lista de objetos de la "
                f"orden: abre '{titulo_popup}'. Dice: "
                f"{texto_popup or '(popup sin texto legible)'}"
                + (f". Detalle: {info}" if info else "")
                + ". La orden no se grabó."
            )
        if _barra_es_error(session):
            logger.error(f"  Objetos: SAP rechazó {aviso_extra}: '{_barra_estado(session)}'")
            continue
        ubic = _texto_celda(session, "ctxtRIWOL-TPLNR", COL_OBJ_UBIC, destino)
        desc = _texto_celda(session, "txtRIWOL-QMTXT", COL_OBJ_DESC, destino)
        logger.info(
            f"  Objetos: {aviso_extra} pegado en la fila {destino} (ubic='{ubic}' desc='{desc}')"
        )
        ya_presentes = _avisos_en_objetos(session)

    presentes_final = _avisos_en_objetos(session)
    vinculados = [a for a in avisos if a.upper() in presentes_final]
    faltan = [a for a in avisos if a not in vinculados]
    if faltan:
        logger.error(f"  Objetos: quedaron SIN vincular: {', '.join(faltan)}")
    return vinculados


def verificar_vinculacion(session, numero_orden: str, avisos: list) -> list:
    """
    Reabre la orden GRABADA en IW33 y confirma qué avisos quedaron vinculados.

    El "OK" del log no es evidencia: con la sesión degradada las escrituras dejan
    de persistir en silencio, así que la lista se relee del servidor después del
    Grabar. IW33 es *visualizar*: no toma el bloqueo de la orden.
    """
    if not avisos or not numero_orden:
        return []
    logger.info(f"Verificando en IW33 la vinculación de la orden {numero_orden}")
    presentes = []
    try:
        _ir_a_transaccion(session, "IW33")
        _escribir_campo(session, "wnd[0]/usr/ctxtCAUFVD-AUFNR", numero_orden)
        _enter(session, 1)
        _confirmar_advertencias(session)
        if not _ir_a_objetos(session):
            logger.error(
                f"No se pudo abrir Objetos en IW33 para verificar {numero_orden} — "
                f"la vinculación queda SIN confirmar"
            )
            return []
        presentes = _avisos_en_objetos(session)
    except Exception as e:
        logger.error(f"Error verificando la vinculación de {numero_orden}: {e}")
        return []
    finally:
        try:
            _reset_a_menu_principal(session)
        except Exception:
            pass

    confirmados = [a for a in avisos if a.upper() in presentes]
    faltan = [a for a in avisos if a not in confirmados]
    if confirmados:
        logger.info(
            f"Verificado en SAP: la orden {numero_orden} tiene vinculado/s "
            f"{', '.join(confirmados)} (lista completa: {presentes})"
        )
    if faltan:
        logger.error(
            f"Verificado en SAP: la orden {numero_orden} NO tiene vinculado/s "
            f"{', '.join(faltan)}: la vinculación no llegó a completarse pese a "
            f"que la escritura no dio error (lista leída: {presentes})"
        )
    return confirmados


def procesar_iw22(aviso: Aviso,
                  periodo_orden: tuple[str, str, str] | None = None) -> tuple[str, str]:
    """
    Ejecuta el flujo completo de IW22 para un aviso.
    Devuelve (numero_orden, titulo_con_ppu).

    `periodo_orden` = (fecha_ini 'DD.MM.AAAA', fecha_fin, 'MM/AAAA'): el mes de la
    orden. Sin pasarlo es el mes en curso (puntuales, `main.py`). Puntuales
    aceptados le pasa el mes de liquidación de la fila (col T), igual que sin
    aviso (Jonathan, 04/12 y 14/12/2026).
    """
    session = _get_session()
    numero_aviso = aviso.numero
    if periodo_orden:
        fecha_ini, fecha_fin, periodo = periodo_orden
    else:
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

    # GUARDA ANTI-DUPLICADO (18/08/2026): si el aviso ya tiene orden vinculada, no
    # se le crea otra. Va acá, apenas se abre el detalle y ANTES de tocar título,
    # grupo planificador o status, para que el aviso quede como estaba.
    # Una orden de más se liquida y se paga.
    orden_vinculada = _leer_campo(session, ID_AVISO_ORDEN).strip()
    if orden_vinculada:
        pos = aviso.posiciones[0] if aviso.posiciones else None
        fila = pos.row_index if pos else "?"
        direccion = pos.direccion if pos else ""
        _reset_a_menu_principal(session)
        raise OrdenYaExiste(
            msg_orden_ya_en_sap(fila, direccion, numero_aviso, orden_vinculada))

    # GUARDA DE AVISO CERRADO (14/10/2026): un aviso CANC / MEAB no admite orden,
    # y sin esto el flujo le marcaba PLAN y VERI y apretaba Grabar antes de que
    # SAP lo rechazara. Mismo lugar y mismo criterio que la guarda de arriba:
    # antes de tocar nada del aviso.
    estado_usr = _leer_campo(session, ID_AVISO_ESTADO)
    estado_sis = _leer_campo(session, ID_AVISO_STATUS_SISTEMA)
    if aviso_cerrado(estado_usr, estado_sis):
        pos = aviso.posiciones[0] if aviso.posiciones else None
        fila = pos.row_index if pos else "?"
        direccion = pos.direccion if pos else ""
        _reset_a_menu_principal(session)
        raise AvisoCerradoEnSap(msg_aviso_cerrado_en_sap(
            fila, direccion, numero_aviso, estado_usr.strip(), estado_sis.strip()))

    # Avisos extra de la misma celda de col B (Guido 21/08/2026): se llevan a VERI
    # ANTES de tocar el principal, así sabemos con cuáles contamos. Va DESPUÉS de
    # la guarda anti-duplicado a propósito: si el principal ya tiene orden, la
    # fila no se procesa y no queremos haber movido el status de ningún otro
    # aviso. Los que no lleguen a VERI no se vinculan y salen en el informe de
    # Guido; la orden se crea igual con los que sí.
    procesar_iw22._ultimos_vinculados = []      # type: ignore[attr-defined]
    procesar_iw22._ultimos_no_vinculados = []   # type: ignore[attr-defined]
    a_vincular = []
    if aviso.avisos_secundarios:
        for extra in aviso.avisos_secundarios:
            estado_sec = _preparar_aviso_secundario(session, extra)
            if estado_sec == "ok":
                a_vincular.append(extra)
            else:
                titulo_sec = getattr(_preparar_aviso_secundario, "ultimo_titulo", "")
                motivo_sap = getattr(_preparar_aviso_secundario, "ultimo_motivo", "")
                motivo = ("ya tiene orden propia o está cerrado en SAP"
                          if estado_sec == "skip"
                          else "SAP no lo dejó pasar a VERI")
                if estado_sec != "skip" and motivo_sap:
                    motivo += f": SAP contestó '{motivo_sap}'"
                if titulo_sec:
                    motivo += f" (en SAP figura como '{titulo_sec}')"
                procesar_iw22._ultimos_no_vinculados.append(  # type: ignore[attr-defined]
                    (extra, motivo))
                logger.warning(f"El aviso {extra} no se va a vincular: {motivo}")
        # Volver al aviso principal, que es donde sigue el flujo.
        _reset_a_menu_principal(session)
        _ir_a_transaccion(session, "IW22")
        _escribir_campo(session, "wnd[0]/usr/ctxtRIWO00-QMNUM", numero_aviso)
        _enter(session, 1)

    # Leer título actual (pantalla de detalle)
    ID_TITULO = "wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/subNOTIF_TYPE:SAPLIQS0:1051/txtVIQMEL-QMTXT"
    titulo_original = _leer_campo(session, ID_TITULO)
    logger.info(f"IW22: título original ({len(titulo_original.strip())}) "
                f"'{titulo_original.strip()}'")

    # Agregar PPU al título si no está ya
    if titulo_original.strip().upper().endswith("PPU"):
        titulo_con_ppu = titulo_original.strip()
        logger.debug("Título ya termina en PPU, no se modifica")
    else:
        titulo_con_ppu = _escribir_titulo_con_sufijo(
            session, ID_TITULO, titulo_original, " PPU")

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

    # Verificar el Grabar. Si SAP lo rechaza, el aviso queda sin persistir y el
    # ícono Crear orden contesta "Antes de crear la orden debe guardar el aviso",
    # sin popup: el caso moría con un 'control could not be found by id' leído
    # como "probablemente ya existe una orden" (19/10/2026, S01123445/26). Mismo
    # chequeo que extracciones y corte de raíz, que puntuales nunca había
    # portado. Sólo corta con barra E/A; un popup se loguea pero no se toca,
    # porque no sabemos si en el camino bueno aparece alguno.
    barra_grabado = _barra_estado(session)
    tipo_grabado = _tipo_barra(session)
    logger.info(f"IW22: tras grabar -> barra=[{tipo_grabado}] '{barra_grabado}'")
    try:
        titulo_popup = (session.findById("wnd[1]").Text or "").strip()
        logger.info(f"IW22: tras grabar -> popup '{titulo_popup}': {_texto_popup(session)}")
    except Exception:
        pass
    if tipo_grabado in ("E", "A"):
        _reset_a_menu_principal(session)
        raise SapRechazaOrden(
            f"SAP rechazó el grabado: '{_neutralizar_aviso(barra_grabado)}'. Lo "
            f"tiene que corregir el área — el robot no puede crearle la orden."
        )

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

    # Si SAP interpuso OTRO popup, cortar con lo que dice. Sin popup sigue el
    # camino de siempre, que aborta en `_completar_popup_crear_orden`.
    _cortar_por_popup_inesperado(session, numero_aviso)

    # Sin popup y con error en la barra: SAP dijo por qué no abre la orden. Se
    # corta con su texto (y con lo que dijo el Grabar) en vez de dejar que
    # `_completar_popup_crear_orden` adivine "ya existe una orden".
    tipo_click = _tipo_barra(session)
    if not _hay_popup(session) and tipo_click in ("E", "A"):
        texto = _neutralizar_aviso(_barra_estado(session))
        _reset_a_menu_principal(session)
        raise SapRechazaOrden(
            f"SAP no abrió el popup de crear orden. Dice: [{tipo_click}] '{texto}'. "
            f"Tras grabar, la barra decía: [{tipo_grabado}] "
            f"'{_neutralizar_aviso(barra_grabado)}'"
        )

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

    # Vinculación de los avisos extra en la pestaña Objetos, antes de los status
    # y del Grabar.
    if a_vincular:
        vinculados = _vincular_avisos(session, a_vincular)
        procesar_iw22._ultimos_vinculados = vinculados  # type: ignore[attr-defined]
        for pendiente in [a for a in a_vincular if a not in vinculados]:
            procesar_iw22._ultimos_no_vinculados.append(  # type: ignore[attr-defined]
                (pendiente, "SAP no lo aceptó en la lista de objetos de la orden"))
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
        numero_orden = _leer_campo(session, ID_AVISO_ORDEN).strip()

    if a_vincular and numero_orden:
        confirmados = verificar_vinculacion(session, numero_orden, a_vincular)
        procesar_iw22._ultimos_vinculados = confirmados  # type: ignore[attr-defined]
        for perdido in [a for a in a_vincular if a not in confirmados]:
            procesar_iw22._ultimos_no_vinculados.append(  # type: ignore[attr-defined]
                (perdido, "no quedó en la lista de objetos al releer la orden grabada"))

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
        # No seguir: sin popup no estamos en la pantalla de la orden nueva, y todo lo
        # que viene después opera contra otra pantalla. El 18/08/2026 eso arrastró 90 s
        # de cascada (status, pestañas, guardado) sobre la orden YA existente del aviso.
        logger.error(f"Error completando popup de crear orden: {e}")
        _listar_popup(session)
        raise RuntimeError(
            "SAP no abrió el popup de clase de orden: es probable que ya exista una "
            f"orden para este caso. No se sigue, para no tocar la orden existente ({e})"
        ) from e


ESPERA_CABECERA = 6   # intentos de encontrar la cabecera de la orden recién abierta


def _completar_campos_orden(session, fecha_ini: str, fecha_fin: str) -> None:
    """Completa Cl. actv. PM, fecha inicio y fin en la pantalla de la orden (pestaña Datos cab.)."""
    completar_cabecera(session, fecha_ini, fecha_fin, (
        ("clase de actividad", "ILART", CLASE_ACTIVIDAD_PM),
    ))


def completar_cabecera(session, fecha_ini: str, fecha_fin: str, datos) -> None:
    """Escribe la cabecera de la orden recién abierta: `datos` = (nombre, campo, valor) y las fechas.

    La usan puntuales, agrandar plantera, plantaciones y reposiciones.

    Si no puede, corta SIN grabar. Hasta el 29/12/2026 avisaba y seguía: con SAP muy
    lento la cabecera todavía no estaba, y la orden 408413896 (CONVENCION 1939) quedó
    grabada sin PPU y con fechas 25/12 al 03/01, contada como OK.
    """
    base = ("wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1100"
            "/tabsTS_1100/tabpIHKZ/ssubSUB_AUFTRAG:SAPLCOIH:1120")
    campos = (
        *((n, f"{base}/subHEADER:SAPLCOIH:0154/ctxtCAUFVD-{campo}", v) for n, campo, v in datos),
        ("fecha de inicio", f"{base}/subTERM:SAPLCOIH:7300/ctxtCAUFVD-GSTRP", fecha_ini),
        ("fecha de fin", f"{base}/subTERM:SAPLCOIH:7300/ctxtCAUFVD-GLTRP", fecha_fin),
    )

    def distintos() -> list[str]:
        leidos = [(n, session.findById(i).Text.strip(), v) for n, i, v in campos]
        return [f"{n} '{leido}' en vez de '{v}'" for n, leido, v in leidos if leido != v]

    def cortar(motivo: str) -> None:
        logger.info(f"[diag] cabecera de la orden: {_diagnostico_pantalla(session)}")
        _reset_a_menu_principal(session)
        raise RuntimeError(f"no se pudo escribir la cabecera de la orden ({motivo}). "
                           "No se grabó la orden; la toma la corrida siguiente")

    motivo = ""
    for intento in range(1, ESPERA_CABECERA + 1):
        try:
            for _, id_, valor in campos:
                session.findById(id_).Text = valor
                _pausa(0.2)
            motivo = "; ".join(distintos())
        except Exception as e:
            logger.debug(f"Cabecera de la orden, intento {intento}: {e}")
            motivo = "SAP no mostró los campos"
        if not motivo:
            break
        logger.info(f"Cabecera de la orden sin completar, intento {intento}: {motivo}")
        _pausa(PAUSA_L)
        if intento >= 2:
            # Esperar no alcanzó. El 29/12 la cabecera apareció después de un Enter.
            try:
                session.findById("wnd[0]").sendVKey(VKEY_ENTER)
            except Exception as e:
                logger.debug(f"Enter esperando la cabecera: {e}")
            _pausa(PAUSA_L)
    if motivo:
        cortar(motivo)

    # Enter para que SAP valide los campos antes de navegar a otra pestaña
    session.findById("wnd[0]").sendVKey(VKEY_ENTER)
    _pausa(PAUSA_L)
    # "Fecha de inicio se encuentra en el pasado" es un WARNING de barra de estado:
    # el primer Enter solo lo muestra; hay que reconfirmar con Enter para avanzar.
    _confirmar_advertencias(session)
    # Si apareció algún popup modal de validación, descartarlo también
    _descartar_popup_cambios(session)

    # Releer: SAP pudo cambiar un valor al validar. Si la pantalla no se deja leer acá,
    # no se frena: ya se releyó antes del Enter.
    try:
        motivo = "; ".join(distintos())
    except Exception as e:
        logger.info(f"Cabecera de la orden: no se pudo releer después de validar ({type(e).__name__})")
        motivo = ""
    if motivo:
        cortar(motivo)


# Pestaña Oper y tabla de operaciones (IDs reales calibrados)
TAB_OPER = ("wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1100"
            "/tabsTS_1100/tabpVGUE")
TABLA_OPER = ("wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1107"
              "/tabsTS_1100/tabpVGUE/ssubSUB_AUFTRAG:SAPLCOVG:3010/tblSAPLCOVGTCTRL_3010")
# Columnas: KTSCH = clave modelo (clave U/V), ARBEI = duración
COL_CLAVE = "ctxtAFVGD-KTSCH[5,{fila}]"
# Duración (Guido 29/05): va en columna "Duración" = DAUNO[13], NO en "Trabajo" = ARBEI[10]
COL_DURACION = "txtAFVGD-DAUNO[13,{fila}]"
COL_NRO_OPERACION = "txtAFVGD-VORNR[0,{fila}]"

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
    cargar_ampliaciones(session, list(enumerate(aviso.posiciones)))

    # Emplazamiento: navegar a la pestaña Emplaz. de la orden (una sola vez)
    _abrir_emplazamiento(session)
    _completar_emplazamiento(session, periodo)
    # NO usar F3 acá (saca de la orden): volver a Datos cab. seleccionando la pestaña
    _seleccionar_tab(session, "tabpIHKZ")


def cargar_ampliaciones(session, posiciones: list) -> None:
    """Datos del árbol (especie y altura) de cada posición, en SU operación.

    `posiciones` = [(fila de la tabla Oper, Posicion)]. La usan los cuatro caminos
    que cargan más de un árbol por orden: puntuales, puntuales aceptados, sin aviso
    y `_completar_ordenes`.

    Con más de una posición se releen todas al final: cada una quedaba bien al
    escribirla y la pisaba la siguiente (18/12/2026, Uriarte 1816).
    """
    for idx, pos in posiciones:
        _ir_a_pestana_oper(session)          # asegurar que estamos en Oper. antes de seleccionar
        _seleccionar_fila_oper(session, idx)
        operacion = _nro_operacion(session, idx)
        _abrir_ampliacion(session)
        _completar_ampliacion(session, pos.especie, pos.altura, pos, operacion)
        _volver(session)   # F3 desde Ampliación vuelve a la pestaña Oper.
        _confirmar_advertencias(session)
    if len(posiciones) > 1:
        _verificar_ampliaciones(session, posiciones)


def _verificar_ampliaciones(session, posiciones: list) -> None:
    """Reabre la Ampliación de cada posición y la compara con el Sheet. Sólo avisa."""
    for idx, pos in posiciones:
        try:
            _ir_a_pestana_oper(session)
            _seleccionar_fila_oper(session, idx)
            operacion = _nro_operacion(session, idx)
            _abrir_ampliacion(session)
            abierta = _nro_operacion_abierta(session)
            if operacion and abierta and abierta != operacion:
                motivo = f"al releer se abrió la operación {abierta} y no la {operacion}"
            else:
                motivo = _diferencia_ampliacion(
                    pos,
                    session.findById(f"{AMPLIACION_BASE}/ctxtAFVGD-USR00").Text,
                    session.findById(f"{AMPLIACION_BASE}/ctxtAFVGD-USR05").Text)
            _volver(session)
        except Exception as e:
            motivo = f"no se pudo releer la posición: {e}"
        if motivo:
            logger.warning(_msg_ampliacion_incompleta(pos, motivo))
        else:
            logger.info(f"Ampliación releída OK: operación {operacion or idx} = "
                        f"{pos.especie} / {pos.altura}")


def _diferencia_ampliacion(pos, especie_sap: str, altura_sap: str) -> str:
    """Qué no coincide entre la posición y lo releído ('' = igual). Sin SAP: se testea.

    SAP recorta la especie (20 caracteres) y devuelve la altura con decimales: '9' -> '9,000'.
    """
    quiere, hay = (pos.especie or "").strip().upper(), especie_sap.strip().upper()
    if hay != quiere[:20].strip():
        return f"al releer, la especie es '{especie_sap}' y tenía que ser '{pos.especie}'"

    def numero(texto: str):
        texto = (texto or "").strip().replace(",", ".")
        try:
            return float(texto or 0)
        except ValueError:
            return texto
    if numero(altura_sap) != numero(pos.altura):
        return f"al releer, la altura es '{altura_sap}' y tenía que ser '{pos.altura}'"
    return ""


def _nro_operacion(session, idx: int) -> str:
    """Nº de operación ('0020') de la fila idx de la tabla Oper. '' si no se puede leer."""
    return _leer_campo(session, f"{TABLA_OPER}/{COL_NRO_OPERACION.format(fila=idx)}").strip()


def _nro_operacion_abierta(session) -> str:
    """Nº de la operación abierta en la Ampliación. '' si no se puede leer.

    Se compara el número y no la clave: la 2ª y la 3ª posición son las dos AR-PP02.
    """
    return _leer_campo(session, ID_NRO_OPERACION_ABIERTA).strip()


def _desmarcar_filas_oper(tabla, salvo: int) -> None:
    """Saca la marca de las filas a la vista que no sean `salvo`.

    La marca NO se va sola al volver de la Ampliación. Con dos filas marcadas SAP
    abre la primera: los datos del 2º árbol pisaban los del 1º y la 2ª posición
    quedaba vacía, sin ningún error (18/12/2026: 23 de 28 órdenes).
    """
    try:
        base, visibles = tabla.VerticalScrollbar.Position, tabla.VisibleRowCount
    except Exception:
        base, visibles = 0, salvo + 1
    for i in range(base, base + visibles):
        if i == salvo:
            continue
        try:
            fila = tabla.getAbsoluteRow(i)
            if fila.Selected:
                fila.Selected = False
        except Exception:
            break          # se terminaron las filas


def _seleccionar_fila_oper(session, idx: int) -> None:
    """
    Selecciona la fila idx de la tabla de operaciones para que btnBTN_VGD5 (Ampliación)
    actúe sobre esa operación: la marca (.Selected), desmarca las demás y posiciona el cursor.
    """
    try:
        tabla = session.findById(TABLA_OPER)
        _desmarcar_filas_oper(tabla, salvo=idx)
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
# Nº de la operación abierta, en el encabezado del detalle (leído en vivo 18/12/2026)
ID_NRO_OPERACION_ABIERTA = ("wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1200"
                            "/subSUB_AVO_KOPF:SAPLCOIH:1201/txtAFVGD-VORNR")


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


def _msg_ampliacion_incompleta(pos, motivo: str) -> str:
    r"""Texto del fallo al cargar la Ampliación de una operación.

    Es TÉCNICO: la orden se crea igual, así que nadie lo ve del lado del negocio
    —el resumen de la corrida la cuenta como OK— y la especie y la altura quedan
    vacías en una orden que después se liquida y se paga.

    Formato `Fila N (dato del caso): motivo`, el que `..\_alertas\incidencias.py`
    sabe convertir en una incidencia con el caso identificado. Nunca sólo el nº de
    fila: para cuando alguien lee el informe esa fila ya es otra. Y sin `aviso `
    en minúscula seguido de palabra, que `RE_AVISO_INVALIDO` leería como campo mal
    cargado, dejando de alertar por Telegram.

    El token técnico es "no se pudo completar la ampliacion", sin acentos a
    propósito para no depender de `_tolerante_token`.
    """
    if pos is None:
        ident = "Caso sin identificar"
    else:
        ident = (f"Fila {pos.row_index} "
                 f"({pos.direccion or 'sin direccion'} / {pos.aviso})")
    return (f"{ident}: no se pudo completar la ampliacion de la orden — {motivo}. "
            f"La orden se creó igual pero le faltan o quedaron mal la especie y/o la altura de copa: "
            f"hay que completarla a mano.")


def _escribir_campo_ampliacion(session, path: str, valor: str, etiqueta: str) -> str:
    """Escribe un campo de la Ampliación recortándolo al `MaxLength` de SAP.

    USR00 ("Especie común") admite 20 caracteres: mandarle la especie entera hace
    que SAP rechace el `.Text` con `invalid argument` (613). Y como USR05 se
    escribe DESPUÉS, dentro del mismo `try`, la orden se quedaba además sin la
    altura de copa.

    Pasó el 27/08/2026 en 9 de 12 avisos, el día que el Sheet empezó a traer el
    nombre científico ('Platanus x acerifolia (Platano)', 31 chars) en vez de
    'platano'. Las órdenes se crearon igual y la corrida informó 12/12 OK.
    `sap_aceptar_plantaciones` y `sap_reposiciones` ya recortaban; este motor, el
    de puntuales, nunca lo recibió — son gemelos y ya habían divergido antes.

    La redacción del truncado es la misma de esos dos a propósito: ya está en la
    `LISTA_BLANCA` de `..\\_alertas\\incidencias.py`, así que no genera incidencia.
    Truncar es el comportamiento correcto, no una falla.

    Devuelve el valor que quedó escrito, para poder verificarlo releyendo.
    """
    campo = session.findById(path)
    valor_final = valor
    try:
        maxlen = int(campo.MaxLength)
        if maxlen and len(valor_final) > maxlen:
            logger.warning(
                f"{etiqueta} '{valor}' ({len(valor)}) supera el máx del campo "
                f"({maxlen}) — se trunca a '{valor[:maxlen]}'"
            )
            valor_final = valor_final[:maxlen]
    except Exception:
        pass
    campo.Text = valor_final
    return valor_final


def _completar_ampliacion(session, especie: str, altura: str, pos=None,
                          operacion: str = "") -> None:
    """Completa la pantalla 'Datos de usuario' de la ampliación de una operación.

    `pos` (la `Posicion` del Drive) es opcional y sólo se usa para identificar el
    caso si algo falla: sin ella el aviso saldría con el nº de fila pelado, que
    para cuando alguien lee el informe ya apunta a otra fila.

    `operacion` es el nº de la operación que se quiso abrir: si la abierta es otra,
    no se escribe, porque pisaría los datos de otro árbol.
    """
    abierta = _nro_operacion_abierta(session) if operacion else ""
    if abierta and abierta != operacion:
        logger.warning(_msg_ampliacion_incompleta(
            pos, f"se abrió la operación {abierta} en vez de la {operacion}, no se escribe"))
        return
    base = ("wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1200"
            "/subSUB_AVO_TABSTRIP:SAPLCOIH:1205/tabsTS_1205/tabpVGD5/ssubSUB_AVO_DETAIL:SAPLCOIH:1250")
    esperados = {}
    try:
        # Clave de campo (suele venir precargada con ARB-DG)
        clave_actual = session.findById(f"{base}/ctxtAFVGD-SLWID").Text
        if clave_actual.strip().upper() != CLAVE_AMPLIACION:
            session.findById(f"{base}/ctxtAFVGD-SLWID").Text = CLAVE_AMPLIACION
            session.findById("wnd[0]").sendVKey(VKEY_ENTER)
            _pausa(PAUSA_L)
        # Especie (Comun) = USR00, Altura Copa (poda) = USR05
        esperados["USR00"] = _escribir_campo_ampliacion(
            session, f"{base}/ctxtAFVGD-USR00", especie, "Especie")
        _pausa(0.2)
        esperados["USR05"] = _escribir_campo_ampliacion(
            session, f"{base}/ctxtAFVGD-USR05", altura, "Altura de copa")
        _pausa(0.2)
    except Exception as e:
        logger.warning(_msg_ampliacion_incompleta(pos, f"SAP rechazó el valor: {e}"))
        return

    # Verificar releyendo: el "OK" del log no es evidencia. Con la sesión
    # degradada las escrituras dejan de persistir en silencio, y acá el costo es
    # una orden que se liquida sin especie ni altura.
    for campo_id, esperado in esperados.items():
        try:
            leido = session.findById(f"{base}/ctxtAFVGD-{campo_id}").Text
        except Exception as e:
            logger.warning(_msg_ampliacion_incompleta(
                pos, f"no se pudo releer {campo_id} para verificarlo: {e}"))
            return
        if leido.strip().upper() != esperado.strip().upper():
            logger.warning(_msg_ampliacion_incompleta(
                pos, f"{campo_id} quedó en '{leido}' y se había escrito '{esperado}'"))
            return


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

    # Título (con PPU). KTEXT de la orden topa en 40 igual que el QMTXT del aviso,
    # así que se recorta con el mismo criterio: la base cede, el ' PPU' se preserva.
    try:
        _base, _suf = titulo_con_ppu, ""
        if titulo_con_ppu.upper().endswith(" PPU"):
            _base, _suf = titulo_con_ppu[:-4], " PPU"
        _escribir_titulo_con_sufijo(session, f"{KOPF}/txtCAUFVD-KTEXT", _base, _suf)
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

    if not numero_arme:
        # Sin número = SAP no grabó. El motivo está en la barra (ej. "Campo
        # clasificación (solapa emplazamiento) obligatorio.") — loguearlo es lo
        # que evita tener que reproducir el fallo a mano para diagnosticarlo.
        logger.error(f"IW36 no devolvió nº de ARME. Mensaje de SAP: '{barra}'")
        return ""

    # La barra de estado NO se limpia sola: si IW36 no llegó a abrir la pantalla
    # del ARME, lo que queda ahí es el mensaje de la orden ARRE recién creada, y
    # _extraer_numero_orden devuelve el nº de la MADRE como si fuera el de la hija.
    # Pasó el 03/09/2026 con S00964153/26: la fila 274 quedó con C=D=408369962 y
    # la corrida cerró con "3/3 avisos procesados correctamente" — un error
    # reportado como éxito, y con la col E en PROG el caso no vuelve a aparecer
    # como pendiente. Los otros tres flujos ya tenían esta guarda (sesión 12).
    if numero_arme == numero_orden:
        logger.error(
            f"IW36: el nº de ARME leído coincide con el de la orden "
            f"({numero_orden}) — IW36 probablemente no abrió la pantalla del ARME. "
            "Devuelvo string vacío para que el caller aborte sin tocar Drive."
        )
        return ""

    logger.info(f"IW36: ARME creado = {numero_arme}")
    return numero_arme
