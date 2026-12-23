"""
=============================================================================
FLUJO PODA LINEAL — NO MEZCLAR CON PUNTUALES NI CON PUNTUALES SIN AVISO
=============================================================================

Motor SAP del flujo. Crea la orden SIN aviso y la deja aceptada. Guido
(11/12/2026): "se va a hacer de la misma manera que el de corte de raíz cuando
no tiene aviso; lo único que cambia es el grupo planificador y esas cosas".
Paso a paso en `docs/transcripcion-videollamada-guido.md` ("Poda lineal") y
contrastado con las órdenes manuales 408404550 / 408386191 en IW33 (13/12/2026).

  1. IW31 — ARRE: clase ARRE · ubicación técnica B-VP
       título = calle + cuadra de 100 en 100 + " - PODA LINEAL"
       Cl.actv.PM V26 · grupo plan AR1 · responsable C14-0001 · fechas del mes
     Oper: todas las claves de poda (col AE) en orden de fila, después todas las
       de retiro (col AF). Duración 1. En las de poda, Destinatario = chapa de la
       fila (col C) — "la altura" de la dirección, NO la del árbol.
     Ampliación: no se carga (`CARGAR_AMPLIACION`, Alexis 23/12/2026).
     Emplaz.: 0022 · C14 · campo clasif. = mes de liquidación.
     Status VERI -> PROG (SAP la pasa sola a TFIN al aceptar el ARME: visto en
     408397018, que el robot dejó en PROG el 24/11 y hoy está en TFIN).
  2. IW36 — ARME: grupo plan AR3 · responsable AR-MA-14 · V26 ·
     INIC -> EJEC -> TFIN -> ACEP · liberar · grabar.
     En la CARGA de órdenes (`main_carga_poda_lineal.py`, Alexis 22/12/2026) el
     ARME queda sin aceptar: grupo plan ARC · INIC -> EJEC · liberar · grabar.
  3. Verificar releyendo en IW33 las dos órdenes, con TODAS las operaciones.

Una cuadra puede tener 20+ árboles (40+ operaciones) y la tabla Oper muestra 22
filas: se escribe y se relee con scroll (`VerticalScrollbar.Position`). Cualquier
operación que no se pueda escribir CORTA la orden: una orden con posiciones de
menos se liquida igual, y nadie lo ve.
"""

from __future__ import annotations

import logging
import unicodedata

from poda_lineal_client import OrdenPoda
from sap_client import (
    _get_session, _ir_a_transaccion, _reset_a_menu_principal, _enter, _guardar,
    _pausa, _escribir_campo, _leer_campo, _barra_estado, _tipo_barra,
    _confirmar_advertencias, _descartar_popup_cambios, _extraer_numero_orden,
    _fijar_status_orden, _manejar_popup_texto_estandar, _seleccionar_tab,
    _escribir_titulo_con_sufijo, _ir_a_pestana_oper, _presionar_boton,
    _dump_arbol_wnd, TABLA_OPER, BTN_AMPLIACION, AMPLIACION_BASE,
    PAUSA, PAUSA_L, VKEY_ENTER,
)
from sap_aceptar_plantaciones import (
    _fijar_status_orden_scroll, _asegurar_emplazamiento, _buscar_control,
    _leer_status_usuario,
    ID_IW31_CLASE_ORDEN, ID_IW31_UBICACION_TEC, ID_IW31_UBICACION_TEC_ALT,
    HEADER_BASE, KOPF_BASE, ID_AUFNR_LECTURA,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Valores de negocio (Guido, 11/12/2026, y órdenes manuales leídas el 13/12/2026)
# ---------------------------------------------------------------------------
CLASE_ORDEN_ARRE = "ARRE"
CLASE_ORDEN_ARME = "ARME"
UBICACION_TECNICA = "B-VP"
SUFIJO_TITULO = " - PODA LINEAL"
GRUPO_PLAN_ARRE = "AR1"
PUESTO_RESPONSABLE = "C14-0001"
GRUPO_PLAN_ARME = "AR3"
GRUPO_PLAN_ARME_CARGA = "ARC"          # "Contratistas DGARB" (carga, 22/12/2026)
RESPONSABLE_ARME = "AR-MA-14"
STATUS_ARRE = ["VERI", "PROG"]
STATUS_ARME = ["EJEC", "TFIN", "ACEP"]
STATUS_ARME_CARGA = ["EJEC"]
CLAVE_AMPLIACION = "ARB-DG"
# La Ampliación NO se carga en poda lineal (Alexis, 23/12/2026: "eso no hay que
# cargarlo en poda lineal"; ninguna orden manual la tiene). La mecánica queda
# calibrada por si la vuelven a pedir.
CARGAR_AMPLIACION = False

# Cl.actv.PM por año y mes ("PODA VERDE 2026"; en las transcripciones "B-26",
# "Bering 16"). Alexis, 22/12/2026: "en enero, febrero, marzo, abril va a ser V27
# … y si hacemos en invierno, P27". Desde qué mes: "avisamos, porque depende de la
# época, no tengo fechas exactas" (23/12/2026). Un mes que no está acá FRENA: no se
# adivina el código; se agrega cuando avisen.
CL_ACTV_PM_POR_MES = {(2026, m): "V26" for m in range(1, 13)}
CL_ACTV_PM_POR_MES.update({(2027, m): "V27" for m in (1, 2, 3, 4)})

EMPLAZAMIENTO = "0022"        # ILOA-STORT
AREA_EMPRESA = "C14"          # ILOA-BEBER
CAMPOS_EMPLAZ = (("emplazamiento", "ctxtILOA-STORT", EMPLAZAMIENTO),
                 ("área de empresa", "ctxtILOA-BEBER", AREA_EMPRESA))

# Columnas de la tabla Oper que se usan, por TÍTULO (normalizado). El índice se
# resuelve en cada orden: el layout de la tabla lo puede cambiar el usuario.
COL_TITULO_CLAVE = "clv.mod"
COL_TITULO_DURACION = "dur."
COL_TITULO_DESTINATARIO = "destinatario"

# Detalle de operación (Ampliación): header con la clave de la operación abierta
# y botones de navegación (calibrados en Rubro B, cargar_caso.vbs 29/06/2026).
KOPF_KTSCH_DETALLE = ("wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1200"
                      "/subSUB_AVO_KOPF:SAPLCOIH:1201/ctxtAFVGD-KTSCH")
BTN_PRIMERA_OPERACION = "wnd[0]/tbar[1]/btn[38]"
BTN_OPERACION_SIGUIENTE = "wnd[0]/tbar[1]/btn[40]"
BTN_VOLVER_A_OPERACIONES = "wnd[0]/tbar[1]/btn[17]"   # NO F3: descarta el detalle


class OrdenNoCreada(Exception):
    """Falló ANTES de grabar (o SAP rechazó el Grabar): no hay orden que recordar."""


class OrdenIncierta(Exception):
    """Se cortó grabando o grabó sin devolver número: la ARRE PUEDE existir."""


def cl_actv_pm(periodo: str) -> str:
    """Cl.actv.PM del período 'MM/AAAA'. Levanta si ese mes no está."""
    mes, anio = (int(x) for x in periodo.split("/"))
    if (anio, mes) not in CL_ACTV_PM_POR_MES:
        raise OrdenNoCreada(
            f"no hay Cl.actv.PM de poda lineal para {periodo} (2026 = V26; enero a abril "
            f"2027 = V27; en invierno P27, Alexis avisa desde cuándo) — preguntarle a "
            f"Alexis y agregarlo en CL_ACTV_PM_POR_MES")
    return CL_ACTV_PM_POR_MES[(anio, mes)]


def _texto_sap(session) -> str:
    return f"[{_tipo_barra(session)}] '{_barra_estado(session)}'"


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    return "".join(c for c in s if not unicodedata.combining(c)).strip().lower()


# ---------------------------------------------------------------------------
# Tabla Oper con scroll
# ---------------------------------------------------------------------------

def _tabla(session):
    return session.findById(TABLA_OPER)


def columnas_oper(tabla) -> dict[str, int]:
    """Índices de las columnas clave / duración / destinatario, por título."""
    titulos = {}
    for i in range(tabla.Columns.Count):
        try:
            titulos.setdefault(_norm(tabla.Columns.ElementAt(i).Title), i)
        except Exception:
            continue
    faltan = [t for t in (COL_TITULO_CLAVE, COL_TITULO_DURACION, COL_TITULO_DESTINATARIO)
              if t not in titulos]
    if faltan:
        raise RuntimeError(f"tabla Oper: no encuentro las columnas {faltan} "
                           f"(hay: {sorted(titulos)[:15]}...)")
    return {"clave": titulos[COL_TITULO_CLAVE], "duracion": titulos[COL_TITULO_DURACION],
            "destinatario": titulos[COL_TITULO_DESTINATARIO]}


def _llevar_a_la_vista(session, fila_abs: int):
    """Scrollea la tabla para que `fila_abs` quede visible. Devuelve (tabla, fila_relativa)."""
    t = _tabla(session)
    base, vis = t.VerticalScrollbar.Position, t.VisibleRowCount
    if base <= fila_abs < base + vis:
        return t, fila_abs - base
    t.VerticalScrollbar.Position = fila_abs
    _pausa(PAUSA)
    t = _tabla(session)
    base = t.VerticalScrollbar.Position
    if not (base <= fila_abs < base + t.VisibleRowCount):
        raise RuntimeError(f"tabla Oper: no pude llevar la fila {fila_abs} a la vista "
                           f"(scroll quedó en {base}, máximo {t.VerticalScrollbar.Maximum})")
    return t, fila_abs - base


def _validar_operaciones(session, n_popups: int) -> None:
    """Enter + popups 'Tomar texto estándar' + advertencias; corta con E/A en la barra."""
    session.findById("wnd[0]").sendVKey(VKEY_ENTER)
    _pausa(PAUSA_L)
    _manejar_popup_texto_estandar(session, max_popups=n_popups)
    _confirmar_advertencias(session)
    if _tipo_barra(session) in ("E", "A"):
        raise RuntimeError(f"SAP rechazó las operaciones: {_texto_sap(session)}")


def escribir_operaciones(session, ops: list[tuple[str, str]]) -> None:
    """Escribe (clave, destinatario) en las filas 0..n-1 de Oper, duración 1.

    De a una ventana visible: se escribe lo que se ve, Enter para que SAP valide
    y agregue filas, scroll, y se sigue. Lo que no se pueda escribir levanta.
    """
    if not ops:
        raise RuntimeError("la orden no tiene operaciones")
    _ir_a_pestana_oper(session)
    cols = columnas_oper(_tabla(session))
    i = 0
    while i < len(ops):
        t, rel = _llevar_a_la_vista(session, i)
        vis = t.VisibleRowCount
        tanda = 0
        while i < len(ops) and rel < vis:
            clave, destinatario = ops[i]
            try:
                t.GetCell(rel, cols["clave"]).Text = clave
                t.GetCell(rel, cols["duracion"]).Text = "1"
                if destinatario:
                    t.GetCell(rel, cols["destinatario"]).Text = destinatario
            except Exception as e:
                raise RuntimeError(f"tabla Oper: no se pudo escribir la operación {i + 1} "
                                   f"({clave}): {e}") from e
            _pausa(0.15)
            i += 1
            rel += 1
            tanda += 1
        _validar_operaciones(session, n_popups=tanda + 2)
    logger.info(f"Oper: {len(ops)} operaciones escritas")


class LecturaIncompleta(RuntimeError):
    """La tabla Oper no se pudo recorrer entera: lo leído NO sirve para comparar."""


def _cerrar_fichas_de_operacion(session, maximo: int = 200) -> int:
    """Cierra, sin grabar, las ventanas que SAP abre al scrollear un ARME aceptado.

    En IW33, al pasar cada operación externa sin grupo de artículos, SAP abre la
    ficha de la operación ('... Operación tratamiento externo') y encima un 'Error'
    ("entre el grupo de artículos"). Mientras estén abiertas la tabla no se mueve
    (18/12/2026, ARME 408409467: 44 ventanas por scroll). Sólo en IW33, que no
    modifica nada, y sólo esas dos: cualquier otra ventana se deja como está.
    """
    cerradas = 0
    try:
        if session.Info.Transaction != "IW33":
            return 0
        while session.Children.Count > 1 and cerradas < maximo:
            w = session.findById(f"wnd[{session.Children.Count - 1}]")
            if w.Text.strip() == "Error":
                w.sendVKey(0)
            elif "Operación tratamiento e" in w.Text:
                w.sendVKey(12)
            else:
                break
            cerradas += 1
            _pausa(0.2)
    except Exception as e:
        logger.warning(f"Oper: no pude cerrar las ventanas de la operación externa: {e}")
    return cerradas


def _avanzar_scroll(session, destino: int, intentos: int = 3) -> bool:
    """Scrollea a `destino` y confirma que la tabla se movió. False si no se movió."""
    antes = _tabla(session).VerticalScrollbar.Position
    for _ in range(intentos):
        _tabla(session).VerticalScrollbar.Position = destino
        for _ in range(4):
            _pausa(PAUSA)
            _cerrar_fichas_de_operacion(session)
            if _tabla(session).VerticalScrollbar.Position > antes:
                return True
    return False


def leer_operaciones(session) -> list[tuple[str, str]]:
    """[(clave, destinatario)] de TODA la tabla Oper, con scroll. Para verificar.

    Si la tabla no scrollea levanta `LecturaIncompleta`: devolver sólo la primera
    ventana hace creer que a la orden le faltan operaciones (18/12/2026, ARME
    408409467: 22 leídas de 56).
    """
    _ir_a_pestana_oper(session)
    t = _tabla(session)
    cols = columnas_oper(t)
    filas: dict[int, tuple[str, str]] = {}
    t.VerticalScrollbar.Position = 0
    _pausa(PAUSA)
    for _ in range(50):                       # tope: 50 ventanas de 22 filas
        t = _tabla(session)
        base, vis = t.VerticalScrollbar.Position, t.VisibleRowCount
        for r in range(vis):
            try:
                clave = t.GetCell(r, cols["clave"]).Text.strip()
                dest = t.GetCell(r, cols["destinatario"]).Text.strip()
            except Exception:
                continue
            if clave and not clave.startswith("_"):
                filas[base + r] = (clave.upper(), dest)
        maximo = t.VerticalScrollbar.Maximum
        if base >= maximo:
            break
        if not _avanzar_scroll(session, min(base + vis, maximo)):
            raise LecturaIncompleta(
                f"la tabla Oper no scrollea: quedó en la fila {base} de {maximo}, "
                f"{len(filas)} operaciones leídas. SAP dice: {_texto_sap(session)}")
    else:
        raise LecturaIncompleta(f"la tabla Oper no se terminó de recorrer "
                                f"({len(filas)} operaciones leídas)")
    return [filas[k] for k in sorted(filas)]


# ---------------------------------------------------------------------------
# Ampliación ARB-DG en las operaciones de poda
# ---------------------------------------------------------------------------

def marcar_operaciones(session, n: int) -> None:
    """Marca las filas 0..n-1 de la tabla Oper, con scroll, y verifica que quedaron.

    `GetAbsoluteRow(i)` sólo vale para filas que están a la vista: la fila 23 de
    una cuadra de 28 árboles tiraba "The method got an invalid argument" y la
    orden no se creaba (15/12/2026, Av. Costanera Rafael Obligado 1055). Por eso
    se marca de a una ventana, y después se recorre de nuevo para confirmar que
    el scroll no desmarcó nada: una operación sin marcar no entra en la Ampliación.
    """
    for i in range(n):
        t, _ = _llevar_a_la_vista(session, i)
        try:
            t.GetAbsoluteRow(i).Selected = True
        except Exception as e:
            raise RuntimeError(f"Ampliación: no se pudo marcar la operación {i + 1}: {e}") from e
    sin_marca = []
    for i in range(n):
        t, _ = _llevar_a_la_vista(session, i)
        try:
            if not t.GetAbsoluteRow(i).Selected:
                sin_marca.append(i + 1)
        except Exception:
            sin_marca.append(i + 1)
    if sin_marca:
        raise RuntimeError(f"Ampliación: después de marcar, las operaciones {sin_marca[:10]} "
                           f"no quedaron marcadas (¿el scroll las desmarcó?)")
    t, _ = _llevar_a_la_vista(session, 0)


def ampliacion_operaciones_poda(session, claves_poda: list[str]) -> None:
    """Marca las primeras len(claves_poda) operaciones (las de la col AE), abre la
    Ampliación y les pone clave de campo ARB-DG, una por una con 'Operación
    siguiente'. Verifica en cada paso que el detalle abierto sea la clave
    esperada; si no, corta (escribir en la operación equivocada no se ve después).
    """
    n = len(claves_poda)
    _ir_a_pestana_oper(session)
    marcar_operaciones(session, n)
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
        pass                                    # ya está en la primera

    for i, esperada in enumerate(claves_poda):
        try:
            abierta = session.findById(KOPF_KTSCH_DETALLE).Text.strip().upper()
        except Exception:
            abierta = ""
        if abierta != esperada.upper():
            raise RuntimeError(f"Ampliación: en la operación {i + 1} se abrió '{abierta or '(nada)'}' "
                               f"y se esperaba '{esperada}' — no escribo en la equivocada")
        campo = session.findById(f"{AMPLIACION_BASE}/ctxtAFVGD-SLWID")
        if campo.Text.strip().upper() != CLAVE_AMPLIACION:
            campo.Text = CLAVE_AMPLIACION
            session.findById("wnd[0]").sendVKey(VKEY_ENTER)
            _pausa(PAUSA)
            _confirmar_advertencias(session)
        if session.findById(f"{AMPLIACION_BASE}/ctxtAFVGD-SLWID").Text.strip().upper() != CLAVE_AMPLIACION:
            raise RuntimeError(f"Ampliación: la operación {i + 1} ({esperada}) no quedó en "
                               f"{CLAVE_AMPLIACION}. SAP dice: {_texto_sap(session)}")
        if i < n - 1:
            session.findById(BTN_OPERACION_SIGUIENTE).press()
            _pausa(PAUSA)
    session.findById(BTN_VOLVER_A_OPERACIONES).press()
    _pausa(PAUSA_L)
    _confirmar_advertencias(session)
    logger.info(f"Ampliación: {CLAVE_AMPLIACION} en las {n} operaciones de poda")


# ---------------------------------------------------------------------------
# Salir sin grabar (modo calibración)
# ---------------------------------------------------------------------------

def _texto_popup(wnd) -> str:
    partes = [wnd.Text]
    def walk(c):
        try:
            n = c.Children.Count
        except Exception:
            return
        for i in range(n):
            ch = c.Children(i)
            if ch.Type in ("GuiTextField", "GuiLabel") and getattr(ch, "Text", "").strip():
                partes.append(ch.Text.strip())
            walk(ch)
    walk(wnd)
    return " | ".join(partes)


def salir_sin_grabar(session) -> None:
    """/n desde una orden a medio armar, sin grabarla NUNCA.

    `_descartar_popup_cambios` aprieta 'Sí' en cualquier popup: sobre un '¿Grabar
    los datos?' eso graba. Acá se lee el popup: 'No'/'No grabar' se aprieta;
    'Sí' sólo si la pregunta es salir perdiendo los datos; si no se entiende,
    Cancelar (F12) y se levanta para que nadie siga a ciegas.
    """
    session.findById("wnd[0]/tbar[0]/okcd").Text = "/n"
    session.findById("wnd[0]").sendVKey(VKEY_ENTER)
    _pausa(PAUSA_L)
    for _ in range(3):
        try:
            wnd = session.findById("wnd[1]")
        except Exception:
            return
        texto = _texto_popup(wnd)
        logger.info(f"Salir sin grabar — popup: {texto}")
        t = _norm(texto)
        botones = {}
        for i in range(10):
            for cid in (f"tbar[0]/btn[{i}]", f"usr/btnSPOP-OPTION{i}"):
                try:
                    b = wnd.findById(cid)
                    botones[_norm(b.Text)] = b
                except Exception:
                    pass
        no = next((b for k, b in botones.items() if k in ("no", "no grabar", "no guardar")), None)
        si = next((b for k, b in botones.items() if k in ("si", "sí", "yes")), None)
        if "grab" in t or "guard" in t:
            if no is None:
                wnd.sendVKey(12)
                raise RuntimeError(f"salir sin grabar: popup '{texto}' sin botón 'No' — cancelé")
            no.press()
        elif ("perd" in t or "salir" in t or "continuar" in t) and si is not None:
            si.press()
        else:
            wnd.sendVKey(12)
            raise RuntimeError(f"salir sin grabar: popup que no entiendo '{texto}' — cancelé")
        _pausa(PAUSA)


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


def _completar_cabecera(session, ilart: str, fecha_ini: str, fecha_fin: str) -> None:
    for nombre, valor in (("ctxtCAUFVD-ILART", ilart), ("ctxtCAUFVD-INGPR", GRUPO_PLAN_ARRE),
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


def operaciones_de(orden: OrdenPoda) -> list[tuple[str, str]]:
    """[(clave, destinatario)]: poda con la altura de su fila (la chapa; sin
    numeración, la de la dirección: `FilaPoda.destinatario`), después retiro sin nada."""
    return ([(f.clave_poda, f.destinatario) for f in orden.filas]
            + [(f.clave_retiro, "") for f in orden.filas])


def crear_arre(orden: OrdenPoda, guardar: bool = True) -> tuple[str, str]:
    """Crea la ARRE en IW31. Devuelve (nº de orden, título).

    Con guardar=False arma todo, relee la tabla Oper para mostrarla y sale SIN
    grabar (devuelve ('', título)): sirve para calibrar sin crear nada.
    Levanta `OrdenNoCreada` si falló antes de grabar y `OrdenIncierta` si se
    cortó grabando.
    """
    paso = {"grabando": False}
    try:
        return _crear_arre(orden, guardar, paso)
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


def _crear_arre(orden: OrdenPoda, guardar: bool, paso: dict) -> tuple[str, str]:
    session = _get_session()
    fecha_ini, fecha_fin, periodo = orden.periodo()
    ilart = cl_actv_pm(periodo)
    logger.info(f"IW31: {orden.titulo_base()} — {len(orden.filas)} árboles, período {periodo}")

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
        _dump_arbol_wnd(session, "wnd[0]", "_poda_iw31_acceso_dump.txt")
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
        session, f"{KOPF_BASE}/txtCAUFVD-KTEXT", orden.titulo_base(), SUFIJO_TITULO)
    _completar_cabecera(session, ilart, fecha_ini, fecha_fin)

    escribir_operaciones(session, operaciones_de(orden))
    if CARGAR_AMPLIACION:
        ampliacion_operaciones_poda(session, orden.claves_poda())

    _asegurar_emplazamiento(session, periodo)
    _completar_emplazamiento_area(session)

    _seleccionar_tab(session, "tabpIHKZ")
    for codigo in STATUS_ARRE:
        _fijar_status_orden(session, codigo)

    if not guardar:
        leidas = leer_operaciones(session)
        logger.info(f"SIN GRABAR — Oper releída ({len(leidas)}): {leidas}")
        esperadas = [(c.upper(), d) for c, d in operaciones_de(orden)]
        if leidas != esperadas:
            logger.error(f"SIN GRABAR — Oper NO coincide con lo esperado: {esperadas}")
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
    return crear_arme(numero_orden, titulo, periodo, aceptar=True)


def crear_arme(numero_orden: str, titulo: str, periodo: str, aceptar: bool) -> str:
    """Crea el ARME de `numero_orden`. Devuelve el nº o ''.

    aceptar=True: AR3 y EJEC -> TFIN -> ACEP (aceptación de órdenes de poda lineal).
    aceptar=False: ARC y sólo EJEC, liberado (carga de órdenes: la empresa lo ve
    antes de podar y se acepta después, con lo ejecutado).
    """
    grupo = GRUPO_PLAN_ARME if aceptar else GRUPO_PLAN_ARME_CARGA
    status = STATUS_ARME if aceptar else STATUS_ARME_CARGA
    session = _get_session()
    ilart = cl_actv_pm(periodo)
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
    _manejar_popup_texto_estandar(session, max_popups=200)

    header = f"{HEADER_BASE}/subHEADER:SAPLCOIH:0154"
    try:
        base, suf = titulo, ""
        if titulo.upper().endswith(SUFIJO_TITULO.upper()):
            base, suf = titulo[:-len(SUFIJO_TITULO)], SUFIJO_TITULO
        _escribir_titulo_con_sufijo(session, f"{KOPF_BASE}/txtCAUFVD-KTEXT", base, suf)
    except Exception as e:
        logger.warning(f"IW36: no se pudo escribir el título del ARME: {e}")
    for nombre, valor in (("ctxtCAUFVD-ILART", ilart),
                          ("ctxtCAUFVD-INGPR", grupo),
                          ("ctxtCAUFVD-VAPLZ", RESPONSABLE_ARME)):
        try:
            session.findById(f"{header}/{nombre}").Text = valor
            _pausa(0.2)
        except Exception as e:
            logger.warning(f"IW36: no se pudo escribir {nombre} = {valor}: {e}")
    _enter(session, 1)
    _confirmar_advertencias(session)
    _manejar_popup_texto_estandar(session, max_popups=200)

    _asegurar_emplazamiento(session, periodo)
    try:
        _completar_emplazamiento_area(session)   # se heredan de la ARRE; por las dudas
    except Exception as e:
        logger.warning(f"ARME de {numero_orden}: {e}")

    _fijar_status_orden_scroll(session, "INIC")
    for codigo in status:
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

def leer_orden(numero: str, intentos: int = 3) -> dict:
    """Lee la orden en IW33. Si la tabla Oper no se pudo recorrer entera, la
    reabre y prueba de nuevo; si tampoco, `lectura_incompleta` trae el motivo."""
    for intento in range(1, intentos + 1):
        datos = _leer_orden_una_vez(numero)
        if not datos.get("lectura_incompleta"):
            break
        logger.warning(f"IW33 {numero}: lectura {intento} de {intentos} incompleta — "
                       f"{datos['lectura_incompleta']}")
    return datos


def _leer_orden_una_vez(numero: str) -> dict:
    """Lee en IW33 cabecera, emplazamiento y TODAS las operaciones (con scroll)."""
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
        "status_sistema": txt("txtCAUFVD-STTXT"),
        "ingpr": txt("ctxtCAUFVD-INGPR"),
        "ilart": txt("ctxtCAUFVD-ILART"),
        "operaciones": [],
    }
    if datos["aufnr"] and _seleccionar_tab(session, "tabpILOA"):
        _pausa(PAUSA)
        for _, cid, _ in CAMPOS_EMPLAZ:
            datos[cid.split("-", 1)[1].lower()] = txt(cid)     # stort, beber
        datos["eqfnr"] = txt("txtILOA-EQFNR")
    if datos["aufnr"]:
        try:
            datos["operaciones"] = leer_operaciones(session)
        except LecturaIncompleta as e:
            datos["lectura_incompleta"] = str(e)
        except Exception as e:
            logger.warning(f"IW33 {numero}: no se pudo leer la tabla Oper: {e}")
    _reset_a_menu_principal(session)
    return datos


def _problemas_comunes(d: dict, orden: OrdenPoda, clase: str, grupo: str) -> list[str]:
    """`orden.periodo()` manda: el mes de liquidación en la aceptación, el mes de la
    carga en la carga (`OrdenCarga`)."""
    periodo = orden.periodo()[2]
    problemas = []
    if d["clase"] != clase:
        problemas.append(f"clase '{d['clase']}' en vez de {clase}")
    if not d["titulo"].upper().endswith(SUFIJO_TITULO.strip().upper()):
        problemas.append(f"título '{d['titulo']}' sin '{SUFIJO_TITULO.strip()}'")
    if d["ilart"] != cl_actv_pm(periodo):
        problemas.append(f"Cl.actv.PM '{d['ilart']}' en vez de {cl_actv_pm(periodo)}")
    if d["ingpr"] != grupo:
        problemas.append(f"grupo plan '{d['ingpr']}' en vez de {grupo}")
    for nombre, cid, valor in CAMPOS_EMPLAZ:
        leido = d.get(cid.split("-", 1)[1].lower(), "")
        if leido.upper() != valor:
            problemas.append(f"{nombre} '{leido}' en vez de {valor}")
    if d.get("eqfnr", "") != periodo:
        problemas.append(f"campo clasif. '{d.get('eqfnr', '')}' en vez de {periodo}")
    return problemas


def _problema_lectura(d: dict) -> str:
    return (f"no se pudieron releer todas las operaciones ({d['lectura_incompleta']}): "
            f"no quiere decir que falten")


def verificar_arre(numero: str, orden: OrdenPoda) -> list[str]:
    """Problemas de la ARRE releída ([] = quedó como se cargó)."""
    d = leer_orden(numero)
    logger.info(f"Verificación ARRE {numero}: {d}")
    if d["aufnr"] != numero.lstrip("0"):
        return [f"IW33 no abrió la orden {numero}"]
    problemas = _problemas_comunes(d, orden, CLASE_ORDEN_ARRE, GRUPO_PLAN_ARRE)
    esperadas = [(c.upper(), dest) for c, dest in operaciones_de(orden)]
    if d.get("lectura_incompleta"):
        problemas.append(_problema_lectura(d))
    elif d["operaciones"] != esperadas:
        problemas.append(f"operaciones {d['operaciones']} en vez de {esperadas}")
    return problemas


def verificar_arme(numero_arme: str, orden: OrdenPoda, aceptado: bool = True) -> list[str]:
    """aceptado=False (carga): ARC, status EJEC y liberado (LIB.)."""
    d = leer_orden(numero_arme)
    logger.info(f"Verificación ARME {numero_arme}: {d}")
    if d["aufnr"] != numero_arme.lstrip("0"):
        return [f"IW33 no abrió el ARME {numero_arme}"]
    grupo = GRUPO_PLAN_ARME if aceptado else GRUPO_PLAN_ARME_CARGA
    problemas = _problemas_comunes(d, orden, CLASE_ORDEN_ARME, grupo)
    esperado = "ACEP" if aceptado else "EJEC"
    if esperado not in d["status"].upper().split():
        problemas.append(f"status '{d['status']}', no {esperado}")
    if not aceptado and "LIB" not in d.get("status_sistema", "").upper():
        problemas.append(f"status de sistema '{d.get('status_sistema', '')}': no quedó liberado")
    claves_arme = [c for c, _ in d["operaciones"]]
    if d.get("lectura_incompleta"):
        problemas.append(_problema_lectura(d))
    elif claves_arme != [c.upper() for c in orden.operaciones()]:
        problemas.append(f"operaciones {claves_arme} en vez de {orden.operaciones()}")
    return problemas
