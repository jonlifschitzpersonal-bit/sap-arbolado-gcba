"""
Tests del flujo "Emergencias de poda" (lado Drive y armado de la orden).

    py test_emergencias_poda.py

No toca SAP ni el Sheet: usa filas en memoria y un doble de la hoja de gspread.
Fija el paso a paso de Alexis (videollamada 15/12/2026): una orden por fila, con
mes de liquidación de cualquier mes; 0010 = clave modelo (poda), 0020 = clave
modelo RP (retiro); título calle + chapa + ubicación + " - EME PODA"; las filas
con reclamo o a medias NO se cargan (pregunta abierta a Alexis).
"""
from __future__ import annotations

import sys
from datetime import date

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

import emergencias_poda_client as c
from poda_lineal_client import periodo_de

fallos: list[str] = []


def check(nombre, obtenido, esperado):
    ok = obtenido == esperado
    print(f"  {'OK ' if ok else 'MAL'} {nombre}" + ("" if ok else f": {obtenido!r} != {esperado!r}"))
    if not ok:
        fallos.append(nombre)


# Layout real de la solapa EMERGENCIAS PODA (fila 2, leído el 15/12/2026). Ojo:
# "clave modelo" (W) y "Clave Modelo" (Z) normalizan igual.
HDR = ["", "Calle", "Chapa", "Ubicación", "ARRE", "ARME", "Estado SAP", "Inspector",
       "Fecha", "Especie", "Altura", "DAP", "A", "BC", "EI", "E", "RT", "RC", "RF",
       "Total", "Observaciones", "Mes de Liquidación", "clave modelo", "Clave modelo RP",
       "Tipo de poda", "Clave Modelo"]
IDX = {h: i for i, h in enumerate(HDR) if h}


def fila(calle, chapa="", ubic="", mes="DICIEMBRE", w="AR-P108", x="AR-RP01",
         especie="Fresno", altura="7", dap="25", arre="", arme="", estado=""):
    r = [""] * len(HDR)
    for h, v in (("Calle", calle), ("Chapa", chapa), ("Ubicación", ubic), ("ARRE", arre),
                 ("ARME", arme), ("Estado SAP", estado), ("Especie", especie),
                 ("Altura", altura), ("DAP", dap), ("Mes de Liquidación", mes),
                 ("clave modelo", w), ("Clave modelo RP", x)):
        r[IDX[h]] = v
    return r


def hoja(*filas):
    return [["", "RELEVAMIENTO"] + [""] * (len(HDR) - 2), list(HDR)] + [list(f) for f in filas]


print("\n1. columnas por nombre (con el 'clave modelo' repetido)")
cols = c.resolver_columnas(HDR)
check("calle", cols["calle"], 1)
check("mes", cols["mes"], 21)
check("clave de poda = W, anclada a 'Clave modelo RP' (no la Z)", cols["clave_poda"], 22)
check("clave de retiro = X", cols["clave_retiro"], 23)
for roto, que in ((HDR[:5], "falta header"),
                  (HDR[:22] + ["Tipo de poda", "Clave modelo RP"], "W no está junto a la X"),
                  (HDR + ["Estado SAP"], "header repetido")):
    try:
        c.resolver_columnas(roto)
        check(f"frena con {que}", "no frenó", "EstructuraCambiada")
    except c.EstructuraCambiada:
        check(f"frena con {que}", "EstructuraCambiada", "EstructuraCambiada")


print("\n2. filtro")
filas, avisos = c.filtrar(hoja(
    fila("Vuelta de Obligado 1171 LA2", arre="408407324", arme="408407325", estado="REOK"),
    fila("Julian Alvarez 1205"),
    fila("Silvio Ruggieri", "2944", "LA1", w="AR-P109"),
    fila("Sin mes", mes=""),
    fila("PODA DE UN ARBOL EN ALTURA", "S00436606/26", arre="408313285", estado="OPER", mes="OCTUBRE"),
    fila("DEL LIBERTADOR AV. 4777", "S00252337/26", estado="OPER", mes="OCTUBRE"),
    fila("Charcas", "4121", arre="408000001"),
    fila("Gorriti", "100", estado="OPER"),
    fila("Mes raro", mes="dic"),
    fila("Sin clave", w=""),
    fila("Formula rota", x="#N/A"),
    fila("Sin poda", w="-"),
    fila("Altura texto", altura="x"),
    fila("Sin datos del arbol", especie="", altura="", dap=""),
    fila("Mes anterior", mes="noviembre"),
))
check("se cargan: sin orden, con mes válido y claves", [f.calle for f in filas],
      ["Julian Alvarez 1205", "Silvio Ruggieri", "Sin datos del arbol", "Mes anterior"])
check("la ya REOK y la sin mes no avisan", any("Vuelta de Obligado" in a or "Sin mes" in a
                                               for a in avisos), False)
esperados = {
    "S00436606/26": "número de reclamo",       # con reclamo (pregunta a Alexis)
    "S00252337/26": "número de reclamo",
    "Charcas": "no el ARME",                   # ARRE sin ARME
    "Gorriti": "sin anotar la orden",          # Estado sin ARRE
    "Mes raro": "no es un mes",
    "Sin clave": "falta la clave modelo (poda)",
    "Formula rota": "clave modelo RP (retiro)",
    "Sin poda": "falta la clave modelo (poda)",
    "Altura texto": "no es un número",
}
for dato, texto in esperados.items():
    check(f"aviso de {dato}", any(dato in a and texto in a for a in avisos), True)
check("cada aviso identifica el caso con la dirección, no sólo la fila",
      all(a.startswith("Fila ") and "(" in a.split(":")[0] for a in avisos), True)


print("\n3. armado de la orden")
f = next(f for f in filas if f.calle == "Silvio Ruggieri")
check("título = calle + chapa + ubicación", f.titulo_base(), "Silvio Ruggieri 2944 LA1")
check("operaciones: poda y después retiro", f.operaciones(), ["AR-P109", "AR-RP01"])
check("período del mes de liquidación", f.periodo(), periodo_de("DICIEMBRE"))
g = next(f for f in filas if f.calle == "Mes anterior")
check("noviembre cuenta (mes anterior)", g.periodo()[2][:2], "11")
check("enero con diciembre: el diciembre pasado",
      periodo_de("diciembre", hoy=date(2027, 1, 10)), ("01.12.2026", "31.12.2026", "12/2026"))
check("es_numero", [c.es_numero(x) for x in ("16", "16,5", "7.5", "x", "", "16 m")],
      [True, True, True, False, False, False])


print("\n4. escritura por contenido")


class HojaFalsa:
    def __init__(self, rows):
        self.rows = [list(r) for r in rows]

    def get_all_values(self):
        return [list(r) for r in self.rows]

    def batch_update(self, cambios):
        from gspread.utils import a1_to_rowcol
        for ch in cambios:
            r, col = a1_to_rowcol(ch["range"])
            while len(self.rows[r - 1]) < col:
                self.rows[r - 1].append("")
            self.rows[r - 1][col - 1] = ch["values"][0][0]


filas_hoja = hoja(fila("Julian Alvarez 1205"), fila("Godoy Cruz 1724 LA1", w="AR-P109"))
leidas, _ = c.filtrar(filas_hoja)
h = HojaFalsa(filas_hoja)
h.rows.insert(2, fila("Fila nueva insertada arriba"))         # movieron las filas
ok = c.escribir(h, leidas[1], "408500001", "408500002", "REOK")
check("escribe aunque la fila se haya movido", ok, True)
check("en la fila correcta (Godoy Cruz)", (h.rows[4][IDX["Calle"]], h.rows[4][IDX["ARRE"]],
                                           h.rows[4][IDX["ARME"]], h.rows[4][IDX["Estado SAP"]]),
      ("Godoy Cruz 1724 LA1", "408500001", "408500002", "REOK"))
check("no toca la otra", h.rows[3][IDX["ARRE"]], "")
h2 = HojaFalsa(hoja(fila("Julian Alvarez 1205"), fila("Julian Alvarez 1205")))
check("dos candidatas iguales y la fila no encaja: no escribe",
      c.escribir(h2, c.FilaEmergencia(99, "Julian Alvarez 1205", "", "", "", "", "", "",
                                      "", "", "DICIEMBRE", "AR-P108", "AR-RP01"),
                 "408500003", None, None), False)


print("\nrelectura de la Ampliación (SAP formatea altura y DAP)")
from sap_emergencias_poda import mismo_valor_ampliacion as mv
check("'7' se relee '7,000' (15/12/2026)", mv("7,000", "7"), True)
check("'7,5' se relee '7,500'", mv("7,500", "7,5"), True)
check("número distinto sigue frenando", mv("8,000", "7"), False)
check("especie: texto exacto", (mv("FRESNO", "Fresno"), mv("Fresno", "Tilo")), (True, False))


print()
if fallos:
    print(f"FALLARON {len(fallos)}: {fallos}")
    sys.exit(1)
print("Todos los tests OK")
