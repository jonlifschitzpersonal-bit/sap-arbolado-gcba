"""
=============================================================================
FLUJO PUNTUALES ACEPTADOS — NO MEZCLAR CON PUNTUALES NI CON SIN AVISO
=============================================================================

Motor SAP del flujo. Crea la orden de un puntual CON aviso y la deja aceptada en
el mismo paso (Guido, videollamada del 14/12/2026: "una vez que vos generás en
el 36 la orden, ahí ya directamente lo aceptás ... eso lo hace todo junto"):

  1. IW22 — ARRE desde el aviso: exactamente lo de puntuales
     (`sap_client.procesar_iw22`, con sus dos barreras anti-duplicado, la
     vinculación de avisos secundarios y las guardas de aviso cerrado y del
     Grabar). La única diferencia: la orden lleva el MES DE LA FILA (col T), no
     el de hoy (Jonathan, 14/12/2026, como sin aviso).
  2. IW36 — ARME aceptado. Guido: "en ARC cambiarlo a AR3. Y es lo único que
     modificás. Después de EJEC lo pasás a TFIN. Y de TFIN acepta ... no vas a
     tener la banderita liberada, así que lo liberás. Y lo guardás." Es la misma
     mecánica que ya hace puntuales sin aviso (`crear_arme_aceptado`: PPU, AR3,
     AR-MA-14, INIC -> EJEC -> TFIN -> ACEP con scroll, liberar, grabar), así que
     se usa esa y no una copia.
  3. Releer el ARME en IW33 (`verificar_arme`: clase ARME, status ACEP, grupo
     AR3, emplazamiento 0022/C14) antes de dar nada por bueno.

Este módulo sólo compone piezas calibradas: si alguna cambia en su flujo de
origen, cambia acá también — a propósito, porque el procedimiento de SAP es el
mismo (lo dictó Guido para los tres).
"""

from __future__ import annotations

import logging

from sap_client import (
    procesar_iw22,
    OrdenYaExiste, AvisoCerradoEnSap, SapRechazaOrden, SapNoAbrioPantalla,
)
from sap_puntuales_sin_aviso import (
    crear_arme_aceptado, verificar_arme, GRUPO_PLAN_ARME, STATUS_ARME,
)

logger = logging.getLogger(__name__)

__all__ = [
    "crear_arre", "crear_arme_aceptado", "verificar_arme",
    "OrdenYaExiste", "AvisoCerradoEnSap", "SapRechazaOrden", "SapNoAbrioPantalla",
    "GRUPO_PLAN_ARME", "STATUS_ARME",
]


def crear_arre(aviso, periodo: tuple[str, str, str]) -> tuple[str, str]:
    """IW22 -> ARRE del aviso con el mes de la fila. (nº de orden, título con PPU).

    `periodo` = (fecha_ini 'DD.MM.AAAA', fecha_fin, 'MM/AAAA'), de
    `puntuales_sin_aviso_client.periodo_de`.
    """
    return procesar_iw22(aviso, periodo_orden=periodo)
