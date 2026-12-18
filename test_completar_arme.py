# -*- coding: utf-8 -*-
"""Las posiciones agregadas a una orden van también a su ARME (SALGUERO 1225, 18/12/2026).

    py test_completar_arme.py          (no toca SAP ni el Drive)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "_alertas"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import logging                                                         # noqa: E402
import _completar_ordenes as c                                         # noqa: E402
import sap_aceptar_extracciones as s                                   # noqa: E402
from incidencias import extraer, separar_por_canal                     # noqa: E402

c.logger.handlers, c.logger.propagate = [], False      # nada de esto al log real
lineas = []


class Junta(logging.Handler):
    def emit(self, r): lineas.append((r.levelname, r.getMessage()))


c.logger.addHandler(Junta())
c._registrar = lambda *a, **k: None
c._get_session = lambda: type("S", (), {"findById": lambda self, i: type("C", (), {
    "Text": "", "sendVKey": lambda self, k: None})()})()
c.get_sheet_instance = lambda: None
c._ir_a_transaccion = c._confirmar_advertencias = lambda *a, **k: None
c.time = type("T", (), {"sleep": staticmethod(lambda x: None)})
fallos = []


def check(nombre, obtenido, esperado=True):
    ok = obtenido == esperado
    print("[OK ]" if ok else "[MAL]", nombre, "" if ok else f"\n  esperado={esperado!r} obtenido={obtenido!r}")
    if not ok:
        fallos.append(nombre)


FALT = [{"row": 218, "estado": "", "condicion": "segunda posicion", "direccion": "JUSTO 663",
         "especie": "platano", "altura": "28", "U": "AR-PP02", "V": "AR-RP03", "faltan": []}]
UNA, DOS = ["AR-PP01", "AR-RP03"], ["AR-PP01", "AR-RP03", "AR-PP02", "AR-RP03"]


def correr(arre, arme, status="EJEC", falla=False, persiste=True):
    """Corre main() con un SAP de mentira. Devuelve (órdenes completadas, filas marcadas)."""
    lineas.clear()
    sap = {"ARRE1": ("ARRE", "EJEC", list(arre)), "ARME1": ("ARME", status, list(arme))}
    hechas, marcadas = [], []

    def leer(n):
        clase, st, ops = sap[n]
        return {"aufnr": n, "clase": clase, "status": st,
                "operaciones": [(i, k, "1") for i, k in enumerate(ops)]}

    def completar(ses, n, falt, aviso=""):
        if falla and n == "ARME1":
            raise RuntimeError("no se pudo completar la ampliacion")
        hechas.append(n)
        if persiste or n == "ARRE1":
            sap[n][2].extend(f[k] for f in falt for k in ("U", "V"))
    c._leer_casos_incompletos = lambda: [{"aviso": "S01338517/26", "orden": "ARRE1", "arme": "ARME1",
                                          "faltantes": FALT}]
    c.status_usuario_orden = lambda ses: "EJEC"
    c._contar_filas_oper_de_orden = lambda ses, o: len(sap[o][2])
    c.verificar_posiciones_agregadas = lambda ses, o, n: sap[o][2]
    c._marcar_filas_prog = lambda sh, filas, o, a: marcadas.extend(f["row"] for f in filas)
    c.completar_orden, s.leer_arme = completar, leer
    s.salir_sin_grabar = lambda ses: hechas.append("SALIR")
    sys.argv = ["x"]
    c.main()
    return hechas, marcadas


def errores():
    return [m for n, m in lineas if n == "ERROR"]


check("camino normal: la orden y el ARME", correr(UNA, UNA), (["ARRE1", "ARME1"], [218]))
check("... sin errores", errores(), [])
check("el ARME ya las tenía (a mano): no se repiten", (correr(UNA, DOS), errores()), ((["ARRE1"], [218]), []))
check("ARME ya aceptado: no se toca ninguno de los dos", correr(UNA, UNA, status="ACEP"), ([], []))
m_cerrado = next(m for n, m in lineas if n == "WARNING")
check("ARME distinto de la orden: no se adivina y avisa",
      (correr(UNA, ["AR-PP01"]), len(errores())), ((["ARRE1"], [218]), 1))
check("falla el ARME: sale sin grabar, la fila queda anotada (no se duplica en la orden)",
      (correr(UNA, UNA, falla=True), len(errores())), ((["ARRE1", "SALIR"], [218]), 1))
m_falla = errores()[0]
correr(UNA, UNA, persiste=False)
check("el ARME no grabó: la relectura lo detecta", "al releer el ARME" in errores()[0])
check("ARME sin leer: no se toca nada", (correr(UNA, []), len(errores())), (([], []), 1))

for nombre, nivel, m, esp in (("ARME cerrado: PDF de Guido", "WARNING", m_cerrado, (0, 1)),
                              ("falla en el ARME: Telegram", "ERROR", m_falla, (1, 0))):
    tec, oper = separar_por_canal(extraer(f"2026-12-18 13:20:00,000 [{nivel}] {m}"), "puntuales")
    check(nombre, (len(tec), len(oper)), esp)

print("TODO OK" if not fallos else f"FALLARON: {fallos}")
sys.exit(1 if fallos else 0)
