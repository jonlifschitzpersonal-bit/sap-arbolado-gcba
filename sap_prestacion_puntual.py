"""
Cambiar la prestación de un reclamo a PODA antes de crearle la orden.

Lo usan puntuales (`main.py`) y puntuales aceptados cuando la col ESTADO dice
`Cambiar prestacion y aceptado`. Guido, 14/12/2026: "cuando dice cambiar
prestación, que vaya y cambie la prestación a poda. Y después le genere la orden
... como hace siempre" (es el caso de un reclamo de extracción que viene puntual).

La mecánica de SAP es la de `sap_intervencion.derivar` (calibrada y en producción):
grupo planificador ARP, prestación 6.06, grabar y releer en IW23. Acá sólo se
decide si corresponde tocar el reclamo. Es idempotente: si ya está en 6.06 / ARP
(lo derivó otro flujo o una corrida anterior se cortó después), no graba nada.
"""

from __future__ import annotations

import logging

import sap_intervencion as si
from sap_client import (
    _get_session, aviso_cerrado, msg_aviso_cerrado_en_sap, msg_orden_ya_en_sap,
    OrdenYaExiste, AvisoCerradoEnSap, SapRechazaOrden,
)

logger = logging.getLogger(__name__)

PRESTACION_PODA = "6.06"
# Las de arbolado (docs/cambiar-prestacion.md). Otra cosa no es un reclamo de
# árboles mal clasificado: no se toca y lo mira Guido.
PRESTACIONES_ARBOLADO = ("6.02", "6.06", "6.09", "6.10", "6.11", "6.12", "6.13")


class PrestacionNoSeCambia(Exception):
    """El reclamo no se puede pasar a poda sin que alguien decida. Va al PDF."""


def msg_prestacion_no_se_cambia(fila, direccion: str, aviso: str, motivo: str) -> str:
    return (f"Fila {fila} ({direccion or 'sin direccion'} / {aviso}): el ESTADO pide cambiar la "
            f"prestación a poda, pero {motivo} — no se cambió ni se creó la orden. Revisar con "
            f"Guido/Ale qué corresponde hacer con ese reclamo.")


def cambiar_a_poda(aviso, session=None) -> str:
    """Deja el reclamo en 6.06 / ARP, verificado. Devuelve qué hizo; levanta si no pudo."""
    session = session or _get_session()
    p = aviso.posiciones[0]
    caso = (p.row_index, p.direccion, aviso.numero)
    ident = f"{aviso.numero}: {p.direccion or 'sin direccion'} (fila {p.row_index})"
    try:
        antes = si.leer_aviso(aviso.numero, session)
        # Las mismas dos guardas de `procesar_iw22`, acá ANTES de tocar la prestación.
        if antes.orden:
            raise OrdenYaExiste(msg_orden_ya_en_sap(*caso, antes.orden))
        if aviso_cerrado(antes.status_usr, antes.status_sis):
            raise AvisoCerradoEnSap(
                msg_aviso_cerrado_en_sap(*caso, antes.status_usr, antes.status_sis))
        if not antes.prestaciones:
            raise si.FallaSap("no se pudo leer la prestación del reclamo en IW23")
        if len(antes.prestaciones) > 1:
            raise PrestacionNoSeCambia(msg_prestacion_no_se_cambia(
                *caso, f"en SAP tiene {len(antes.prestaciones)} prestaciones"))
        if antes.codigo not in PRESTACIONES_ARBOLADO:
            raise PrestacionNoSeCambia(msg_prestacion_no_se_cambia(
                *caso, f"en SAP tiene la {antes.codigo} ({antes.prestaciones[0][2]}), que no es "
                       f"de arbolado"))
        hecho = si.derivar(aviso.numero, PRESTACION_PODA, ident=ident, session=session,
                           origenes=PRESTACIONES_ARBOLADO)
    except si.FallaSap as e:
        # Sin orden creada: el caso queda como estaba y lo retoma la corrida siguiente.
        raise SapRechazaOrden(f"no se pudo cambiar la prestacion a poda: {e}") from e
    logger.info(f"{ident}: prestación a poda — {hecho}")
    return hecho
