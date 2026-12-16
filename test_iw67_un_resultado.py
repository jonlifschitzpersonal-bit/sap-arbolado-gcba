# -*- coding: utf-8 -*-
"""
Bajada de reclamos: IW67 con UN solo resultado (16/12/2026, alerta 4e2bd289).

    py test_iw67_un_resultado.py

Cuando la consulta de IW67 trae una sola medida, SAP no muestra la lista: abre
directo el aviso ("Visualizar aviso-MT: Incidente via SUACI"). La bajada de las
09:00 del 16/12 lo tomó como falla y no copió nada. Ahora `leer_lista` corre el
piso de la consulta hacia atrás hasta que SAP muestre la lista; lo de más lo
descarta `seleccionar`. Sin tocar SAP: la consulta es un doble.
"""
from __future__ import annotations

import logging
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
logging.disable(logging.CRITICAL)

import sap_bajada_reclamos as s  # noqa: E402

_ok = _fail = 0


def check(nombre, obtenido, esperado):
    global _ok, _fail
    if obtenido == esperado:
        _ok += 1
        print(f"[OK ] {nombre}")
    else:
        _fail += 1
        print(f"[MAL] {nombre}\n       esperado={esperado!r}  obtenido={obtenido!r}")


TITULO_REAL = "Visualizar aviso-MT: Incidente via SUACI"   # el de la alerta
check("el título real es el salto al aviso", s.es_salto_a_aviso(TITULO_REAL), True)
check("la selección de IW67 no lo es",
      s.es_salto_a_aviso("Visualizar medidas: Selección avisos"), False)
check("la lista de IW67 no lo es", s.es_salto_a_aviso("Visualizar medidas: Lista de medidas"), False)


class Doble:
    """Un solo resultado mientras el piso sea >= `umbral`; después, la lista."""
    def __init__(self, umbral: date):
        self.umbral, self.llamadas = umbral, []

    def __call__(self, d_av, d_mod):
        self.llamadas.append((d_av, d_mod))
        piso = d_mod or d_av
        if piso >= self.umbral:
            raise s.UnSoloResultado(f"pantalla: '{TITULO_REAL}'")
        return ["medida1", "medida2"]


# Caso real: 2ª consulta, aviso desde 01/01/2025, modificado desde 15/12/2026.
d = Doble(umbral=date(2026, 12, 15))
r = s.consultar_ampliando(d, s.DESDE, date(2026, 12, 15))
check("modificado desde 15/12 con un solo resultado: lee la lista igual", r, ["medida1", "medida2"])
check("corre el 'modificado desde' y deja quieta la fecha de aviso",
      d.llamadas, [(s.DESDE, date(2026, 12, 15)), (s.DESDE, date(2026, 12, 14))])

# 1ª consulta (sin "modificado"): se corre la fecha de aviso.
d = Doble(umbral=date(2026, 12, 15))   # el 16 y el 15 traen uno solo
r = s.consultar_ampliando(d, date(2026, 12, 16), None)
check("aviso desde 16/12 con un solo resultado: lee la lista igual", r, ["medida1", "medida2"])
check("corre la fecha de aviso 1, 2, 4 días",
      [a for a, _ in d.llamadas], [date(2026, 12, 16), date(2026, 12, 15), date(2026, 12, 14)])
check("sin 'modificado' sigue sin filtro de modificado", {m for _, m in d.llamadas}, {None})

# Sin salto: una sola consulta, como antes.
d = Doble(umbral=date(2030, 1, 1))
d.umbral = date(2026, 12, 16)
r = s.consultar_ampliando(d, s.DESDE, date(2026, 12, 15))
check("con lista a la primera, una sola consulta", len(d.llamadas), 1)


# Nunca muestra la lista: no se queda en loop, frena como falla.
def siempre_uno(d_av, d_mod):
    raise s.UnSoloResultado("pantalla: x")


try:
    s.consultar_ampliando(siempre_uno, s.DESDE, date(2026, 12, 15))
    check("si nunca hay lista, frena con ListaNoDisponible", "no frenó", "ListaNoDisponible")
except s.ListaNoDisponible:
    check("si nunca hay lista, frena con ListaNoDisponible", "ListaNoDisponible", "ListaNoDisponible")

# Lo que se trae de más lo descarta `seleccionar` (fecha < desde): inocuo.
import bajada_reclamos_drive as drv  # noqa: E402
CDR = "ARBOL: CORTE DE RAICES QUE PRODUCEN ROTU"
vieja = s.Medida(aviso="S1/26", orden="", clase="SU", grupo="ARS", fecha_aviso=date(2026, 3, 1),
                 codigo="", texto_codigo=CDR, descripcion="CALLE 1", modificado=date(2026, 12, 14))
nueva = s.Medida(aviso="S2/26", orden="", clase="SU", grupo="ARS", fecha_aviso=date(2026, 3, 1),
                 codigo="", texto_codigo=CDR, descripcion="CALLE 2", modificado=date(2026, 12, 15))
sel = drv.seleccionar([vieja, nueva], date(2026, 12, 15), set())
check("lo traído de más por ampliar no se copia", [r.aviso for r in sel.nuevos], ["S2/26"])

print(f"\n{_ok} OK, {_fail} MAL")
sys.exit(1 if _fail else 0)
