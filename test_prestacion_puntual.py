"""
ESTADO 'Cambiar prestacion y aceptado': a poda (6.06 / ARP) antes de crear la orden.

    py test_prestacion_puntual.py

No toca SAP ni el Drive: simula `leer_aviso` y `derivar`.
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "_alertas"))
logging.disable(logging.CRITICAL)

import sap_intervencion as si                                           # noqa: E402
import sap_prestacion_puntual as pp                                     # noqa: E402
import main                                                             # noqa: E402
import main_puntuales_aceptados as mpa                                  # noqa: E402
from drive_client import Aviso, Posicion                                # noqa: E402
from incidencias import extraer, filtrar_tecnicas                       # noqa: E402

fallos = 0


def check(nombre, obtenido, esperado):
    global fallos
    ok = obtenido == esperado
    fallos += not ok
    print(f"  {'OK  ' if ok else 'FAIL'} {nombre}"
          + ("" if ok else f"\n       esperado={esperado!r}\n       obtenido={obtenido!r}"))


AV = Aviso("S01344868/26", [Posicion(
    row_index=245, aviso="S01344868/26", especie="fresno", altura="12", clave_poda="AR-PP01",
    clave_retiro="AR-RP01", condicion="Cambiar prestacion y aceptado", estado="INIC",
    direccion="REPUBLICA DE ESLOVENIA 1985")])
EXT = [("6", "6.11", "ARBOL: SOLICITUD DE EXTRACCION")]
derivados = []


def correr(derivar=None, **kw):
    """(resultado | excepción, veces que se llamó a derivar)"""
    derivados.clear()
    base = dict(aviso=AV.numero, status_usr="INIC", status_sis="MEAB", grupo_planif="AR1",
                prestaciones=EXT)
    si.leer_aviso = lambda a, s=None: si.EstadoAviso(**{**base, **kw})

    def _derivar(aviso, prestacion, ident="", session=None, origenes=()):
        derivados.append((aviso, prestacion, "6.11" in origenes))
        if derivar:
            raise derivar
        return "derivado"
    si.derivar = _derivar
    try:
        return pp.cambiar_a_poda(AV, session=object()), len(derivados)
    except Exception as e:
        return e, len(derivados)


print("--- cuándo se cambia ---")
check("6.11 extracción -> se deriva a 6.06", correr(), ("derivado", 1))
check("... con las prestaciones de arbolado como origen", derivados, [(AV.numero, "6.06", True)])
check("la poda va con grupo ARP", si.GRUPO_PLANIF_POR_PRESTACION["6.06"], "ARP")
check("intervención sigue con sus orígenes de siempre", si.PRESTACIONES_ORIGEN, ("6.13", "6.02", "6.12"))

print("\n--- cuándo NO se toca, y a qué canal va ---")


def canal(e) -> str:
    """Como lo loguea el main: los tres tipos de dato en WARNING, lo demás en ERROR."""
    dato = isinstance(e, (pp.OrdenYaExiste, pp.AvisoCerradoEnSap, pp.PrestacionNoSeCambia))
    linea = f"[WARNING] {e}" if dato else f"[ERROR] Aviso {AV.numero}: {e}"
    incs = extraer("2026-12-18 13:02:28,490 " + linea)
    if not incs:
        return "nadie"
    return "telegram" if filtrar_tecnicas(incs, "puntuales") else "pdf"


for nombre, kw, tipo, destino in (
    ("ya tiene orden", dict(orden="408400000"), pp.OrdenYaExiste, "pdf"),
    ("está cancelado", dict(status_usr="CANC"), pp.AvisoCerradoEnSap, "pdf"),
    ("dos prestaciones", dict(prestaciones=EXT * 2), pp.PrestacionNoSeCambia, "pdf"),
    ("no es de arbolado", dict(prestaciones=[("3", "3.01", "VEREDAS")]), pp.PrestacionNoSeCambia, "pdf"),
    ("no se pudo leer", dict(prestaciones=[]), pp.SapRechazaOrden, "telegram"),
    ("SAP no grabó", dict(derivar=si.FallaSap("S01344868/26: SAP no grabó: error")), pp.SapRechazaOrden, "telegram"),
):
    e, n = correr(**kw)
    check(f"{nombre}: {tipo.__name__}", type(e), tipo)
    check(f"{nombre}: llamadas a derivar", n, 1 if "derivar" in kw else 0)
    check(f"{nombre}: canal", canal(e), destino)
    if destino == "pdf":
        inc = extraer(f"2026-12-18 13:02:28,490 [WARNING] {e}")[0]
        check(f"{nombre}: caso identificado", AV.numero in inc.ident and "ESLOVENIA" in inc.ident, True)

print("\n--- el orden: primero la prestación, después la orden; si falla, no hay orden ---")
import sap_puntuales_aceptados as spa                                   # noqa: E402
pasos = []
pp.cambiar_a_poda = lambda a: pasos.append("prestacion")


def _arre(*a):
    pasos.append("orden")
    raise RuntimeError("corte del test")


spa.crear_arre = _arre
AV.posiciones[0].mes_liquidacion = "diciembre"
for cond, esperado in (("Cambiar prestacion y aceptado", ["prestacion", "orden"]), ("Aceptado", ["orden"])):
    pasos.clear()
    AV.posiciones[0].condicion = cond
    try:
        mpa.procesar_aviso(AV, None)
    except RuntimeError:
        pass
    check(f"aceptados, '{cond}'", pasos, esperado)

main.leer_avisos_pendientes = lambda **k: [AV]
main.get_sheet_instance = lambda: None
main.registrar_corrida = lambda **k: "x"
main.configurar_logging = lambda: None
main._cargar_skip = lambda: set()
main.procesar_iw22 = _arre
sys.argv = ["main.py"]
for cond, falla, esperado in (("Cambiar prestacion y aceptado", None, ["prestacion", "orden"]),
                              ("Cambiar prestacion y aceptado", pp.PrestacionNoSeCambia("x"), ["prestacion"]),
                              ("Aceptado", None, ["orden"])):
    pasos.clear()
    AV.posiciones[0].condicion = cond

    def _cambiar(a, falla=falla):
        pasos.append("prestacion")
        if falla:
            raise falla
    main.cambiar_a_poda = _cambiar
    main.main()
    check(f"puntuales, '{cond}'{' que no se puede' if falla else ''}", pasos, esperado)

print(f"\n{'TODO OK' if not fallos else f'{fallos} FALLOS'}")
sys.exit(1 if fallos else 0)
