"""
sap_extracciones.py — Arbolado Extracciones

Automatiza IW22 (modificar aviso + setear criticidad + disparar creación de
orden ARRE) o IW31 (crear ARRE sin aviso) + IW36 (crear ARME) usando SAP
Scripting API.

Clonado de corte-raiz/sap_client.py con los siguientes deltas (Guido 10/06/2026):

  1. En el camino IW22, ANTES de grabar el aviso, hay un paso nuevo de
     **Criticidad**: ir a la solapa Criticidad del aviso y setear el campo
     Riesgo con el valor de la col Q del Drive (bajo/medio/alto/extremo).
     SAP exige este campo obligatorio en avisos de extracciones — si no se
     setea, el grabar tira error y el flujo aborta.

  2. La pestaña Oper lleva **una sola fila** con la clave que viene en col AF
     del Drive (no las 2 cantidades + tipo de corte de corte-raíz).

  3. La Ampliación lleva las columnas **invertidas** vs corte-raíz:
     en extracciones DAP = col O y Altura = col P (en corte-raíz era al revés).

  4. El ARME lleva sufijo ' EXT' en el título (en corte-raíz no se agrega
     sufijo; en arbolado puntuales el sufijo es ' PPU').

Los IDs de la solapa Criticidad están en MODO PLACEHOLDER hasta calibrar contra
el primer aviso real con `_dump_criticidad.py`. La función _setear_criticidad
loguea un warning y devuelve False si los IDs no existen, lo que hace abortar
la fila sin dejar el aviso a medias.
"""

import time
import logging
import calendar
import re
from datetime import date

import win32com.client

from extracciones_drive import FilaExtracciones

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Tuning
# ---------------------------------------------------------------------------
PAUSA = 0.5
PAUSA_L = 1.2

# ---------------------------------------------------------------------------
# Valores fijos del flujo (docs/flujo-extracciones.md)
# ---------------------------------------------------------------------------
CLASE_ORDEN_ARRE   = "ARRE"
UBIC_TECNICA       = "B-VP"
GRUPO_PLAN_ARRE    = "AR1"
RESP_ARRE          = "C14-0001"
CLAVE_ACTIV_PM     = "MT1"
CLAVE_AMPLIACION   = "ARB-DG"
EMPLAZAMIENTO      = "0022"
AREA_EMPRESA       = "C14"

CLASE_ORDEN_ARME   = "ARME"
GRUPO_PLAN_ARME    = "ARC"
RESP_ARME          = "AR-MA-14"
SUFIJO_TITULO_ARME = " EXT"

# ---------------------------------------------------------------------------
# VKeys SAP
# ---------------------------------------------------------------------------
VKEY_ENTER   = 0
VKEY_BACK    = 3
VKEY_SAVE    = 11
VKEY_RELEASE = 8
VKEY_CANCEL  = 12   # F12 — cerrar un popup SIN confirmarlo

# ---------------------------------------------------------------------------
# IDs IW31 — pantalla de acceso
# ---------------------------------------------------------------------------
ID_AUART  = "wnd[0]/usr/ctxtAUFPAR-PM_AUFART"
ID_TPLNR  = "wnd[0]/usr/subOBJECT:SAPLCOIH:7100/ctxtCAUFVD-TPLNR"

# ---------------------------------------------------------------------------
# IDs IW22 — pantalla de acceso al aviso + detalle + creación de orden
# ---------------------------------------------------------------------------
ID_IW22_QMNUM        = "wnd[0]/usr/ctxtRIWO00-QMNUM"
ID_IW22_ESTADO       = "wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/txtRIWO00-ASTXT"
ID_IW22_BTN_STATUS   = "wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/btnANWENDERSTATUS"
ID_IW22_BTN_ORDEN    = "wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/btnXICON_ORDER"
ID_IW22_MENU_GRABAR  = "wnd[0]/mbar/menu[0]/menu[7]"

# Popup "Crear orden desde aviso" (wnd[1])
ID_POPUP_CO_AUART    = "wnd[1]/usr/ctxtRIWO00-AUART"
ID_POPUP_CO_GEWRK    = "wnd[1]/usr/ctxtRIWO00-GEWRK"

# Títulos con los que SAP abre ESE popup. El del camino feliz es 'Abrir orden';
# "Crear orden desde aviso" es el nombre del paso en la spec, no el caption de
# la ventana. Cualquier otro título significa que SAP interpuso otra cosa y los
# campos de arriba no existen ahí (fila 98, 04/09/2026; el mismo caso que el de
# corte de raíz del 01/09/2026, ..\docs\decisiones.md).
TITULOS_POPUP_CREAR_ORDEN = ("abrir orden", "crear orden")

# Popup "Fijar status de usuario" del aviso (wnd[1])
TBL_STATUS_AVISO     = "wnd[1]/usr/tblSAPLBSVATC_E"

# IDs Solapa Criticidad del aviso (IW22) — CALIBRADOS sesión 17 (11/06/2026)
# contra aviso S00647762/26 con `_dump_criticidad_v2.py`.
#
# El tabstrip del detalle de IW22 se llama TAB_GROUP_10 y la solapa Criticidad
# es TAB09. El campo Riesgo es un GuiComboBox QMEL-ZZRIESGO con los siguientes
# entries (key == value, texto literal con prefijo "Riesgo "):
#   'Riesgo Bajo' | 'Riesgo Medio' | 'Riesgo Alto' | 'Riesgo Extremo' | ' ' (vacío)
ID_CRITICIDAD_TAB = "wnd[0]/usr/tabsTAB_GROUP_10/tabp10\\TAB09"
ID_CRITICIDAD_CAMPO = (
    "wnd[0]/usr/tabsTAB_GROUP_10/tabp10\\TAB09"
    "/ssubSUB_GROUP_10:SAPLIQS0:7217/subSUBSCREEN_1:SAPLIQS0:7900"
    "/ssubUSER0001:SAPLXQQM:0104/cmbQMEL-ZZRIESGO"
)

# Mapeo criticidad normalizada → key del combo SAP (calibrado).
CRITICIDAD_CODIGO_SAP = {
    "bajo":    "Riesgo Bajo",
    "medio":   "Riesgo Medio",
    "alto":    "Riesgo Alto",
    "extremo": "Riesgo Extremo",
}

# ---------------------------------------------------------------------------
# IDs IW36 — pantalla de acceso (Crear Suborden)
# ---------------------------------------------------------------------------
ID_IW36_MAUFNR = "wnd[0]/usr/ctxtCAUFVD-MAUFNR"
ID_IW36_REFNR  = "wnd[0]/usr/ctxtRC62C-REFNR"

# ---------------------------------------------------------------------------
# IDs IW31/IW32 — Cabecera central (reusados del cliente de corte-raíz)
# ---------------------------------------------------------------------------
def _pref_kopf(nivel: int = 1100) -> str:
    return (f"wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:{nivel}"
            f"/subSUB_KOPF:SAPLCOIH:{1102 if nivel == 1100 else 1108}")

def _pref_tab(nivel: int = 1100) -> str:
    return (f"wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:{nivel}"
            f"/tabsTS_1100")

def _id_titulo(nivel: int = 1100) -> str:
    return f"{_pref_kopf(nivel)}/txtCAUFVD-KTEXT"

def _id_btn_status(nivel: int = 1100) -> str:
    return f"{_pref_kopf(nivel)}/btnBUTTON_STATUS"

_PREF_RESP = ("/tabpIHKZ/ssubSUB_AUFTRAG:SAPLCOIH:1120/subHEADER:SAPLCOIH:0154")
ID_INGPR = lambda: _pref_tab(1100) + _PREF_RESP + "/ctxtCAUFVD-INGPR"
ID_VAPLZ = lambda: _pref_tab(1100) + _PREF_RESP + "/ctxtCAUFVD-VAPLZ"
ID_ILART = lambda: _pref_tab(1100) + _PREF_RESP + "/ctxtCAUFVD-ILART"

_PREF_FECHAS = ("/tabpIHKZ/ssubSUB_AUFTRAG:SAPLCOIH:1120/subTERM:SAPLCOIH:7300")
ID_GSTRP = lambda: _pref_tab(1100) + _PREF_FECHAS + "/ctxtCAUFVD-GSTRP"
ID_GLTRP = lambda: _pref_tab(1100) + _PREF_FECHAS + "/ctxtCAUFVD-GLTRP"

def _tab(nivel: int, codigo: str) -> str:
    return f"{_pref_tab(nivel)}/tabp{codigo}"

# Tabla Oper (nivel 1107)
TBL_OPER = ("wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1107"
            "/tabsTS_1100/tabpVGUE/ssubSUB_AUFTRAG:SAPLCOVG:3010/tblSAPLCOVGTCTRL_3010")
COL_KTSCH = 5
COL_ARBEI = 10
COL_DAUNO = 13

PROBE_OPER = "wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1107"

BTN_AMPLIACION = ("wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1107"
                  "/tabsTS_1100/tabpVGUE/ssubSUB_AUFTRAG:SAPLCOVG:3010/btnBTN_VGD5")

_PREF_AMPL = ("wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1200"
              "/subSUB_AVO_TABSTRIP:SAPLCOIH:1205/tabsTS_1205/tabpVGD5"
              "/ssubSUB_AVO_DETAIL:SAPLCOIH:1250")
ID_AMPL_SLWID = f"{_PREF_AMPL}/ctxtAFVGD-SLWID"
ID_AMPL_ESPECIE = f"{_PREF_AMPL}/ctxtAFVGD-USR00"
ID_AMPL_DAP     = f"{_PREF_AMPL}/ctxtAFVGD-USR04"
ID_AMPL_ALTURA  = f"{_PREF_AMPL}/ctxtAFVGD-USR05"

MAX_AMPL_ESPECIE = 20
MAX_AMPL_DAP     = 18
MAX_AMPL_ALTURA  = 18

_PREF_EMPLAZ = ("/tabpILOA/ssubSUB_AUFTRAG:SAPLCOIH:1150/subILOA:SAPMILA0:7000")
ID_EMPLAZ_STORT = lambda: _pref_tab(1100) + _PREF_EMPLAZ + "/ctxtILOA-STORT"
ID_EMPLAZ_BEBER = lambda: _pref_tab(1100) + _PREF_EMPLAZ + "/ctxtILOA-BEBER"
ID_EMPLAZ_EQFNR = lambda: _pref_tab(1100) + _PREF_EMPLAZ + "/txtILOA-EQFNR"

STATUS_ORDEN_TABLA = ("wnd[0]/usr/tabsTABSTRIP_0300/tabpANWS"
                      "/ssubSUBSCREEN:SAPLBSVA:0302/tblSAPLBSVATC_E")


# Pestaña Objetos (lista de objetos de la orden) — calibrada 21/08/2026.
# Ahí se VINCULAN los avisos extra de una fila con 2 o 3 avisos: se pega el nº
# en la columna Aviso y SAP autocompleta ubicación técnica y descripción.
# Ver docs/ids-sap-calibrados.md. Igual que Oper., el nivel pasa a 1107 al
# activarse, así que se prueban los dos.
TBL_OBJETOS = ("wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1107"
               "/tabsTS_1100/tabpIOLU/ssubSUB_AUFTRAG:SAPLIWOL:0300"
               "/tblSAPLIWOLOBJK_120")
COL_OBJ_AVISO = 9      # ctxtRIWOL-IHNUM
COL_OBJ_UBIC  = 7      # ctxtRIWOL-TPLNR — lo completa SAP
COL_OBJ_DESC  = 10     # txtRIWOL-QMTXT  — lo completa SAP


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


# ---------------------------------------------------------------------------
# Helpers básicos (clonados sin cambios)
# ---------------------------------------------------------------------------
def get_session():
    sap = win32com.client.GetObject("SAPGUI")
    return sap.GetScriptingEngine.Children(0).Children(0)


def _pausa(seg: float = PAUSA) -> None:
    time.sleep(seg)


def _enter(session, veces: int = 1) -> None:
    for _ in range(veces):
        session.findById("wnd[0]").sendVKey(VKEY_ENTER)
        _pausa(PAUSA)


def _volver(session) -> None:
    session.findById("wnd[0]").sendVKey(VKEY_BACK)
    _pausa(PAUSA)


def _barra_estado(session) -> str:
    try:
        return session.findById("wnd[0]/sbar").Text
    except Exception:
        return ""


def _barra_es_error(session) -> bool:
    try:
        return session.findById("wnd[0]/sbar").MessageType in ("E", "A")
    except Exception:
        return False


def _tipo_barra(session) -> str:
    """Tipo del mensaje de la barra: '' | 'S' | 'I' | 'W' | 'E' | 'A'."""
    try:
        return (session.findById("wnd[0]/sbar").MessageType or "").upper()
    except Exception:
        return ""


# ---------------------------------------------------------------------------
# Motivo del fallo — tiene que viajar hasta el reporte
# ---------------------------------------------------------------------------
# Sin esto el motivo real de SAP se quedaba en el log y el historial, el PDF y
# la ALERTA decían "Creación ARRE falló" a secas: un texto que se clasifica como
# falla técnica y no llega al PDF de Guido, que es donde tiene que aparecer si
# la causa es un dato. Mismo mecanismo que ..\corte-raiz\sap_client.py.
_ultimo_error: str = ""


def _registrar_error(motivo: str) -> None:
    """Loguea el motivo del fallo y lo deja disponible para main_extracciones.

    El nº de fila NO va en el motivo guardado: `main_extracciones.py` ya le
    antepone `[fila N]` al componer el resumen, y ponerlo en los dos lados lo
    duplica.
    """
    global _ultimo_error
    _ultimo_error = motivo
    logger.error(motivo)


def ultimo_error() -> str:
    """Motivo del último fallo registrado ('' si no hubo)."""
    return _ultimo_error


def _quien(numero_aviso: str) -> str:
    """Prefijo que identifica el caso en un mensaje que si no saldria anonimo.

    Los dos puntos van PEGADOS al nº de aviso: es lo que hace que
    `..\_alertas\incidencias.py` identifique la incidencia en vez de dejarla
    "sin identificar", donde además de no decirle a Guido de qué caso habla,
    cada línea anónima cuenta como un caso distinto. Y 'Aviso' va en MAYÚSCULA
    por `RE_AVISO_INVALIDO` (ver `_neutralizar_aviso`).
    """
    return f"Aviso {numero_aviso}: " if numero_aviso else ""


def _neutralizar_aviso(texto: str) -> str:
    """
    Escribe 'Aviso' en mayúscula en un texto que redacta SAP.

    `..\\_alertas\\incidencias.py` lee `aviso ` en minúscula seguido de una
    palabra como "el campo Aviso trae texto en vez de un número"
    (`RE_AVISO_INVALIDO`): un popup que diga "el aviso tiene un status…" dejaría
    de alertar por Telegram y encima llegaría al PDF pidiéndole a Guido que
    corrija un dato que está perfecto. Vive en un helper, y no inline, para que
    las dos puertas de entrada no puedan divergir.
    """
    return re.sub(r"\baviso\b", "Aviso", texto)


def _texto_popup(session, wnd_id: str = "wnd[1]") -> str:
    """
    El CONTENIDO de un popup en una línea, no sólo su título: los textos de sus
    controles, sin repetir y acotados.

    Existe porque un popup inesperado se lleva la fila sin decir qué pedía. El
    04/09/2026 la fila 98 (aviso S01312752/13, HUMBOLDT 1420) murió con un
    'control could not be found by id' que no nombra la causa, y en el log no
    quedó ni el título de lo que SAP había abierto.
    """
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
    """El primer botón del popup cuyo texto contenga `fragmento`, o None.

    Por texto y no por ID a propósito: de un popup que no esperábamos tampoco
    conocemos los IDs, y este camino sólo corre cuando la fila ya va a abortar.
    """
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
    """
    Lo que hay detrás de 'Info detallada' en un popup de rechazo por status: es
    ahí donde SAP nombra el status que prohíbe la operación.

    El popup de primer nivel sólo dice QUÉ función rechazó, no POR QUÉ, y sin el
    por qué el caso no se puede mandar a corregir: diría qué pasó pero no qué hay
    que arreglar.

    Es un botón informativo y este camino sólo corre cuando la fila ya aborta,
    así que no puede grabar nada. Si no está o falla, se sigue sin él.
    """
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
    # El detalle puede abrir una ventana nueva o reemplazar el contenido de ésta.
    detalle = _texto_popup(session, "wnd[2]")
    if detalle:
        _cerrar_popup(session, "wnd[2]")
        return detalle
    ahora = _texto_popup(session, wnd_id)
    return ahora if ahora and ahora != antes else ""


def _cerrar_popup(session, wnd_id: str = "wnd[1]",
                  numero_aviso: str = "") -> None:
    """
    Cierra un popup inesperado con Cancelar (F12), NUNCA con 'Sí' ni Enter.

    `_manejar_popups` aprieta 'Sí' por defecto, que es lo correcto para los
    popups del flujo normal ('¿tomar datos del modelo?'). Sobre un aviso a medio
    cargar ese 'Sí' puede GRABAR y dejar basura en SAP.
    """
    try:
        session.findById(wnd_id).sendVKey(VKEY_CANCEL)
        _pausa(PAUSA)
    except Exception as e:
        # El nº de aviso va adelante y con los dos puntos pegados: sin él la
        # línea llega a ..\_alertas\incidencias.py como "sin identificar" y
        # cuenta como un caso más (el "5 caso/s tecnico/s" de dos casos reales,
        # 08/09/2026).
        quien = f"Aviso {numero_aviso}: " if numero_aviso else ""
        logger.warning(f"{quien}no se pudo cerrar el popup {wnd_id} con Cancelar: {e}")


def _confirmar_advertencias(session, max_intentos: int = 8) -> None:
    """
    Confirma con Enter los avisos que SAP deja en la barra hasta dejarla limpia.

    Se confirma CUALQUIER mensaje de tipo W, no una lista de textos conocidos.
    Por qué (04/08/2026): corte de raíz —que usa el MISMO centro de trabajo que
    este flujo (AR1 / C14-0001 / MT1)— se trabó con todas las filas de agosto
    porque el mes arrancó **sábado** y SAP sumó un aviso nuevo: 'Fecha
    01.08.2026 no es día laborable; día laborable anterior es el 31.07.2026'.
    No contenía ninguna de las palabras que se buscaban, así que no se
    confirmaba nunca y se turnaba con el de 'fecha en el pasado' → la pestaña
    Oper no abría jamás. Acá todavía no se vio sólo porque agosto no está
    planificado en la solapa EXTRACCIONES; en cuanto se cargue, fallaría igual.
    Guido confirmó el 04/08/2026 que la fecha de inicio sigue siendo el día 1
    del mes, así que el aviso se ignora en vez de mover la fecha.

    Los errores (E/A) NO se confirman a propósito: hay que resolverlos, no
    taparlos. Para eso está `_barra_es_error`.
    """
    for _ in range(max_intentos):
        if _tipo_barra(session) != "W":
            return
        logger.info(f"Confirmando aviso de SAP [W]: '{_barra_estado(session)}'")
        session.findById("wnd[0]").sendVKey(VKEY_ENTER)
        _pausa(PAUSA)
    logger.warning(
        f"La barra de estado sigue con avisos tras {max_intentos} Enter: "
        f"'{_barra_estado(session)}'")


def _manejar_popups(session, max_intentos: int = 5) -> None:
    for _ in range(max_intentos):
        try:
            wnd1 = session.findById("wnd[1]")
        except Exception:
            return
        titulo = (wnd1.Text or "").lower()
        try:
            if "tomar texto" in titulo:
                wnd1.findById("usr/btnSPOP-OPTION1").Press()
            elif "modificaciones" in titulo or "grabadas" in titulo:
                try:
                    wnd1.findById("usr/btnSPOP-OPTION1").Press()
                except Exception:
                    wnd1.findById("tbar[0]/btn[0]").Press()
            else:
                try:
                    wnd1.findById("usr/btnSPOP-OPTION1").Press()
                except Exception:
                    try:
                        wnd1.findById("tbar[0]/btn[0]").Press()
                    except Exception:
                        wnd1.sendVKey(VKEY_ENTER)
            _pausa(PAUSA)
        except Exception as e:
            logger.warning(f"Error manejando popup '{titulo}': {e}")
            return


def _diagnostico_pantalla(session) -> str:
    """Foto de texto de dónde está SAP: tx, programa, barra y popup (todo en try).

    Gemela de `sap_client._diagnostico_pantalla`: cada flujo tiene su motor. Existe
    porque el 02/11/2026 este flujo falló 0/3 con 'control could not be found by id'
    y no quedó dicho en qué pantalla estaba SAP.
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
    session.findById("wnd[0]/tbar[0]/okcd").Text = f"/n{tcode}"
    session.findById("wnd[0]").sendVKey(VKEY_ENTER)
    _pausa(PAUSA_L)
    _manejar_popups(session)


def _fechas_mes_actual() -> tuple[str, str]:
    hoy = date.today()
    primer = date(hoy.year, hoy.month, 1)
    ultimo_num = calendar.monthrange(hoy.year, hoy.month)[1]
    ultimo = date(hoy.year, hoy.month, ultimo_num)
    return primer.strftime("%d.%m.%Y"), ultimo.strftime("%d.%m.%Y")


def _mes_anio_actual() -> str:
    return date.today().strftime("%m/%Y")


def _extraer_numero_orden(texto: str) -> str:
    m = re.search(r"\b(\d{9,12})\b", texto)
    return m.group(1) if m else ""


# ---------------------------------------------------------------------------
# Pestañas (Oper, Emplaz) — clonados sin cambios
# ---------------------------------------------------------------------------
def _oper_disponible(session) -> bool:
    try:
        session.findById(PROBE_OPER)
        return True
    except Exception:
        return False


def _ir_a_oper(session) -> bool:
    if _oper_disponible(session):
        return True
    for path in (_tab(1100, "VGUE"), _tab(1107, "VGUE")):
        try:
            session.findById(path).Select()
            _pausa(PAUSA_L)
            break
        except Exception:
            continue
    for _ in range(15):
        _manejar_popups(session)
        _confirmar_advertencias(session)
        if _oper_disponible(session):
            return True
        for path in (_tab(1100, "VGUE"), _tab(1107, "VGUE")):
            try:
                session.findById(path).Select()
                _pausa(PAUSA)
                break
            except Exception:
                continue
        try:
            session.findById("wnd[0]").sendVKey(VKEY_ENTER)
        except Exception:
            pass
        _pausa(PAUSA)
    return False


def _ir_a_emplaz(session) -> bool:
    for _ in range(15):
        try:
            session.findById(ID_EMPLAZ_STORT())
            return True
        except Exception:
            pass
        for path in (_tab(1107, "ILOA"), _tab(1100, "ILOA")):
            try:
                session.findById(path).Select()
                _pausa(PAUSA_L)
                break
            except Exception:
                continue
        _manejar_popups(session)
        _confirmar_advertencias(session)
        try:
            session.findById(ID_EMPLAZ_STORT())
            return True
        except Exception:
            try:
                session.findById("wnd[0]").sendVKey(VKEY_ENTER)
            except Exception:
                pass
            _pausa(PAUSA)
    return False


# ---------------------------------------------------------------------------
# Status de orden / aviso (clonados sin cambios)
# ---------------------------------------------------------------------------
def _fijar_status_orden(session, codigo: str) -> bool:
    try:
        session.findById(_tab(1100, "IHKZ")).Select()
        _pausa(PAUSA)
        _manejar_popups(session)
        _confirmar_advertencias(session)
    except Exception:
        pass

    abierto = False
    for _ in range(3):
        for path in (_id_btn_status(1100), _id_btn_status(1107)):
            try:
                session.findById(path).Press()
                _pausa(PAUSA_L)
                _manejar_popups(session)
                break
            except Exception:
                continue
        try:
            session.findById(STATUS_ORDEN_TABLA)
            abierto = True
            break
        except Exception:
            _confirmar_advertencias(session)
            _manejar_popups(session)
            _pausa(PAUSA)
    if not abierto:
        logger.error(f"No se pudo abrir Modificar status para {codigo}")
        return False

    seleccionado = False
    try:
        tabla = session.findById(STATUS_ORDEN_TABLA)
        for row in range(tabla.RowCount):
            try:
                code = session.findById(
                    f"{STATUS_ORDEN_TABLA}/txtJEST_BUF_E-ETX04[1,{row}]"
                ).Text.strip().upper()
            except Exception:
                continue
            if code == codigo.upper():
                session.findById(
                    f"{STATUS_ORDEN_TABLA}/radJ_STMAINT-ANWS[0,{row}]"
                ).Select()
                seleccionado = True
                logger.info(f"Status orden: {codigo} (fila {row})")
                break
    except Exception as e:
        logger.error(f"Error en Modificar status: {e}")
        return False

    _enter(session)
    try:
        session.findById(STATUS_ORDEN_TABLA)
        _volver(session)
    except Exception:
        pass
    return seleccionado


def _fijar_status_aviso(session, codigo: str) -> bool:
    try:
        session.findById(ID_IW22_BTN_STATUS).Press()
        _pausa(PAUSA_L)
    except Exception as e:
        logger.error(f"No se pudo abrir popup de status del aviso: {e}")
        return False

    seleccionado = False
    try:
        tabla = session.findById(TBL_STATUS_AVISO)
        for row in range(tabla.RowCount):
            try:
                code = session.findById(
                    f"{TBL_STATUS_AVISO}/txtJEST_BUF_E-ETX04[2,{row}]"
                ).Text.strip().upper()
            except Exception:
                continue
            if code == codigo.upper():
                session.findById(
                    f"{TBL_STATUS_AVISO}/radJ_STMAINT-ANWS[0,{row}]"
                ).Select()
                seleccionado = True
                logger.info(f"Status aviso: {codigo} (fila {row})")
                break
    except Exception as e:
        logger.error(f"Error en popup de status del aviso: {e}")
        return False

    try:
        session.findById("wnd[1]").sendVKey(VKEY_ENTER)
    except Exception:
        pass
    _pausa(PAUSA)
    return seleccionado


# ---------------------------------------------------------------------------
# NUEVO: Setear Criticidad en IW22 (delta vs corte-raíz)
# ---------------------------------------------------------------------------
def _setear_criticidad(session, criticidad: str, numero_aviso: str = "") -> bool:
    """
    Setea el campo Riesgo de la solapa Criticidad del aviso (IW22) con el valor
    de col Q ya normalizado (bajo / medio / alto / extremo).

    Calibrado sesión 17 (11/06/2026) contra aviso S00647762/26:
      - Tab: tabsTAB_GROUP_10/tabp10\\TAB09 ('Criticidad')
      - Combo: cmbQMEL-ZZRIESGO con keys
        'Riesgo Bajo' / 'Riesgo Medio' / 'Riesgo Alto' / 'Riesgo Extremo'.
    """
    valor_key = CRITICIDAD_CODIGO_SAP.get(criticidad, "")
    if not valor_key:
        _registrar_error(f"{_quien(numero_aviso)}la criticidad '{criticidad}' no está "
                         f"mapeada a ninguna opción de SAP — revisar CRITICIDAD_CODIGO_SAP")
        return False

    # 1. Activar la solapa Criticidad
    try:
        session.findById(ID_CRITICIDAD_TAB).Select()
        _pausa(PAUSA_L)
    except Exception as e:
        _registrar_error(f"{_quien(numero_aviso)}no se pudo activar la solapa Criticidad: {e}")
        return False

    # 2. Leer valor actual del combo. Si ya coincide con valor_key, no
    # intentar reescribir: SAP marca el campo read-only una vez que el aviso
    # tiene criticidad seteada en VERI (`The property is readonly`).
    try:
        campo = session.findById(ID_CRITICIDAD_CAMPO)
    except Exception as e:
        _registrar_error(f"{_quien(numero_aviso)}no se encontró el combo de criticidad: {e}")
        return False

    try:
        actual_key = (campo.Key or "").strip()
    except Exception:
        actual_key = ""
    try:
        actual_text = (campo.Text or "").strip()
    except Exception:
        actual_text = ""

    # Comparación case-insensitive: SAP devuelve el valor display en MAYÚSCULAS
    # cuando el campo está read-only (ej. 'RIESGO BAJO' vs el key 'Riesgo Bajo').
    def _norm(v: str) -> str:
        return (v or "").strip().lower()
    if _norm(actual_key) == _norm(valor_key) or _norm(actual_text) == _norm(valor_key):
        logger.info(f"Criticidad ya seteada (idempotente): '{actual_key or actual_text}' == '{valor_key}'")
        return True

    # 3. Intentar setear. Si SAP responde 'property is readonly', es porque
    # el aviso ya está en un estado donde no permite tocar el campo y
    # la criticidad actual NO matchea — eso sí es un problema real.
    try:
        campo.Key = valor_key
        _pausa(PAUSA)
        logger.info(f"Criticidad seteada: {criticidad} -> key='{valor_key}'")
        return True
    except Exception as e:
        msg = str(e).lower()
        if "readonly" in msg:
            _registrar_error(
                f"{_quien(numero_aviso)}el combo Riesgo está en read-only y el valor "
                f"que tiene en SAP ('{actual_key or actual_text}') no coincide con la "
                f"criticidad del Drive ('{valor_key}'). Hay que decidir cuál vale y "
                f"destrabarlo en SAP."
            )
        else:
            _registrar_error(f"{_quien(numero_aviso)}no se pudo setear Riesgo='{valor_key}': {e}")
        return False


# ---------------------------------------------------------------------------
# Vinculación de avisos (Guido 21/08/2026)
# ---------------------------------------------------------------------------
def _ir_a_objetos(session) -> bool:
    """Activa la pestaña Objetos de la orden. Mismo patrón que _ir_a_oper."""
    for _ in range(15):
        try:
            session.findById(_celda_objetos("ctxtRIWOL-IHNUM", COL_OBJ_AVISO, 0))
            return True
        except Exception:
            pass
        for path in (_tab(1100, "IOLU"), _tab(1107, "IOLU")):
            try:
                session.findById(path).Select()
                _pausa(PAUSA_L)
                break
            except Exception:
                continue
        _manejar_popups(session)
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

    Guido 21/08/2026: los dos (o tres) avisos tienen que estar en VERI antes de
    vincularse. Al principal lo lleva `_entrar_orden_via_aviso`; éste hace lo
    mismo con los demás, pero SIN crear orden y SIN tocar la criticidad — el dato
    de col Q describe el árbol de esa fila y no se le puede atribuir a otro
    aviso. Si SAP la exige para grabar, el aviso no se vincula y el caso va al
    PDF de Guido (decisión 21/08/2026: no se inventa el dato).

    Devuelve "ok" / "skip" (ya tiene orden o está cerrado) / "error".
    """
    logger.info(f"IW22: preparando aviso secundario {numero_aviso} (llevar a VERI)")
    _ir_a_transaccion(session, "IW22")

    try:
        session.findById(ID_IW22_QMNUM).Text = numero_aviso
    except Exception as e:
        logger.error(f"No se encontró campo QMNUM en IW22 para {numero_aviso}: {e}")
        logger.error(f"[diag] IW22 no abrio en la pantalla inicial: {_diagnostico_pantalla(session)}")
        return "error"
    _enter(session, 1)
    _manejar_popups(session)
    _confirmar_advertencias(session)

    try:
        estado_actual = session.findById(ID_IW22_ESTADO).Text
    except Exception:
        estado_actual = ""
    logger.info(f"Estado del aviso secundario {numero_aviso} al abrir: '{estado_actual}'")

    # Misma guarda Q29 que el principal: si ya pasó de VERI, tiene orden propia o
    # está cerrado, y vincularlo a esta orden no corresponde.
    estado_norm = estado_actual.strip().upper()
    if estado_norm and not any(e in estado_norm for e in ("INIC", "PLAN", "VERI")):
        logger.warning(
            f"El aviso {numero_aviso} está en estado '{estado_actual}': ya tiene "
            f"orden propia o está cerrado/cancelado. No se vincula."
        )
        return "skip"

    if "VERI" in estado_actual.upper():
        # Ya estaba en VERI: nada que grabar, nos ahorramos el round-trip.
        logger.info(f"El aviso {numero_aviso} ya estaba en VERI — listo para vincular")
        return "ok"

    if "PLAN" not in estado_actual.upper():
        if not _fijar_status_aviso(session, "PLAN"):
            logger.error(f"No se pudo fijar PLAN en el aviso {numero_aviso}")
            return "error"
    if not _fijar_status_aviso(session, "VERI"):
        logger.error(f"No se pudo fijar VERI en el aviso {numero_aviso}")
        return "error"

    try:
        session.findById(ID_IW22_MENU_GRABAR).Select()
    except Exception:
        session.findById("wnd[0]").sendVKey(VKEY_SAVE)
    _pausa(PAUSA_L)
    _manejar_popups(session)

    if _barra_es_error(session):
        barra = _barra_estado(session)
        low = barra.lower()
        if "riesgo" in low or "criticidad" in low or "obligatorio" in low:
            logger.error(
                f"SAP no deja grabar el aviso {numero_aviso} en VERI: '{barra}'. "
                f"Le falta la criticidad cargada — no se vincula."
            )
            return "error"
        logger.error(f"SAP rechazó el grabar del aviso {numero_aviso}: '{barra}'")
        return "error"

    # Verificar releyendo: el OK del log no es evidencia (con la sesión degradada
    # las escrituras dejan de persistir en silencio).
    _enter(session, 1)
    _manejar_popups(session)
    _confirmar_advertencias(session)
    try:
        estado_post = session.findById(ID_IW22_ESTADO).Text
    except Exception:
        estado_post = ""
    if "VERI" not in estado_post.upper():
        logger.error(
            f"Releído el aviso {numero_aviso} después de grabar, quedó en "
            f"'{estado_post}' y no en VERI: la grabación no llegó a completarse "
            f"— no se vincula."
        )
        return "error"

    logger.info(f"El aviso {numero_aviso} quedó en VERI ('{estado_post}')")
    return "ok"


def _vincular_avisos(session, avisos: list) -> list:
    """
    Pega los avisos secundarios en la pestaña Objetos de la orden abierta.

    Devuelve los que efectivamente quedaron en la lista, releídos de SAP. Nunca
    pisa una fila ocupada: la orden creada desde un aviso ya trae el principal en
    la fila 0 (verificado en los tres flujos, 21/08/2026).
    """
    if not avisos:
        return []

    if not _ir_a_objetos(session):
        logger.error(
            f"No se pudo abrir la pestaña Objetos — quedan sin vincular: "
            f"{', '.join(avisos)}"
        )
        return []

    ya_presentes = _avisos_en_objetos(session)
    logger.info(f"  Objetos: la lista ya trae {ya_presentes or 'nada'}")

    try:
        max_filas = session.findById(TBL_OBJETOS).VisibleRowCount
    except Exception as e:
        logger.error(f"No se pudo leer la lista de objetos: {e}")
        return []

    for aviso in avisos:
        if aviso.upper() in ya_presentes:
            logger.info(f"  Objetos: {aviso} ya estaba vinculado — no se repite")
            continue
        destino = None
        for f in range(max_filas):
            if not _texto_celda(session, "ctxtRIWOL-IHNUM", COL_OBJ_AVISO, f):
                destino = f
                break
        if destino is None:
            logger.error(
                f"  Objetos: no hay fila libre en la lista para {aviso} — sin vincular"
            )
            continue
        try:
            session.findById(
                _celda_objetos("ctxtRIWOL-IHNUM", COL_OBJ_AVISO, destino)
            ).Text = aviso
            _pausa(0.2)
            _enter(session)
            _manejar_popups(session)
            _confirmar_advertencias(session)
        except Exception as e:
            logger.error(f"  Objetos: error pegando {aviso} en la fila {destino}: {e}")
            continue
        if _barra_es_error(session):
            logger.error(f"  Objetos: SAP rechazó {aviso}: '{_barra_estado(session)}'")
            continue
        ubic = _texto_celda(session, "ctxtRIWOL-TPLNR", COL_OBJ_UBIC, destino)
        desc = _texto_celda(session, "txtRIWOL-QMTXT", COL_OBJ_DESC, destino)
        logger.info(
            f"  Objetos: {aviso} pegado en la fila {destino} "
            f"(ubic='{ubic}' desc='{desc}')"
        )
        ya_presentes = _avisos_en_objetos(session)

    presentes_final = _avisos_en_objetos(session)
    vinculados = [a for a in avisos if a.upper() in presentes_final]
    faltan = [a for a in avisos if a not in vinculados]
    if faltan:
        logger.error(f"  Objetos: quedaron SIN vincular: {', '.join(faltan)}")
    return vinculados


# ---------------------------------------------------------------------------
# Entrada por IW22 (con paso de Criticidad antes de grabar)
# ---------------------------------------------------------------------------
def _entrar_orden_via_aviso(session, numero_aviso: str, criticidad: str) -> str:
    """
    Abre el aviso en IW22, avanza a VERI, **setea la Criticidad**, graba,
    reabre y dispara la creación de ARRE desde el aviso.

    Devuelve:
      "ok"    → SAP quedó parado en la pantalla de la nueva orden ARRE.
      "skip"  → el aviso ya tiene orden (o está cerrado/cancelado): la fila se
                saltea, NO es un error (Q29, Guido 11/6/2026).
      "error" → falló algún paso de SAP.
    """
    logger.info(f"IW22: abriendo aviso {numero_aviso} para crear ARRE (extracciones)")
    _ir_a_transaccion(session, "IW22")

    try:
        session.findById(ID_IW22_QMNUM).Text = numero_aviso
    except Exception as e:
        logger.error(f"No se encontró campo QMNUM en IW22: {e}")
        logger.error(f"[diag] IW22 no abrio en la pantalla inicial: {_diagnostico_pantalla(session)}")
        return "error"
    _enter(session, 1)
    _manejar_popups(session)
    _confirmar_advertencias(session)

    # Avanzar a VERI si hace falta
    try:
        estado_actual = session.findById(ID_IW22_ESTADO).Text
    except Exception:
        estado_actual = ""
    logger.info(f"Estado aviso al abrir: '{estado_actual}'")

    # Q29 (Guido 11/6/2026), misma guarda que corte de raíz: el flujo solo lleva
    # el aviso hasta VERI antes de crear la orden, así que INIC/PLAN/VERI son los
    # únicos estados donde todavía no hay orden. Cualquier estado más avanzado
    # (PROG/OPER/EJEC/TFIN…) o cerrado (CANC) significa que ya se le creó una
    # orden o que no corresponde tocarlo → se saltea limpio, sin marcarlo como
    # error (no dispara ALERTA ni rc=1). Caso real 30/07/2026: las filas 37 y 38
    # (avisos S00719483/26 y S00719475/26) están CANC en SAP pero INIC en el
    # Drive; el flujo las intentaba avanzar PLAN→VERI y moría en la criticidad,
    # fallando 2/2 todas las mañanas.
    estado_norm = estado_actual.strip().upper()
    ESTADOS_SIN_ORDEN = ("INIC", "PLAN", "VERI")
    if estado_norm and not any(e in estado_norm for e in ESTADOS_SIN_ORDEN):
        logger.warning(
            f"Aviso {numero_aviso} en estado '{estado_actual}' -> ya tiene orden "
            f"(o esta cerrado/cancelado). Se saltea la fila (Q29, Guido 11/6/2026)."
        )
        return "skip"

    if "VERI" not in estado_actual:
        if "PLAN" not in estado_actual:
            if not _fijar_status_aviso(session, "PLAN"):
                logger.error(f"No se pudo fijar PLAN en aviso {numero_aviso}")
                return "error"
        if not _fijar_status_aviso(session, "VERI"):
            logger.error(f"No se pudo fijar VERI en aviso {numero_aviso}")
            return "error"

    # NUEVO: setear Criticidad antes de grabar
    if not _setear_criticidad(session, criticidad, numero_aviso):
        # A INFO a propósito: `_setear_criticidad` ya registró el motivo real. Un
        # ERROR acá sería una SEGUNDA incidencia del mismo caso, y sin causa.
        logger.info(
            f"Aviso {numero_aviso}: se aborta antes del Grabar, "
            f"así que en SAP queda como estaba"
        )
        return "error"

    # Grabar el aviso vía menú
    try:
        session.findById(ID_IW22_MENU_GRABAR).Select()
    except Exception:
        session.findById("wnd[0]").sendVKey(VKEY_SAVE)
    _pausa(PAUSA_L)
    _manejar_popups(session)

    # Verificar que SAP haya CONFIRMADO el grabado. Si no lo confirma, el aviso
    # sigue como estaba y todo lo que viene después falla de forma opaca: al
    # presionar 'Crear orden' SAP contesta "Antes de crear la orden debe guardar
    # el Aviso" y, sin popup donde escribir, la fila moría con un `control could
    # not be found by id` (fila 98, 08/09/2026).
    #
    # Portado de ..\corte-raiz\sap_client.py, que lo resolvió el 05/08/2026 con
    # el aviso S00838158/26 ('El campo Riesgo de la solapa Criticidad es
    # obligatorio') y cuyo `[diag]` es lo único que dejó ver la secuencia entera.
    # Acá se miraba sólo `_barra_es_error` + tres palabras sueltas, y la barra no
    # se logueaba nunca: el rechazo del Grabar era invisible. Son gemelos y ya
    # divergieron una vez (..\CLAUDE.md).
    barra_grabado, tipo_grabado = _barra_estado(session), _tipo_barra(session)
    logger.info(f"IW22: tras grabar -> barra=[{tipo_grabado}] '{barra_grabado}'")
    if tipo_grabado in ("E", "A"):
        # Falta un dato que carga el área, no algo que el bot pueda resolver: se
        # corta acá con el texto de SAP para que el renglón diga qué corregir.
        _registrar_error(
            f"Aviso {numero_aviso}: SAP rechazó el grabado: "
            f"'{_neutralizar_aviso(barra_grabado)}'. Lo tiene que corregir el "
            f"área — el robot no puede crearle la orden."
        )
        return "error"
    if barra_grabado and not any(p in barra_grabado.lower()
                                 for p in ("grabad", "modificad")):
        logger.warning(
            f"Aviso {numero_aviso}: no confirmó el grabado en la barra. "
            f"SAP dice: [{tipo_grabado}] '{_neutralizar_aviso(barra_grabado)}'"
        )

    # Reabrir el detalle del aviso
    _enter(session, 1)
    _manejar_popups(session)
    _confirmar_advertencias(session)

    # Disparar creación de orden
    try:
        session.findById(ID_IW22_BTN_ORDEN).Press()
    except Exception as e:
        _registrar_error(
            f"Aviso {numero_aviso}: no se pudo presionar el icono Crear orden ({e})"
        )
        return "error"
    _pausa(PAUSA_L)

    # SAP puede interponer OTRO popup en vez del de crear orden. Sin esta guarda
    # se escribía a ciegas en los campos del popup esperado, que ahí no existen,
    # y la fila moría con un 'control could not be found by id' que no nombra la
    # causa. Caso real 04/09/2026, fila 98 (S01312752/13); el mismo que el de
    # corte de raíz del 01/09/2026, donde el popup decía 'Defecto en insp.status'.
    # Cortar con lo que dice SAP, no con la excepción de COM.
    try:
        titulo_popup = (session.findById("wnd[1]").Text or "").strip()
        hay_popup = True
    except Exception:
        titulo_popup = ""
        hay_popup = False

    # SAP puede rechazar la creación SIN abrir ningún popup: deja el motivo en la
    # barra y se queda en el aviso. La guarda de arriba sólo cubría "abrió OTRO
    # popup", así que este camino seguía de largo y escribía a ciegas en los
    # campos del popup que no existe — el mismo `control could not be found by
    # id` que no nombra la causa, con el agravante de que acá SAP la había dicho
    # en castellano y en la barra. Caso real 08/09/2026, fila 98 (S01312752/13):
    # 'Antes de crear la orden debe guardar el Aviso'.
    if not hay_popup:
        barra = _barra_estado(session)
        _registrar_error(
            f"Aviso {numero_aviso}: SAP no abrió el popup de crear orden"
            + (f". Dice: {_neutralizar_aviso(barra.strip())}" if barra.strip()
               else " y no dejó ningún mensaje en la barra")
        )
        return "error"

    if titulo_popup and not any(t in titulo_popup.lower()
                                for t in TITULOS_POPUP_CREAR_ORDEN):
        detalle = _texto_popup(session)
        # El popup de primer nivel dice qué función rechazó, no por qué. El por
        # qué —el status que la prohíbe— está detrás de 'Info detallada', y es lo
        # único con lo que alguien puede corregir el aviso.
        info = _detalle_popup(session)
        # Los dos puntos van PEGADOS al nº de aviso: es lo que hace que
        # ..\\_alertas\\incidencias.py identifique el caso por aviso y no lo deje
        # como "sin identificar", duplicando la línea buena.
        _registrar_error(
            f"Aviso {numero_aviso}: SAP no deja crear la orden y abre "
            f"'{titulo_popup}'. Dice: {detalle or '(popup sin texto legible)'}"
            + (f". Detalle: {info}" if info else "")
        )
        _cerrar_popup(session, numero_aviso=numero_aviso)
        return "error"

    # Popup "Crear orden": ARRE + C14-0001
    try:
        session.findById(ID_POPUP_CO_AUART).Text = CLASE_ORDEN_ARRE
        session.findById(ID_POPUP_CO_GEWRK).Text = RESP_ARRE
        _pausa(0.2)
        session.findById("wnd[1]").sendVKey(VKEY_ENTER)
    except Exception as e:
        barra = _barra_estado(session).strip()
        detalle = _texto_popup(session)
        # El `repr` del error COM ('(-2147352567, ... sapfront.HLP ...)') NO va
        # al motivo: ensucia el renglón del reporte y, como `sapfront` y
        # `control could not be found` están en `PATRONES_TECNICOS` de
        # ..\_alertas\incidencias.py, el token técnico le gana SIEMPRE a lo que
        # haya dicho SAP. Para depurar sirve igual desde el log (08/09/2026).
        logger.debug(f"Excepción COM al completar el popup de crear orden: {e}")
        motivo = f"Aviso {numero_aviso}: SAP no deja crear la orden"
        if barra:
            motivo += f". SAP dice: '{_neutralizar_aviso(barra)}'"
        if detalle:
            motivo += f". Popup: {detalle}"
        if not barra and not detalle:
            # Sin barra ni popup el motivo quedaría vacío: ahí sí se dice el tipo
            # de la excepción, que es lo único que queda, pero no su `repr`.
            motivo += f" ({type(e).__name__})"
        _registrar_error(motivo)
        _cerrar_popup(session, numero_aviso=numero_aviso)
        return "error"
    _pausa(PAUSA_L)
    try:
        session.findById("wnd[0]").sendVKey(VKEY_ENTER)
    except Exception:
        pass
    _pausa(PAUSA_L)
    _manejar_popups(session)
    _confirmar_advertencias(session)
    logger.info(f"IW22 -> orden ARRE abierta desde aviso {numero_aviso} (titulo heredado)")
    return "ok"


def verificar_vinculacion(session, numero_orden: str, avisos: list) -> list:
    """
    Reabre la orden GRABADA en IW33 y confirma qué avisos quedaron vinculados.

    El "OK" del log no es evidencia: con la sesión degradada ("Memoria escasa")
    las escrituras dejan de persistir en silencio, así que la lista de objetos se
    relee del servidor después del Grabar y antes de escribir al Drive.

    IW33 es *visualizar*: no toma el bloqueo de la orden, así que no puede dejarla
    en "Se está tratando" para la próxima corrida.
    """
    if not avisos or not numero_orden:
        return []
    logger.info(f"Verificando en IW33 la vinculación de la orden {numero_orden}")
    try:
        _ir_a_transaccion(session, "IW33")
        session.findById("wnd[0]/usr/ctxtCAUFVD-AUFNR").Text = numero_orden
        _enter(session, 1)
        _manejar_popups(session)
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
        # Salir siempre de la transacción, pase lo que pase.
        try:
            _ir_a_transaccion(session, "")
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


# ---------------------------------------------------------------------------
# Acciones principales
# ---------------------------------------------------------------------------
def crear_orden_arre(session, fila: FilaExtracciones, guardar: bool = True) -> str:
    """
    Crea la orden ARRE en SAP a partir de una FilaExtracciones.
    Camino IW22 si hay aviso, IW31 si no.
    Devuelve el número de ARRE (10 dígitos), "(saltada)" si el aviso ya tiene
    orden / está cerrado (Q29), o "" si falló.
    """
    # Se limpia por fila: si esta falla por un camino que no registra motivo,
    # main_extracciones tiene que caer en su texto genérico y no heredar el
    # motivo de la fila anterior.
    global _ultimo_error
    _ultimo_error = ""

    titulo_para_arme = ""

    # Avisos extra de la fila (Guido 21/08/2026): se llevan a VERI ANTES de
    # crear la orden, así sabemos con cuáles contamos antes de tocar nada. Los
    # que no lleguen a VERI no se vinculan y salen en el informe de Guido; la
    # orden se crea igual con los que sí (decisión 21/08/2026).
    crear_orden_arre._ultimos_no_vinculados = []      # type: ignore[attr-defined]
    crear_orden_arre._ultimos_vinculados = []         # type: ignore[attr-defined]
    a_vincular = []
    for secundario in getattr(fila, "avisos_secundarios", []):
        estado_sec = _preparar_aviso_secundario(session, secundario)
        if estado_sec == "ok":
            a_vincular.append(secundario)
        else:
            motivo = ("ya tiene orden propia o está cerrado en SAP"
                      if estado_sec == "skip"
                      else "no se pudo llevar a VERI (ver el detalle arriba)")
            crear_orden_arre._ultimos_no_vinculados.append(  # type: ignore[attr-defined]
                (secundario, motivo))
            logger.warning(
                f"[fila {fila.row_index}] El aviso {secundario} no se va a vincular: {motivo}"
            )

    if fila.aviso:
        logger.info(f"[fila {fila.row_index}] ARRE vía IW22 (aviso {fila.aviso})")
        estado_entrada = _entrar_orden_via_aviso(session, fila.aviso, fila.criticidad)
        if estado_entrada == "skip":
            return "(saltada)"
        if estado_entrada != "ok":
            return ""
        # Capturamos el título precargado del aviso para usarlo en el ARME.
        try:
            titulo_para_arme = session.findById(_id_titulo(1100)).Text or ""
        except Exception:
            titulo_para_arme = ""
    else:
        logger.info(f"[fila {fila.row_index}] ARRE vía IW31 (sin aviso): {fila.direccion}")
        _ir_a_transaccion(session, "IW31")
        session.findById(ID_AUART).Text = CLASE_ORDEN_ARRE
        session.findById(ID_TPLNR).Text = UBIC_TECNICA
        _enter(session)
        session.findById(_id_titulo(1100)).Text = fila.direccion
        titulo_para_arme = fila.direccion

    # Cabecera (común)
    session.findById(ID_INGPR()).Text = GRUPO_PLAN_ARRE
    session.findById(ID_VAPLZ()).Text = RESP_ARRE
    session.findById(ID_ILART()).Text = CLAVE_ACTIV_PM
    fi, ff = _fechas_mes_actual()
    session.findById(ID_GSTRP()).Text = fi
    session.findById(ID_GLTRP()).Text = ff
    _enter(session)
    _confirmar_advertencias(session)

    # Oper — una sola fila con la clave de col AF
    if not _ir_a_oper(session):
        logger.error("No se pudo abrir Oper — abortando fila")
        return ""

    try:
        session.findById(f"{TBL_OPER}/ctxtAFVGD-KTSCH[{COL_KTSCH},0]").Text = fila.clave_modelo
        _pausa(0.2)
        session.findById(f"{TBL_OPER}/txtAFVGD-DAUNO[{COL_DAUNO},0]").Text = "1"
        _pausa(0.2)
    except Exception as e:
        logger.error(f"Error escribiendo operación única ({fila.clave_modelo}): {e}")
        return ""
    _enter(session)
    _manejar_popups(session)
    _confirmar_advertencias(session)
    logger.info(f"  Oper: {fila.clave_modelo} (duración 1)")

    # Ampliación sobre la fila 0
    try:
        _manejar_popups(session)
        tabla = session.findById(TBL_OPER)
        tabla.GetAbsoluteRow(0).Selected = True
        _pausa(PAUSA)
        session.findById(BTN_AMPLIACION).Press()
        _pausa(PAUSA_L)
        _manejar_popups(session)
        session.findById(ID_AMPL_SLWID).Text = CLAVE_AMPLIACION
        _enter(session)
        _confirmar_advertencias(session)
        especie_t = (fila.especie or "")[:MAX_AMPL_ESPECIE]
        dap_t     = (fila.dap or "")[:MAX_AMPL_DAP]
        altura_t  = (fila.altura or "")[:MAX_AMPL_ALTURA]
        if especie_t != fila.especie:
            logger.warning(f"  Ampliacion: especie truncada: '{fila.especie}' -> '{especie_t}'")
        session.findById(ID_AMPL_ESPECIE).Text = especie_t
        session.findById(ID_AMPL_DAP).Text     = dap_t       # col O del Drive
        session.findById(ID_AMPL_ALTURA).Text  = altura_t    # col P del Drive
        _enter(session)
        _confirmar_advertencias(session)
        logger.info(f"  Ampliación: ARB-DG / esp='{especie_t}' / DAP={dap_t} / altura={altura_t}")
        _volver(session)
        _manejar_popups(session)
    except Exception as e:
        logger.error(f"Error en Ampliación: {e}")
        return ""

    # Emplazamiento
    if _ir_a_emplaz(session):
        try:
            session.findById(ID_EMPLAZ_STORT()).Text = EMPLAZAMIENTO
            session.findById(ID_EMPLAZ_BEBER()).Text = AREA_EMPRESA
            session.findById(ID_EMPLAZ_EQFNR()).Text = _mes_anio_actual()
            _enter(session)
            _confirmar_advertencias(session)
            logger.info(f"  Emplaz: {EMPLAZAMIENTO} / {AREA_EMPRESA} / {_mes_anio_actual()}")
        except Exception as e:
            logger.error(f"Error cargando Emplaz: {e}")
    else:
        logger.warning("No se pudo abrir Emplaz — sigo con valores por defecto")

    # Vinculación de los avisos extra en la pestaña Objetos, antes de los status
    # y del Grabar.
    if a_vincular:
        vinculados = _vincular_avisos(session, a_vincular)
        crear_orden_arre._ultimos_vinculados = vinculados  # type: ignore[attr-defined]
        for pendiente in [a for a in a_vincular if a not in vinculados]:
            crear_orden_arre._ultimos_no_vinculados.append(  # type: ignore[attr-defined]
                (pendiente, "SAP no lo aceptó en la lista de objetos de la orden"))

    # Status orden: INIC → VERI → PROG
    if not _fijar_status_orden(session, "VERI"):
        logger.error("No se pudo fijar status VERI — abortando")
        return ""
    if not _fijar_status_orden(session, "PROG"):
        logger.error("No se pudo fijar status PROG — abortando")
        return ""

    if not guardar:
        logger.info("guardar=False — NO se ejecuta Grabar.")
        return "(no-guardada)"

    try:
        session.findById("wnd[0]").sendVKey(VKEY_SAVE)
    except Exception:
        session.findById("wnd[0]/mbar/menu[0]/menu[7]").Select()
    _pausa(PAUSA_L)
    _manejar_popups(session)

    barra = _barra_estado(session)
    numero = _extraer_numero_orden(barra)
    if numero:
        logger.info(f"[fila {fila.row_index}] ARRE creada: {numero} (titulo='{titulo_para_arme}')")
        # Stash el título para que main pueda pasarlo a crear_arme
        crear_orden_arre._ultimo_titulo = titulo_para_arme  # type: ignore[attr-defined]
        if a_vincular:
            confirmados = verificar_vinculacion(session, numero, a_vincular)
            crear_orden_arre._ultimos_vinculados = confirmados  # type: ignore[attr-defined]
            for perdido in [a for a in a_vincular if a not in confirmados]:
                crear_orden_arre._ultimos_no_vinculados.append(  # type: ignore[attr-defined]
                    (perdido, "no quedó en la lista de objetos al releer la orden grabada"))
    else:
        logger.warning(f"[fila {fila.row_index}] No se pudo extraer nº ARRE: '{barra}'")
    return numero


def crear_arme(session, arre_num: str, titulo_base: str, guardar: bool = True) -> str:
    """
    Crea un ARME vinculado a una ARRE. Título = titulo_base + ' EXT'.
    """
    titulo_arme = (titulo_base or "").rstrip() + SUFIJO_TITULO_ARME
    logger.info(f"[ARRE {arre_num}] Creando ARME (título='{titulo_arme}')")
    _ir_a_transaccion(session, "IW36")

    session.findById(ID_AUART).Text = CLASE_ORDEN_ARME
    session.findById(ID_IW36_MAUFNR).Text = arre_num
    session.findById(ID_IW36_REFNR).Text = arre_num
    _enter(session)
    _pausa(PAUSA_L)
    _manejar_popups(session)
    _confirmar_advertencias(session)

    barra = _barra_estado(session)
    if "m" in barra.lower() and "xim" in barra.lower():
        logger.error(f"No se puede crear ARME: {barra}")
        return ""

    session.findById(_id_titulo(1100)).Text = titulo_arme
    session.findById(ID_INGPR()).Text = GRUPO_PLAN_ARME
    session.findById(ID_VAPLZ()).Text = RESP_ARME
    session.findById(ID_ILART()).Text = CLAVE_ACTIV_PM
    fi, ff = _fechas_mes_actual()
    session.findById(ID_GSTRP()).Text = fi
    session.findById(ID_GLTRP()).Text = ff
    _enter(session)
    _confirmar_advertencias(session)
    _manejar_popups(session)

    if not _fijar_status_orden(session, "EJEC"):
        logger.error("No se pudo fijar status EJEC en ARME")
        return ""

    if not guardar:
        logger.info("guardar=False — ARME armado pero NO liberado ni grabado")
        return "(no-guardada)"

    try:
        session.findById("wnd[0]/mbar/menu[0]/menu[9]/menu[1]").Select()
        _pausa(PAUSA_L)
        _manejar_popups(session)
    except Exception as e:
        logger.warning(f"Liberar via menú falló: {e}")

    try:
        session.findById("wnd[0]").sendVKey(VKEY_SAVE)
    except Exception:
        try:
            session.findById("wnd[0]/mbar/menu[0]/menu[7]").Select()
        except Exception as e:
            logger.error(f"No se pudo grabar ARME: {e}")
            return ""
    _pausa(PAUSA_L)
    _manejar_popups(session)

    barra = _barra_estado(session)
    numero = _extraer_numero_orden(barra)
    if numero and numero != arre_num:
        logger.info(f"[ARRE {arre_num}] ARME creado: {numero}")
    elif numero == arre_num:
        logger.warning(f"Barra devolvió el ARRE ({numero}); ARME real puede no haber sido parseado: '{barra}'")
    else:
        logger.warning(f"[ARRE {arre_num}] No se pudo extraer nº ARME: '{barra}'")
    return numero
