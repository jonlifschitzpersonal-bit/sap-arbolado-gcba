"""
=============================================================================
PROBLEMAS DE INTERVENCIÓN DE ARBOLADO — motor SAP. NO MEZCLAR CON OTROS FLUJOS
=============================================================================

Dos operaciones sobre el aviso, en IW22 (Guido, 11/12/2026):

  derivar(aviso, prestacion, grupo_planif)
      Pestaña Prestaciones: el código 6.13 pasa al del destino (6.06, 6.09,
      6.10, 6.11). Poda lineal además lleva grupo planificador AR1 en la
      primera pestaña. Grabar.

  cancelar(aviso, texto)
      Status INIC → PLAN → CANC. Mantenimiento además lleva el texto largo
      'El ejemplar no requiere intervención.'. Grabar.

Las dos verifican releyendo en IW23 (visualización) antes de devolver OK: el
"OK" del log no es evidencia. Si algo no cierra, lanzan excepción y el main no
copia ni escribe nada en el Drive.

Reusa la mecánica ya calibrada de `_cambiar_prestacion.py` (tabla de
Prestaciones) y de `_cancelar_denegados.py` (status y texto largo), sin
modificarlos. Un popup que no está calibrado se cierra con Cancelar (F12),
nunca con 'Sí', y el caso corta con lo que el popup decía.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from sap_client import (
    _get_session,
    _ir_a_transaccion,
    _reset_a_menu_principal,
    _escribir_campo,
    _enter,
    _volver,
    _fijar_status,
    _barra_estado,
    _tipo_barra,
    _hay_popup,
    _texto_popup,
    _detalle_popup,
    _cerrar_popup,
    _leer_campo,
    _pausa,
    aviso_cerrado,
    ID_AVISO_ESTADO,
    ID_AVISO_STATUS_SISTEMA,
    ID_AVISO_ORDEN,
    PAUSA,
    PAUSA_L,
    _ID_INGRP_PRIMARY,
    _ID_INGRP_FALLBACK,
)
from _cambiar_prestacion import TAB_PRESTACIONES, _TBL as TBL_PRESTACIONES
from _cancelar_denegados import (
    _abrir_texto_aviso,
    _escribir_en_editor_texto,
    _seleccionar_status_en_popup,
)

logger = logging.getLogger(__name__)

ID_CAMPO_AVISO = "wnd[0]/usr/ctxtRIWO00-QMNUM"
MENU_GRABAR = "wnd[0]/mbar/menu[0]/menu[7]"
PRESTACION_ORIGEN = "6.13"
# Prestaciones con las que un reclamo de la solapa se puede derivar. Además de la
# 6.13 llegan 6.02 (enfermedades) y 6.12 (ramas y troncos): se le preguntó a Guido
# por las dos y contestó que se cambian igual (14/12/2026, con MALABIA 2062).
PRESTACIONES_ORIGEN = (PRESTACION_ORIGEN, "6.02", "6.12")
GRUPO_PRESTACION = "6"

# Grupo planificador que pide cada prestación destino al grabar. SAP rechaza la
# 6.06 con otro grupo que no sea ARP ("Las Prestaciones no corresponden al Grp.
# Planif seleccionado", sap_client._forzar_grupo_planif_puntual). Poda lineal va
# con AR1 por pedido de Guido (así la subsecretaría la distingue de la puntual).
# Lo que no figura acá NO se toca: queda el grupo con el que vino el aviso.
# CALIBRAR con _calibrar_intervencion.py (avisos ya derivados a mano por Alexis).
GRUPO_PLANIF_POR_PRESTACION: dict[str, str] = {
    "6.06": "ARP",
}


class CasoParaGuido(Exception):
    """El caso no se puede resolver sin que Guido/Alexis decidan algo (aviso
    cerrado, prestación distinta de la esperada, SAP pide un dato). Va al PDF."""


class FallaSap(Exception):
    """SAP no hizo lo que se le pidió y no sabemos por qué: es nuestra (Telegram)."""


@dataclass
class EstadoAviso:
    aviso: str
    status_usr: str = ""
    status_sis: str = ""
    grupo_planif: str = ""
    prestaciones: list[tuple[str, str, str]] = field(default_factory=list)  # (grupo, código, texto)
    barra: str = ""
    orden: str = ""

    @property
    def codigo(self) -> str:
        return self.prestaciones[0][1] if self.prestaciones else ""

    @property
    def cancelado(self) -> bool:
        return "CANC" in self.status_usr.upper().split()

    def resumen(self) -> str:
        pres = "; ".join(f"{g}/{c} {t}" for g, c, t in self.prestaciones) or "(sin prestación)"
        return (f"status '{self.status_usr}' / sistema '{self.status_sis}', grupo planif. "
                f"'{self.grupo_planif}', prestación {pres}")


# ---------------------------------------------------------------------------
# Lectura
# ---------------------------------------------------------------------------

def _leer_ingrp(session) -> str:
    for path in (_ID_INGRP_PRIMARY, _ID_INGRP_FALLBACK):
        try:
            return (session.findById(path).Text or "").strip()
        except Exception:
            continue
    return ""


def _celda(valor: str) -> str:
    """Una celda vacía de tabla SAP no viene '' sino con subrayados ('____'):
    sin limpiarlos, cada fila vacía parecía una prestación más (11/12/2026)."""
    return (valor or "").replace("_", "").strip()


def _leer_prestaciones(session) -> list[tuple[str, str, str]]:
    session.findById(TAB_PRESTACIONES).Select()
    _pausa(PAUSA_L)
    filas = []
    for i in range(6):
        cod = _celda(_leer_campo(session, f"{TBL_PRESTACIONES}/ctxtVIQMSM-MNCOD[2,{i}]"))
        if not cod:
            break
        grp = _celda(_leer_campo(session, f"{TBL_PRESTACIONES}/ctxtVIQMSM-MNGRP[1,{i}]"))
        txt = _celda(_leer_campo(session, f"{TBL_PRESTACIONES}/ctxtRIWO00-TXTCDSM[3,{i}]"))
        filas.append((grp, cod, txt))
    return filas


def _abrir(session, tcode: str, aviso: str) -> str:
    _reset_a_menu_principal(session)
    _ir_a_transaccion(session, tcode)
    _escribir_campo(session, ID_CAMPO_AVISO, aviso)
    _enter(session, 1)
    barra = _barra_estado(session)
    if _tipo_barra(session) in ("E", "A"):
        raise FallaSap(f"{tcode} no abrió el aviso {aviso}: {barra}")
    if "se está tratando" in barra.lower() or "bloquead" in barra.lower():
        raise FallaSap(f"{aviso} lo tiene abierto otra sesión de SAP ({barra}): "
                       f"que lo cierren o liberarlo con SM12")
    return barra


def leer_aviso(aviso: str, session=None) -> EstadoAviso:
    """Foto del aviso en IW23 (visualización: no lo bloquea ni puede grabar)."""
    session = session or _get_session()
    barra = _abrir(session, "IW23", aviso)
    est = EstadoAviso(
        aviso=aviso,
        status_usr=_leer_campo(session, ID_AVISO_ESTADO).strip(),
        status_sis=_leer_campo(session, ID_AVISO_STATUS_SISTEMA).strip(),
        grupo_planif=_leer_ingrp(session),
        barra=barra,
        orden=_leer_campo(session, ID_AVISO_ORDEN).strip(),
    )
    est.prestaciones = _leer_prestaciones(session)
    _reset_a_menu_principal(session)
    return est


# ---------------------------------------------------------------------------
# Grabar
# ---------------------------------------------------------------------------

def _cortar_por_popup(session, aviso: str, momento: str) -> None:
    """Si hay un popup, corta con lo que dice. Cerrar con F12, nunca 'Sí'."""
    if not _hay_popup(session):
        return
    try:
        titulo = (session.findById("wnd[1]").Text or "").strip()
    except Exception:
        titulo = ""
    texto = _texto_popup(session)
    info = _detalle_popup(session)
    _cerrar_popup(session, numero_aviso=aviso)
    _reset_a_menu_principal(session)
    raise FallaSap(f"{aviso}: SAP abrió '{titulo}' {momento} y no se grabó nada. "
                   f"Dice: {texto or '(sin texto legible)'}" + (f". Detalle: {info}" if info else ""))


def _grabar(session, aviso: str, status_esperado: str = "") -> str:
    """Graba por menú Aviso PM > Grabar y devuelve la barra.

    Único popup que se atiende: 'Fijar status de usuario', que SAP reabre a veces
    al grabar una cancelación (si no se vuelve a marcar CANC queda el status
    anterior; S00741961/26, 29/06/2026). Cualquier otro corta el caso.
    """
    session.findById(MENU_GRABAR).Select()
    _pausa(PAUSA_L)
    if status_esperado and _hay_popup(session):
        try:
            titulo = (session.findById("wnd[1]").Text or "").lower()
        except Exception:
            titulo = ""
        if "status" in titulo and _seleccionar_status_en_popup(session, status_esperado):
            session.findById("wnd[1]").sendVKey(0)
            _pausa(PAUSA_L)
    _cortar_por_popup(session, aviso, "al grabar")
    barra = _barra_estado(session)
    if _tipo_barra(session) in ("E", "A"):
        _reset_a_menu_principal(session)
        raise FallaSap(f"{aviso}: SAP no grabó: {barra}")
    logger.info(f"{aviso}: grabado. Barra: '{barra}'")
    return barra


def _guarda_abierto(est: EstadoAviso, ident: str) -> None:
    if aviso_cerrado(est.status_usr, est.status_sis):
        raise CasoParaGuido(
            f"{ident} — en SAP el reclamo está cerrado ({est.status_usr or '-'}) y no se puede "
            f"cambiar. No se tocó: revisar si ya lo resolvió alguien a mano y, si es así, "
            f"completar la columna 'estado en sap'.")


# ---------------------------------------------------------------------------
# Derivar (cambiar prestación)
# ---------------------------------------------------------------------------

def derivar(aviso: str, prestacion: str, grupo_planif: str = "", ident: str = "",
            session=None, origenes: tuple[str, ...] = PRESTACIONES_ORIGEN) -> str:
    """Cambia la prestación 6.13 → `prestacion` y graba. Devuelve qué hizo.

    Idempotente: si el aviso ya está en la prestación destino (lo derivó Alexis a
    mano, o una corrida se cortó después de grabar), no graba y devuelve OK.

    `origenes`: de qué prestaciones se acepta partir. Puntuales pasa todas las de
    arbolado (`sap_prestacion_puntual`, 18/12/2026); intervención, las suyas.
    """
    ident = ident or aviso
    session = session or _get_session()
    grupo = grupo_planif or GRUPO_PLANIF_POR_PRESTACION.get(prestacion, "")

    antes = leer_aviso(aviso, session)
    logger.info(f"{ident}: antes — {antes.resumen()}")
    if len(antes.prestaciones) != 1:
        raise CasoParaGuido(
            f"{ident} — el reclamo tiene {len(antes.prestaciones)} prestaciones en SAP y el "
            f"robot sólo sabe cambiar una. No se tocó. ({antes.resumen()})")
    if antes.codigo == prestacion and (not grupo or antes.grupo_planif == grupo):
        logger.info(f"{ident}: ya estaba en {prestacion}" + (f" / {grupo}" if grupo else ""))
        return "ya estaba derivado en SAP"
    _guarda_abierto(antes, ident)
    if antes.codigo not in tuple(origenes) + (prestacion,):
        raise CasoParaGuido(
            f"{ident} — en SAP el reclamo tiene la prestación {antes.codigo} "
            f"({antes.prestaciones[0][2]}), que no es ninguna de las que el robot deriva "
            f"({', '.join(origenes)}), y el Estado pide pasarlo a {prestacion}. "
            f"No se tocó: ¿se le cambia la prestación igual?")

    _abrir(session, "IW22", aviso)

    # 1) Grupo planificador, en la primera pestaña (abre ahí).
    if grupo and antes.grupo_planif != grupo:
        escrito = False
        for path in (_ID_INGRP_PRIMARY, _ID_INGRP_FALLBACK):
            try:
                session.findById(path).Text = grupo
                escrito = True
                break
            except Exception:
                continue
        if not escrito:
            _reset_a_menu_principal(session)
            raise FallaSap(f"{aviso}: no encontré el campo Grupo planif. (VIQMEL-INGRP) en IW22")
        _pausa(PAUSA)
        logger.info(f"{ident}: grupo planif. '{antes.grupo_planif}' -> '{grupo}'")

    # 2) Prestación (mecánica de _cambiar_prestacion.py, calibrada 25/06/2026).
    if antes.codigo != prestacion:
        session.findById(TAB_PRESTACIONES).Select()
        _pausa(PAUSA_L)
        _cortar_por_popup(session, aviso, "al ir a Prestaciones")
        celda = f"{TBL_PRESTACIONES}/ctxtVIQMSM-MNCOD[2,0]"
        actual = _leer_campo(session, celda).strip()
        if actual != antes.codigo:
            _reset_a_menu_principal(session)
            raise FallaSap(f"{aviso}: en IW22 la prestación dice '{actual}' y en IW23 "
                           f"'{antes.codigo}' — no se toca")
        campo = session.findById(celda)
        campo.SetFocus()
        campo.Text = prestacion
        _pausa(PAUSA)
        _enter(session, 1)
        _pausa(PAUSA_L)
        _cortar_por_popup(session, aviso, f"al escribir la prestación {prestacion}")
        nuevo = _leer_campo(session, celda).strip()
        if nuevo != prestacion:
            _reset_a_menu_principal(session)
            raise FallaSap(f"{aviso}: escribí {prestacion} y la celda quedó en '{nuevo}' "
                           f"(barra: {_barra_estado(session)})")
        logger.info(f"{ident}: prestación {antes.codigo} -> {prestacion} "
                    f"({_leer_campo(session, f'{TBL_PRESTACIONES}/ctxtRIWO00-TXTCDSM[3,0]')})")

    _grabar(session, aviso)
    _reset_a_menu_principal(session)

    # 3) Verificar releyendo.
    despues = leer_aviso(aviso, session)
    logger.info(f"{ident}: después — {despues.resumen()}")
    if despues.codigo != prestacion or (grupo and despues.grupo_planif != grupo):
        raise FallaSap(f"{aviso}: grabé {prestacion}" + (f" / {grupo}" if grupo else "") +
                       f" pero al releer en IW23 quedó {despues.resumen()} — no se marca "
                       f"en el Drive")
    return f"derivado a {prestacion}" + (f" con grupo {grupo}" if grupo else "")


# ---------------------------------------------------------------------------
# Cancelar
# ---------------------------------------------------------------------------

def cancelar(aviso: str, texto: str = "", ident: str = "", session=None) -> str:
    """Status → PLAN → CANC (+ texto largo si viene) y graba. Verifica releyendo."""
    ident = ident or aviso
    session = session or _get_session()

    antes = leer_aviso(aviso, session)
    logger.info(f"{ident}: antes — {antes.resumen()}")
    if antes.cancelado:
        logger.info(f"{ident}: ya estaba cancelado en SAP")
        return "ya estaba cancelado en SAP"
    _guarda_abierto(antes, ident)

    _abrir(session, "IW22", aviso)

    if texto:
        if not _abrir_texto_aviso(session):
            _reset_a_menu_principal(session)
            raise FallaSap(f"{aviso}: no se pudo abrir el texto largo (ver _texto_btn_dump.txt)")
        if not _escribir_en_editor_texto(session, texto):
            _reset_a_menu_principal(session)
            raise FallaSap(f"{aviso}: no se pudo escribir el texto largo (ver _editor_texto_dump.txt)")
        _volver(session)
        _cortar_por_popup(session, aviso, "al volver del texto largo")

    status = _leer_campo(session, ID_AVISO_ESTADO).strip().upper()
    if status.startswith("INIC"):
        _fijar_status(session, "PLAN")
        _cortar_por_popup(session, aviso, "al pasar a PLAN")
    _fijar_status(session, "CANC")
    _cortar_por_popup(session, aviso, "al pasar a CANC")

    _grabar(session, aviso, status_esperado="CANC")
    _reset_a_menu_principal(session)

    despues = leer_aviso(aviso, session)
    logger.info(f"{ident}: después — {despues.resumen()}")
    if not despues.cancelado:
        raise FallaSap(f"{aviso}: grabé la cancelación pero al releer en IW23 quedó "
                       f"'{despues.status_usr}' — no se marca en el Drive")
    return "cancelado" + (" con texto" if texto else "")
