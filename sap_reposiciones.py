"""
=============================================================================
FLUJO REPOSICIONES — NO MEZCLAR CON PLANTACIONES NI ACEPTAR PLANTACIONES
=============================================================================

Automatización SAP del flujo "REPOSICIONES" (solapa PLANTACIONES del Drive,
columna Observaciones = "reposición realizada"). Son reposiciones ya ejecutadas
a campo que nunca se pasaron a SAP: se crea la orden y se la deja aceptada en la
misma pasada, para que se pueda liquidar.

Un solo camino, sin sub-casos: la orden no nace del aviso, así que IW31 siempre.

    IW31 (crear orden ARRE desde cero) → IW36 (crear ARME y aceptarlo)

Constantes SAP del flujo (videollamada con Guido, 10/08/2026):
  - Clase de orden:                    ARRE / ARME
  - Ubicación técnica (IW31):          B-VP
  - Título:                            la dirección (col B), sin sufijo
  - Puesto de trabajo responsable:     C14-0001
  - Clave actividad PM (Cl.actv.PM):   MT1   (ARRE y ARME)
  - Grupo planificador (INGPR):        ARR   <-- ARRE y ARME. Lo único que cambia
                                              respecto de los otros flujos
  - Responsable pto. trab. ARME:       AR-MA-14
  - Fechas:                            1º y último día del mes en curso
  - Operación:                         clave de la col 'Clave modelo', duración 1
  - Ampliación:                        ARB-DG → especie (col T) en USR00
  - Emplazamiento:                     0022 / área empresa C14 (precargado)
                                       + Campo clasif. = MM/AAAA del mes actual
  - Status orden ARRE:                 INIC → VERI → PROG
  - Status ARME:                       INIC → EJEC → TFIN → ACEP + liberar (menú)

El motor es una copia recortada de `sap_aceptar_plantaciones.py` (mismo Caso A +
mismo IW36 aceptado) y conserva todas sus defensas calibradas en producción: no
tocarlas sin leer `docs/flujo-aceptar-plantaciones.md` y `docs/ids-sap-calibrados.md`.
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
    _barra_estado,
    _confirmar_advertencias,
    _descartar_popup_cambios,
    _extraer_numero_orden,
    _fijar_status_orden,     # status de la ORDEN (pantalla completa)
    _manejar_popup_texto_estandar,
    _seleccionar_tab,
    _seleccionar_fila_oper,
    _tabla_oper_disponible,
    _abrir_ampliacion,       # Ampliación (btnBTN_VGD5)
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

from reposiciones_client import FilaReposicion, DURACION_OPER

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Constantes SAP — FLUJO REPOSICIONES
# ---------------------------------------------------------------------------

CLASE_ORDEN_ARRE        = "ARRE"
CLASE_ORDEN_ARME        = "ARME"
UBICACION_TECNICA       = "B-VP"      # IW31 — texto fijo
PUESTO_RESPONSABLE      = "C14-0001"
CL_ACTV_PM              = "MT1"       # Cl.actv.PM / ILART (ARRE y ARME)
RESPONSABLE_ARME        = "AR-MA-14"  # VAPLZ del ARME

# Guido 10/08/2026: "vamos a poner el título" = la dirección, sin sufijo. Los
# otros flujos sí agregan uno (" PLAN", " EXT"). Si Guido pide uno para poder
# distinguir el lote en SAP, va acá.
SUFIJO_TITULO           = ""

# Emplazamiento (pestaña Emplaz.). Guido 10/08/2026: "en emplazamiento va 0022,
# en área de empresa C14". NO vienen precargados por la ubicación técnica B-VP —
# se verificó en la carga de prueba del 10/08 (ARRE 408360519), donde los dos
# quedaron vacíos, mientras que la reposición de referencia cargada a mano
# (ARRE 408221445) los tiene en 0022 / C14. Hay que escribirlos.
EMPLAZAMIENTO           = "0022"
AREA_EMPRESA            = "C14"

# Secuencia de status del ARME (Guido: "de INIC se pasa a EJEC, de EJEC a TFIN,
# y de TFIN a mediciones aceptadas"). ACEP queda fuera de las filas visibles de
# la tabla de status, por eso se usa el setter con scroll.
STATUS_ARME_ACEPTAR     = ["EJEC", "TFIN", "ACEP"]


# ---------------------------------------------------------------------------
# Grupo planificador — CONFIRMADO 10/08/2026
#
# En la videollamada Guido alternó entre "se le va a poner ARR" y "el grupo
# planificador se va a poner igual a AR3" (suenan casi igual al dictado). Se lo
# repreguntó y confirmó: **ARR en las dos órdenes**, la ARRE y el ARME. Es lo
# único que cambia respecto de las otras cargas.
#
# Este es el campo más caro del flujo: si sale mal, las 177 órdenes del lote
# quedan con el grupo equivocado. No cambiarlo sin volver a preguntar.
# ---------------------------------------------------------------------------

GRUPO_PLAN_ARRE         = "ARR"       # confirmado por Guido 10/08/2026
GRUPO_PLAN_ARME         = "ARR"       # idem — NO es AR3 como en aceptar plantaciones

CONSTANTES_CONFIRMADAS  = True

_PENDIENTES = ""


def verificar_constantes_confirmadas() -> None:
    """
    Frena la corrida si hay constantes SAP sin confirmar con Guido. Se llama
    antes de tocar SAP; el `--dry-run` no pasa por acá.

    Hoy no hay pendientes. Si alguna vez se agrega un campo nuevo que Guido deje
    a medias, poner el flag en False y describirlo en `_PENDIENTES`: es preferible
    una corrida que no arranca a 177 órdenes mal cargadas.
    """
    if not CONSTANTES_CONFIRMADAS:
        raise RuntimeError(
            "REPOSICIONES: hay constantes SAP sin confirmar con Guido, no se "
            "carga nada. Pendiente -> " + _PENDIENTES + ". Cuando responda, "
            "actualizar sap_reposiciones.py y poner CONSTANTES_CONFIRMADAS = True."
        )


# IDs reusados (misma estructura SAPLCOIH para órdenes PM).
ID_AUFNR_LECTURA = (
    "wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1100"
    "/subSUB_KOPF:SAPLCOIH:1102/txtCAUFVD-AUFNR"
)

# Pantalla "Crear Orden: Acceso" (IW31)
ID_IW31_CLASE_ORDEN       = "wnd[0]/usr/ctxtAUFPAR-PM_AUFART"
ID_IW31_UBICACION_TEC     = "wnd[0]/usr/subOBJECT:SAPLCOIH:7100/ctxtCAUFVD-TPLNR"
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

# Pantalla de Ampliación (nivel 1200)
AMPLIACION_BASE = (
    "wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1200"
    "/subSUB_AVO_TABSTRIP:SAPLCOIH:1205/tabsTS_1205/tabpVGD5"
    "/ssubSUB_AVO_DETAIL:SAPLCOIH:1250"
)


# ---------------------------------------------------------------------------
# Helpers locales
# ---------------------------------------------------------------------------

def _fechas_mes_actual() -> tuple[str, str]:
    """1º y último día del mes en curso (Guido: 'del uno del ocho al treinta y uno del ocho')."""
    hoy = date.today()
    primer = date(hoy.year, hoy.month, 1)
    ultimo_num = calendar.monthrange(hoy.year, hoy.month)[1]
    ultimo = date(hoy.year, hoy.month, ultimo_num)
    return primer.strftime("%d.%m.%Y"), ultimo.strftime("%d.%m.%Y")


def _mes_anio_actual() -> str:
    return date.today().strftime("%m/%Y")


def _normalizar_titulo(texto: str) -> str:
    """Tabs → espacio + colapso de espacios."""
    if not texto:
        return ""
    return " ".join(texto.replace("\t", " ").split())


def _titulo_orden(direccion: str) -> str:
    return _normalizar_titulo(direccion) + SUFIJO_TITULO


def _buscar_control(session, nombre_id: str, raiz: str = "wnd[0]/usr"):
    """
    Busca un control por el último tramo de su Id (ej. 'ctxtCAUFVD-INGPR')
    recorriendo el árbol de la pantalla. Evita hardcodear el nivel de subpantalla
    (1100/1107), que cambia según la pestaña activa.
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


def _set_ktext(session, path: str, titulo: str) -> None:
    """
    Escribe un Texto breve (KTEXT) truncándolo al MaxLength del campo. KTEXT de la
    orden tiene tope 40: títulos más largos hacían fallar el .Text con "invalid
    argument", dejando la orden sin título y a SAP en "Cabecera central: complete
    campos obligatorios" (calibrado 24/06/2026 en el flujo gemelo).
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
    try:
        _set_ktext(session, f"{KOPF_BASE}/txtCAUFVD-KTEXT", titulo)
    except Exception as e:
        logger.warning(f"No se pudo escribir título de la orden: {e}")


def _completar_cabecera_orden(session, fecha_ini: str, fecha_fin: str) -> None:
    """Cl.actv.PM = MT1, Grupo plan (INGPR), Resp.pto.trab. = C14-0001, fechas."""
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
    """
    Activa la pestaña Oper. tolerando el warning de "fecha de inicio en el pasado".

    OJO: la pestaña se selecciona UNA sola vez y después se martilla Enter.
    Reseleccionarla re-dispara el warning y hace loop infinito (calibrado en
    puntuales, ver docs/ids-sap-calibrados.md).
    """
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


def _cargar_operacion(session, fila: FilaReposicion) -> bool:
    """
    Carga LA clave de la fila en la 1ª línea de Oper., con duración 1.
    A diferencia de aceptar plantaciones (que carga col V + col W), acá hay una
    sola clave por fila: AR-PEC1 / AR-PEC2 / AR-PEC3.
    """
    if not _tabla_oper_disponible(session):
        _ir_a_pestana_oper(session)

    clave = fila.clave.strip()
    if not clave:
        logger.warning(f"{fila.etiqueta()}: sin clave modelo — la orden quedaría sin operaciones")
        return False

    try:
        session.findById(f"{TABLA_OPER}/{COL_CLAVE.format(fila=0)}").Text = clave
        _pausa(0.2)
        session.findById(f"{TABLA_OPER}/{COL_DURACION.format(fila=0)}").Text = DURACION_OPER
        _pausa(0.2)
    except Exception as e:
        logger.warning(f"{fila.etiqueta()}: error escribiendo la operación (clave={clave}): {e}")
        return False

    session.findById("wnd[0]").sendVKey(VKEY_ENTER)
    _pausa(PAUSA_L)
    _manejar_popup_texto_estandar(session)
    logger.info(f"Oper.: clave={clave} duración={DURACION_OPER}")
    return True


def _completar_ampliacion_especie(session, especie: str) -> None:
    """Pantalla 'Datos de usuario' de la ampliación: clave ARB-DG + especie (USR00)."""
    try:
        # El Enter después de ARB-DG es lo que ACTIVA los campos de usuario
        # (USR00...). Sin él, escribir USR00 falla con "invalid argument".
        session.findById(f"{AMPLIACION_BASE}/ctxtAFVGD-SLWID").Text = CLAVE_AMPLIACION
        session.findById("wnd[0]").sendVKey(VKEY_ENTER)
        _pausa(PAUSA_L)
        campo = session.findById(f"{AMPLIACION_BASE}/ctxtAFVGD-USR00")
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
        logger.info(f"Ampliación: ARB-DG · especie (USR00) = '{valor}'")
    except Exception as e:
        logger.warning(f"Error completando Ampliación (especie): {e}")
        _dump_arbol_wnd(session, "wnd[0]", "_repo_ampliacion_fail_dump.txt")


def _cargar_ampliacion(session, especie: str) -> None:
    """Abre la Ampliación sobre la 1ª fila de Oper. y carga la especie."""
    if not especie.strip():
        logger.info("Sin especie — se omite la Ampliación")
        return
    _ir_a_pestana_oper(session)
    _seleccionar_fila_oper(session, 0)
    _abrir_ampliacion(session)
    _completar_ampliacion_especie(session, especie.strip())
    _volver(session)  # F3 desde Ampliación vuelve a la pestaña Oper.


def _completar_campos_emplazamiento(session, periodo: str) -> None:
    """
    Completa los tres campos de la pestaña Emplaz., cada uno SÓLO si está vacío
    (si la orden los heredó de su superior o de la ubicación técnica, se respeta
    lo que trajo):

      - Emplazamiento (ILOA-STORT)  = 0022
      - Área de empresa (ILOA-BEBER) = C14
      - Campo clasif. (ILOA-EQFNR)   = MM/AAAA

    Los tres los enumeró Guido. Los dos primeros NO vienen precargados por la
    ubicación técnica B-VP: en la carga de prueba del 10/08/2026 quedaron vacíos
    (ARRE 408360519) mientras que la orden que cargó Guido a mano en la demo
    (ARRE 408360014) los tiene en 0022 / C14. Era la única diferencia entre las
    dos órdenes, campo por campo.

    El campo clasif. además es obligatorio para grabar: si viene vacío, SAP
    rechaza el Grabar con "Campo clasificación (solapa emplazamiento)
    obligatorio." y deja la orden en pantalla sin número — que es lo que se leía
    como "ARME vacío / falso positivo IW36" (calibrado 27/07/2026).

    La pantalla queda en la pestaña Datos cab. (`tabpIHKZ`), que es donde el
    caller espera estar para tocar el status.
    """
    if not _seleccionar_tab(session, "tabpILOA"):
        logger.warning("No se pudo abrir pestaña Emplaz.")
        return
    _confirmar_advertencias(session)

    for nombre, cid, valor in (
        ("emplazamiento", "ctxtILOA-STORT", EMPLAZAMIENTO),
        ("área de empresa", "ctxtILOA-BEBER", AREA_EMPRESA),
        ("campo clasif.", "txtILOA-EQFNR", periodo),
    ):
        ctrl = _buscar_control(session, cid)
        if ctrl is None:
            logger.warning(f"Emplaz.: no se encontró el control de {nombre} ({cid})")
            continue
        try:
            actual = ctrl.Text.strip()
            if actual:
                logger.info(f"Emplaz.: {nombre} ya venía en '{actual}' — se respeta")
            else:
                ctrl.Text = valor
                _pausa(0.2)
                logger.info(f"Emplaz.: {nombre} estaba vacío -> '{valor}'")
        except Exception as e:
            logger.warning(f"Emplaz.: no se pudo revisar/escribir {nombre}: {e}")

    _seleccionar_tab(session, "tabpIHKZ")   # volver a Datos cab.


def _leer_numero_orden(session) -> str:
    """Lee el nº de orden (CAUFVD-AUFNR) — antes de guardar trae temporal '%...'."""
    return _leer_campo(session, ID_AUFNR_LECTURA).strip()


def _fijar_status_orden_scroll(session, codigo_status: str) -> bool:
    """
    Igual que `_fijar_status_orden` (sap_client) pero SCROLLEA la tabla de status
    para alcanzar códigos fuera de la ventana visible. Hace falta para `ACEP`
    ("Medición Aceptada", núm 80) en el ARME: aparece recién después de pasar a
    TFIN y queda debajo de CANC. Devuelve True si seleccionó el status.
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
        _dump_arbol_wnd(session, "wnd[0]", f"_repo_status_{codigo_status}_dump.txt")

    _enter(session, 1)
    try:
        session.findById(STATUS_ORDEN_TABLA)
        _volver(session)
    except Exception:
        pass
    return seleccionado


# ---------------------------------------------------------------------------
# IW31 — crear la orden ARRE
# ---------------------------------------------------------------------------

def crear_orden_iw31(fila: FilaReposicion) -> str:
    """Crea la orden ARRE en IW31 desde cero. Devuelve el nº de orden ('' si falló)."""
    session = _get_session()
    fecha_ini, fecha_fin = _fechas_mes_actual()
    periodo = _mes_anio_actual()
    titulo = _titulo_orden(fila.direccion)

    logger.info(f"REPOSICIONES IW31: creando ARRE para {fila.etiqueta()} ('{titulo}')")
    _reset_a_menu_principal(session)
    _ir_a_transaccion(session, "IW31")

    try:
        _escribir_campo(session, ID_IW31_CLASE_ORDEN, CLASE_ORDEN_ARRE)
    except Exception as e:
        logger.error(f"IW31: no se pudo escribir clase de orden: {e}")
        _dump_arbol_wnd(session, "wnd[0]", "_repo_iw31_acceso_dump.txt")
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
        _dump_arbol_wnd(session, "wnd[0]", "_repo_iw31_ubic_tec_dump.txt")
        raise RuntimeError("Ubicación técnica no escrita en IW31")

    _enter(session, 1)
    _pausa(PAUSA_L)
    _confirmar_advertencias(session)
    _descartar_popup_cambios(session)

    _escribir_titulo_orden(session, titulo)
    _completar_cabecera_orden(session, fecha_ini, fecha_fin)

    _ir_a_pestana_oper(session)
    _cargar_operacion(session, fila)
    _cargar_ampliacion(session, fila.especie)

    _completar_campos_emplazamiento(session, periodo)

    _seleccionar_tab(session, "tabpIHKZ")
    _fijar_status_orden(session, "VERI")
    _fijar_status_orden(session, "PROG")

    numero_orden = _leer_numero_orden(session)
    _guardar(session)
    if not numero_orden or numero_orden.startswith("%"):
        numero_orden = _extraer_numero_orden(_barra_estado(session))

    if not numero_orden:
        logger.error(
            f"REPOSICIONES IW31: la orden de {fila.etiqueta()} no devolvió número. "
            f"Mensaje de SAP: '{_barra_estado(session)}'"
        )
        return ""

    logger.info(f"REPOSICIONES IW31: orden ARRE creada = {numero_orden}")
    return numero_orden


# ---------------------------------------------------------------------------
# IW36 — crear el ARME y aceptarlo
# ---------------------------------------------------------------------------

def crear_arme_iw36_aceptado(numero_orden: str, titulo: str) -> str:
    """
    Crea el ARME colgado de `numero_orden` y lo deja aceptado:
      - Cl.actv.PM (ILART)       = MT1
      - Grupo plan (INGPR)       = GRUPO_PLAN_ARME
      - Resp. pto. trab. (VAPLZ) = AR-MA-14
      - Status: INIC → EJEC → TFIN → ACEP → liberar (menú Orden > Liberar) → grabar

    Devuelve el nº de ARME, validando que no coincida con el nº de la orden madre
    (falso positivo clásico de cuando IW36 no llegó a abrir la pantalla).
    """
    session = _get_session()
    logger.info(f"REPOSICIONES IW36: creando ARME para la orden {numero_orden}")

    _reset_a_menu_principal(session)
    _ir_a_transaccion(session, "IW36")

    try:
        session.findById("wnd[0]/usr/ctxtAUFPAR-PM_AUFART").Text = CLASE_ORDEN_ARME
        _pausa(0.2)
        session.findById("wnd[0]/usr/ctxtCAUFVD-MAUFNR").Text = numero_orden
        _pausa(0.2)
        # Orden de referencia = la misma ARRE: es lo que hace que el ARME herede
        # la ampliación y el campo clasif. de la madre.
        try:
            session.findById("wnd[0]/usr/ctxtRC62C-REFNR").Text = numero_orden
            _pausa(0.2)
        except Exception:
            pass
    except Exception as e:
        logger.error(f"IW36 acceso: error escribiendo campos: {e}")
        _dump_arbol_wnd(session, "wnd[0]", "_repo_iw36_acceso_dump.txt")
        raise

    _enter(session, 1)
    _pausa(PAUSA_L)
    _manejar_popup_texto_estandar(session)

    HEADER = HEADER_BASE + "/subHEADER:SAPLCOIH:0154"

    titulo_limpio = _normalizar_titulo(titulo)
    try:
        _set_ktext(session, f"{KOPF_BASE}/txtCAUFVD-KTEXT", titulo_limpio)
    except Exception as e:
        logger.warning(f"No se pudo escribir título del ARME: {e}")

    for etiqueta, cid, valor in (
        ("Cl.actv.PM", "ctxtCAUFVD-ILART", CL_ACTV_PM),
        ("Grupo plan", "ctxtCAUFVD-INGPR", GRUPO_PLAN_ARME),
        ("Responsable", "ctxtCAUFVD-VAPLZ", RESPONSABLE_ARME),
    ):
        try:
            session.findById(f"{HEADER}/{cid}").Text = valor
            _pausa(0.2)
        except Exception as e:
            logger.warning(f"No se pudo escribir {etiqueta} del ARME: {e}")

    _enter(session, 1)
    _confirmar_advertencias(session)
    _manejar_popup_texto_estandar(session)

    _completar_campos_emplazamiento(session, _mes_anio_actual())

    _fijar_status_orden_scroll(session, "INIC")
    for codigo in STATUS_ARME_ACEPTAR:
        _fijar_status_orden_scroll(session, codigo)

    # Liberar: F8 da "virtual key not enabled" → va por el menú Orden > Liberar.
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
        # clasificación (solapa emplazamiento) obligatorio.").
        logger.error(f"IW36 no devolvió nº de ARME. Mensaje de SAP: '{barra}'")
        return ""

    if numero_arme == numero_orden:
        logger.error(
            f"REPOSICIONES IW36: el nº de ARME leído coincide con el de la orden "
            f"({numero_orden}) — IW36 probablemente no abrió la pantalla del ARME. "
            "Devuelvo string vacío para que el caller aborte sin tocar Drive."
        )
        return ""

    logger.info(f"REPOSICIONES IW36: ARME creado y aceptado = {numero_arme}")
    return numero_arme


def verificar_arme_aceptado(numero_arme: str) -> bool:
    """
    Reabre el ARME en IW33 (visualizar) y confirma que el status quedó en ACEP.

    El "OK" del log no es evidencia: con la sesión SAP degradada las escrituras
    dejan de persistir en silencio. Sin esta relectura, un ACEP que no commitea
    deja el Drive marcado REOK con SAP sin aceptar.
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


# ---------------------------------------------------------------------------
# Punto de entrada por fila — el orquestador llama a esto
# ---------------------------------------------------------------------------

def procesar_fila(fila: FilaReposicion, on_arre_creada=None) -> tuple[str, str]:
    """
    Carga una reposición: IW31 (ARRE) → IW36 (ARME aceptado) → verificación.
    Devuelve (numero_orden, numero_arme); strings vacíos si algo falló.

    `on_arre_creada(numero_orden)` se invoca APENAS SAP devuelve el nº de la
    orden madre, antes de intentar el IW36. Es lo que deja constancia de que esa
    dirección ya tiene orden aunque todo lo que viene después falle: sin eso, la
    corrida siguiente la vuelve a cargar y duplica la orden.

    El ARME sólo se da por bueno si la relectura en IW33 lo confirma en ACEP:
    si no verifica, se devuelve '' y el orquestador NO toca el Drive.
    """
    verificar_constantes_confirmadas()

    numero_orden = crear_orden_iw31(fila)
    if not numero_orden:
        return "", ""

    if on_arre_creada is not None:
        on_arre_creada(numero_orden)

    numero_arme = crear_arme_iw36_aceptado(numero_orden, _titulo_orden(fila.direccion))
    if not numero_arme:
        return numero_orden, ""

    if not verificar_arme_aceptado(numero_arme):
        logger.error(
            f"{fila.etiqueta()}: el ARME {numero_arme} (orden {numero_orden}) NO "
            f"quedó en ACEP al releerlo en IW33 — no se anota en el Drive."
        )
        return numero_orden, ""

    return numero_orden, numero_arme
