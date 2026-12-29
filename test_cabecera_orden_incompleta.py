"""
Tests de la cabecera de la orden en puntuales, agrandar plantera, plantaciones y reposiciones.

    py test_cabecera_orden_incompleta.py

No toca SAP. CONVENCION 1939 (aviso S01376806/26, 29/12/2026 13:36): con SAP muy lento
la pantalla de la orden todavía no mostraba esos campos. El código avisaba, seguía y
grababa: la ARRE 408413896 quedó sin PPU y con fechas 25/12 al 03/01, y la corrida la
contó como OK. Ahora espera la pantalla y, si no aparece, no graba nada.
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

import sap_client as sc

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "_alertas"))
from incidencias import extraer, filtrar_tecnicas  # noqa: E402

sc._pausa = lambda *a, **k: None
logging.disable(logging.CRITICAL)
INI, FIN = "01.12.2026", "31.12.2026"
fallos: list[str] = []


def check(nombre, obtenido, esperado):
    ok = obtenido == esperado
    print(f"  {'OK ' if ok else 'MAL'} {nombre}" + ("" if ok else f": {obtenido!r} != {esperado!r}"))
    if not ok:
        fallos.append(nombre)


class Sesion:
    """`aparece_tras`: cuántos Enter hacen falta para que se vea la cabecera (None = nunca).
    `ignora`: campo cuya escritura no toma. `pisa`: campo que SAP cambia al validar."""

    def __init__(self, aparece_tras=0, ignora=None, pisa=None):
        self.aparece_tras, self.ignora, self.pisa = aparece_tras, ignora, pisa
        self.enters, self.reset = 0, False
        self.valores = {"ILART": "", "GSTRP": "25.12.2026", "GLTRP": "03.01.2027"}

    def findById(self, ident, *a):
        ses = self
        nombre = ident.rsplit("-", 1)[-1]

        class Control:
            MessageType = ""

            @property
            def Text(self):
                return ses.valores.get(nombre, "")

            @Text.setter
            def Text(self, valor):
                if ident.endswith("okcd"):
                    ses.reset = valor == "/n"
                elif nombre != ses.ignora:
                    ses.valores[nombre] = valor

            def sendVKey(self, tecla):
                ses.enters += 1
                if ses.pisa and ses.valores["ILART"]:
                    ses.valores[ses.pisa] = "25.12.2026"

        if "CAUFVD" in ident and (self.aparece_tras is None or self.enters < self.aparece_tras):
            raise Exception("The control could not be found by id.")
        if ident.startswith("wnd[1]"):
            raise Exception("no hay popup")
        return Control()


def correr(**k):
    ses = Sesion(**k)
    try:
        sc._completar_campos_orden(ses, INI, FIN)
        return ses, None
    except Exception as e:
        return ses, e


BIEN = {"ILART": "PPU", "GSTRP": INI, "GLTRP": FIN}

print("1. SAP a velocidad normal: igual que siempre")
ses, exc = correr()
check("no corta", exc, None)
check("campos", ses.valores, BIEN)
check("un solo Enter, el de validar", ses.enters, 1)

print("2. El caso del 29/12: la cabecera aparece recién después de un Enter")
ses, exc = correr(aparece_tras=1)
check("no corta", exc, None)
check("campos", ses.valores, BIEN)

print("3. La cabecera no aparece nunca: no se graba")
ses, exc = correr(aparece_tras=None)
check("corta", isinstance(exc, RuntimeError), True)
check("vuelve al menú principal sin grabar", ses.reset, True)

print("4. SAP no toma un valor, sin dar error")
ses, exc = correr(ignora="GSTRP")
check("corta", isinstance(exc, RuntimeError), True)
check("dice qué campo", "fecha de inicio" in str(exc), True)

print("5. SAP cambia la fecha al validar")
ses, exc = correr(pisa="GSTRP")
check("corta", isinstance(exc, RuntimeError), True)

print("6. Va a Jonathan (Telegram), no al PDF de Guido")
incs = extraer(f"2026-12-29 13:36:11,424 [ERROR] Aviso S01376806/26: ERROR — {exc}")
check("técnica", bool(incs) and len(filtrar_tecnicas(incs, "arbolado")) == len(incs), True)

print("7. Agrandar plantera, plantaciones y reposiciones: lo mismo, con sus valores")
import sap_aceptar_plantaciones as ap  # noqa: E402
import sap_plantaciones as pl  # noqa: E402
import sap_reposiciones as rp  # noqa: E402
for mod, grupo in ((pl, "AR1"), (ap, "AR1"), (rp, "ARR")):
    ses = Sesion()
    mod._completar_cabecera_orden(ses, INI, FIN)
    check(f"{mod.__name__}: campos", ses.valores,
          {"ILART": "MT1", "INGPR": grupo, "VAPLZ": "C14-0001", "GSTRP": INI, "GLTRP": FIN})
    for caso in ({"aparece_tras": None}, {"ignora": "INGPR"}, {"ignora": "VAPLZ"}, {"pisa": "GSTRP"}):
        ses = Sesion(**caso)
        try:
            mod._completar_cabecera_orden(ses, INI, FIN)
            corto = False
        except RuntimeError:
            corto = True
        check(f"{mod.__name__}: {caso} no graba", (corto, ses.reset), (True, True))

print(f"\n{'TODO OK' if not fallos else f'{len(fallos)} FALLO(S)'}")
sys.exit(1 if fallos else 0)
