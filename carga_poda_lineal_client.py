"""
=============================================================================
FLUJO CARGA DE ÓRDENES DE PODA LINEAL — NO MEZCLAR CON LA ACEPTACIÓN
=============================================================================

Lee la solapa PODA y arma las órdenes del RELEVAMIENTO: la empresa tiene que ir
a podar con un número de orden, así que la orden se crea antes de ejecutar y
queda en OPER, sin aceptar. Alexis, videollamada del 22/12/2026
(`docs/transcripcion-videollamada-guido.md`, videollamada 7):

  "Lo que nos falta es que genere la orden sin que lo pase a REOK … que le
   genere la orden y me lo deje en OPER, cosa de que la empresa ya tenga las
   órdenes para poderlas entrar."

  - Una orden = un BLOQUE: Alexis deja un renglón en blanco entre cuadra y
    cuadra ("la agrupación eso se lo organizás vos" — "sí, correcto"). El bloque
    tiene que ser una sola calle + cuadra (centena), como en la aceptación
    (Alexis, 17/12/2026: "de 100 en 100"); si no, va al PDF.
  - Fila candidata: tiene el DISPARADOR en Estado SAP, NO tiene mes de
    liquidación (con mes la toma la aceptación) y no tiene ARRE/ARME.
  - El DISPARADOR es INIC (Alexis, 23/12/2026: "INIC SI").
  - Fila sin chapa: va con la altura de la primera del bloque ("en la orden va
    siempre la misma altura, en el Drive lo completo yo"). El Drive no se toca.

Lo que NO se carga y va al informe de Guido (con la dirección):
  - bloque que mezcla calles o cuadras;
  - bloque sin ninguna chapa o con una que no es un número, fila sin clave de poda
    (AE) o de retiro (AF), o con un nº de reclamo en la col aviso;
  - cuadra que ya tiene una orden sin liquidar (ARRE sin mes, aunque la chapa
    diga '2.300,00');
  - fila en INIC sin calle ni chapa.
Con un problema, el bloque ENTERO espera: una orden con árboles de menos se
liquida igual y nadie lo ve.

Mes de la orden: el mes en curso (fechas, campo clasif. y Cl.actv.PM), como en
la orden de ejemplo del 22/12 (Bullrich 20, 01.12–31.12.2026, 12/2026).

Columnas por NOMBRE de header (`poda_lineal_client.resolver_columnas`).
Escritura al Drive por contenido (`poda_lineal_client.escribir`): ARRE, ARME
y Estado SAP = OPER en todas las filas del bloque.
"""

from __future__ import annotations

import calendar
import logging
from datetime import date
from typing import Optional

from poda_lineal_client import (
    FilaPoda, OrdenPoda, EstructuraCambiada, resolver_columnas, _fila_de,
    _normalizar, calle_normalizada, get_sheet, escribir, verificar_estructura,
    cuadra_de_la_orden, heredar_chapa, armes_verificados, ESTADO_FINAL,
    SHEET_NAME, FILA_HEADER, FILA_PRIMER_DATO, MESES_ES, SIN_CLAVE,
)

logger = logging.getLogger(__name__)

# Marca de Estado SAP que pone Alexis para que la IA cree la orden de la cuadra.
# Con None no se carga nada.
DISPARADOR: Optional[str] = "INIC"

# Estado SAP que queda escrito: la orden existe y la empresa la puede ejecutar.
ESTADO_CARGADA = "OPER"

get_sheet_instance = get_sheet          # nombre que usa ..\_alertas\verificar_sheet.py
__all__ = ["get_sheet", "get_sheet_instance", "escribir", "verificar_estructura",
           "OrdenCarga", "agrupar_carga", "leer_ordenes_carga", "DISPARADOR",
           "ESTADO_CARGADA"]


def periodo_en_curso(hoy: Optional[date] = None) -> tuple[str, str, str]:
    hoy = hoy or date.today()
    ultimo = calendar.monthrange(hoy.year, hoy.month)[1]
    return (f"01.{hoy.month:02d}.{hoy.year}", f"{ultimo:02d}.{hoy.month:02d}.{hoy.year}",
            f"{hoy.month:02d}/{hoy.year}")


class OrdenCarga(OrdenPoda):
    """La orden de un bloque del relevamiento. El mes es el de la carga, no el de
    liquidación (que todavía no existe)."""

    def __init__(self, filas: list[FilaPoda], hoy: Optional[date] = None):
        super().__init__(filas=filas)
        self.hoy = hoy or date.today()

    def periodo(self) -> tuple[str, str, str]:
        return periodo_en_curso(self.hoy)

    @property
    def mes(self) -> str:
        return MESES_ES[self.hoy.month].capitalize()

    def clave_cuadra(self) -> str:
        f = self.principal
        return f"carga :: {calle_normalizada(f.calle)} :: {f.cuadra}"

    def clave_registro(self) -> str:
        """Cuadra + mes: la misma cuadra se puede relevar otra vez más adelante."""
        return f"{self.clave_cuadra()} :: {self.periodo()[2]}"


def _es_renglon_blanco(f: FilaPoda) -> bool:
    return not f.calle and not f.chapa


def _bloques(filas: list[FilaPoda]) -> list[list[FilaPoda]]:
    """Corridas de filas con dirección, cortadas por un renglón en blanco."""
    bloques, actual = [], []
    for f in filas:
        if _es_renglon_blanco(f):
            if actual:
                bloques.append(actual)
            actual = []
        else:
            actual.append(f)
    if actual:
        bloques.append(actual)
    return bloques


def _es_candidata(f: FilaPoda, disparador: str) -> bool:
    return (f.estado == disparador.upper() and not f.mes and not f.arre and not f.arme)


def _problemas_fila(f: FilaPoda) -> list[str]:
    problemas = []
    if f.aviso:
        problemas.append(f"trae el reclamo {f.aviso} en la col A, y la carga de poda "
                         f"lineal todavía no se hace desde un reclamo")
    if f.clave_poda in ("", SIN_CLAVE):
        problemas.append("le falta la clave modelo de poda (col AE)")
    if not f.clave_retiro:
        problemas.append("le falta la clave modelo RP de retiro (col AF)")
    if f.cuadra is None:
        problemas.append(f"la chapa \"{f.chapa}\" no es un número" if f.chapa
                         else "no tiene chapa (va de destinatario en la orden)")
    return problemas


def agrupar_carga(all_rows: list[list[str]], disparador: Optional[str] = DISPARADOR,
                  hoy: Optional[date] = None, verificadas: frozenset = frozenset()
                  ) -> tuple[list[OrdenCarga], list[str]]:
    """(órdenes a crear, avisos para el informe). Sin Drive: se testea con listas.
    `verificadas` = ARME ya aceptados: su cuadra se puede volver a relevar.

    Frena con `EstructuraCambiada` si los headers no están.
    """
    if len(all_rows) < FILA_HEADER:
        raise EstructuraCambiada(f"la solapa {SHEET_NAME} no tiene fila de headers")
    cols = resolver_columnas(all_rows[FILA_HEADER - 1])
    if not disparador:
        return [], []
    filas = [_fila_de(r, i + 1, cols) for i, r in enumerate(all_rows)
             if i + 1 >= FILA_PRIMER_DATO]

    # Cuadras con una orden abierta: ARRE anotada y sin liquidar todavía.
    abiertas: dict[tuple, str] = {}
    for f in filas:
        if (f.arre and not f.mes and f.estado != ESTADO_FINAL and f.arme not in verificadas
                and cuadra_de_la_orden(f) is not None):
            abiertas.setdefault((calle_normalizada(f.calle), cuadra_de_la_orden(f)), f.arre)

    ordenes: list[OrdenCarga] = []
    avisos: list[str] = [
        f"Fila {f.row_index} (sin dirección): dice {f.estado} y no tiene calle ni chapa — "
        f"completar la dirección, o borrar el {f.estado} si no va"
        for f in filas if _es_renglon_blanco(f) and _es_candidata(f, disparador)]
    vistas: dict[tuple, str] = {}
    for bloque in _bloques(filas):
        marcadas = [f for f in bloque if _es_candidata(f, disparador)]
        if not marcadas:
            continue
        cab = marcadas[0]
        heredar_chapa(marcadas)
        problemas = [f"{f.ident()}: {p}" for f in marcadas for p in _problemas_fila(f)]
        if problemas:
            avisos.append(f"{cab.ident()}: la cuadra no se carga hasta que se corrija — "
                          + "; ".join(problemas))
            continue
        cuadras = {(calle_normalizada(f.calle), f.cuadra) for f in marcadas}
        if len(cuadras) > 1:
            detalle = ", ".join(sorted(f"{c} {q * 100}" for c, q in cuadras))
            avisos.append(f"{cab.ident()}: el bloque mezcla cuadras ({detalle}) — una orden es "
                          f"una calle y una cuadra; separarlas con un renglón en blanco. "
                          f"No se carga hasta que se corrija")
            continue
        cuadra = cuadras.pop()
        if cuadra in abiertas:
            avisos.append(f"{cab.ident()}: esa cuadra ya tiene la orden {abiertas[cuadra]} "
                          f"sin liquidar — no se crea otra; si estos árboles van en esa "
                          f"orden, hay que agregarlos a mano")
            continue
        if cuadra in vistas:
            avisos.append(f"{cab.ident()}: la misma cuadra está en otro bloque ({vistas[cuadra]}) "
                          f"— no se sabe si son una orden o dos. No se carga hasta que se junten")
            ordenes = [o for o in ordenes
                       if (calle_normalizada(o.principal.calle), o.principal.cuadra) != cuadra]
            continue
        vistas[cuadra] = cab.ident()
        ordenes.append(OrdenCarga(filas=marcadas, hoy=hoy))
    return ordenes, avisos


def leer_ordenes_carga(disparador: Optional[str] = DISPARADOR
                       ) -> tuple[list[OrdenCarga], list[str], list[str]]:
    """(órdenes, avisos, problemas_de_estructura). Con problemas, órdenes vacía."""
    all_rows = get_sheet().get_all_values()
    try:
        ordenes, avisos = agrupar_carga(all_rows, disparador, verificadas=armes_verificados())
    except EstructuraCambiada as e:
        return [], [], [f"solapa {SHEET_NAME}: {e}"]
    return ordenes, avisos, []
