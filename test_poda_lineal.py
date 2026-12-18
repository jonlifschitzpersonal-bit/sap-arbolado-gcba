"""
Tests del flujo "Poda lineal" (lado Drive y armado de la orden).

    py test_poda_lineal.py

No toca SAP ni el Sheet: usa filas en memoria y un doble de la hoja de gspread.
Fija el paso a paso de Guido (videollamada 11/12/2026) y lo que se vio en las
órdenes manuales (13/12/2026): una orden por calle + cuadra, AE y después AF,
Destinatario = chapa sólo en las de poda, título con la 1ª fila.
"""
from __future__ import annotations

import sys
from datetime import date

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

import poda_lineal_client as c

fallos: list[str] = []


def check(nombre, obtenido, esperado):
    ok = obtenido == esperado
    print(f"  {'OK ' if ok else 'MAL'} {nombre}" + ("" if ok else f": {obtenido!r} != {esperado!r}"))
    if not ok:
        fallos.append(nombre)


# Layout real de la solapa PODA (13/12/2026), con columnas de relleno: el flujo
# tiene que encontrar cada una por nombre, no por posición.
HDR = ["aviso", "Calle", "Chapa", "Ubicación", "ARRE", "ARME", "Estado SAP",
       "Especie", "Observaciones", "Mes de Liquidación", "clave modelo", "Clave modelo RP",
       "Observaciones"]
IDX = {h: i for i, h in enumerate(HDR) if h != "Observaciones"}


def fila(calle, chapa, ae, af, mes="Noviembre", aviso="", arre="", arme="", estado=""):
    r = [""] * len(HDR)
    for h, v in (("aviso", aviso), ("Calle", calle), ("Chapa", chapa), ("ARRE", arre),
                 ("ARME", arme), ("Estado SAP", estado), ("Mes de Liquidación", mes),
                 ("clave modelo", ae), ("Clave modelo RP", af)):
        r[IDX[h]] = v
    return r


def hoja(*filas):
    return [[""] * len(HDR), list(HDR)] + [list(f) for f in filas]


print("\n1. columnas por nombre")
cols = c.resolver_columnas(HDR)
check("calle por nombre", cols["calle"], 1)
check("mes por nombre (no por posición fija Z)", cols["mes"], 9)
check("AE/AF por nombre", (cols["clave_poda"], cols["clave_retiro"]), (10, 11))
for roto, que in ((["aviso", "Calle"], "falta header"),
                  (HDR[:10] + ["clave modelo", "clave modelo", "Clave modelo RP"], "header repetido")):
    try:
        c.resolver_columnas(roto)
        check(f"frena: {que}", "no frenó", "frena")
    except c.EstructuraCambiada:
        check(f"frena: {que}", "frena", "frena")
# Observaciones repetida NO frena: el flujo no la usa.
check("Observaciones repetida no molesta", "calle" in c.resolver_columnas(HDR), True)

print("\n2. agrupado por calle + cuadra (el ejemplo del video: Cnel Díaz 1800)")
rows = hoja(
    fila("CNEL DIAZ", "1800", "-", "AR-RP01", mes=""),          # cabecera de cuadra
    fila("Cnel Diaz", "1876", "AR-P109", "AR-RP01"),
    fila("Cnel Diaz", "1876", "AR-P111", "AR-RP03"),
    fila("Cnel Diaz", "1862", "AR-P112", "AR-RP03"),
    fila("Cnel  Díaz", "1806", "AR-P112", "AR-RP03"),          # tilde y doble espacio
    fila("Cnel Diaz", "1910", "AR-P107", "AR-RP01"),           # otra cuadra
    fila("Av. Figueroa Alcorta", "3499", "AR-P112", "AR-RP03"),
    fila("Figueroa Alcorta", "3401", "AR-P109", "AR-RP01"),    # 'Av.' no separa
    fila("Cnel Diaz", "1840", "AR-P108", "AR-RP01", mes="Diciembre"),  # otro mes
)
ordenes, avisos = c.agrupar(rows)
check("sin avisos", avisos, [])
titulos = [o.titulo_base() for o in ordenes]
check("4 órdenes", titulos, ["Cnel Diaz 1800", "Cnel Diaz 1900", "Av. Figueroa Alcorta 3400",
                             "Cnel Diaz 1800"])
o = ordenes[0]
check("cuadra 18 noviembre = 4 árboles", [f.chapa for f in o.filas], ["1876", "1876", "1862", "1806"])
check("operaciones: todas las AE y después todas las AF", o.operaciones(),
      ["AR-P109", "AR-P111", "AR-P112", "AR-P112", "AR-RP01", "AR-RP03", "AR-RP03", "AR-RP03"])
check("la cabecera '-' no entra", any(f.chapa == "1800" for f in o.filas), False)
check("Figueroa con y sin 'Av.' van juntas", len(ordenes[2].filas), 2)

print("\n3. lo que no se carga va al informe con el dato del caso")
rows = hoja(
    fila("Juncal", "3131", "AR-P112", "AR-RP03", aviso="S00489800/26"),
    fila("Juncal", "3140", "", "AR-RP03"),
    fila("Juncal", "3150", "AR-P112", ""),
    fila("RUFINO ELIZALDE y castilla", "", "AR-P110", "AR-RP02"),
    fila("Gorriti", "590060a", "AR-P110", "AR-RP02"),
    fila("Gorriti", "5900", "AR-P110", "AR-RP02", mes="Novembre"),
    fila("Thames", "1547", "AR-P312", "AR-RP03", arre="408386185"),   # ya cargada
    fila("Thames", "1590", "AR-P112", "AR-RP03"),                     # misma cuadra y mes
    fila("Thames", "1590", "AR-P112", "AR-RP03", mes=""),             # sin mes: no es candidata
)
ordenes, avisos = c.agrupar(rows)
check("ninguna orden", ordenes, [])
check("7 avisos", len(avisos), 7)
check("con aviso: lo dice y no inventa", "trae el aviso S00489800/26" in avisos[0], True)
check("AE vacía", "falta la clave modelo (col de poda)" in avisos[1], True)
check("AF vacía", "falta la clave modelo RP (retiro)" in avisos[2], True)
check("chapa vacía", "la chapa \"\" no es un número" in avisos[3], True)
check("chapa sucia", "la chapa \"590060a\" no es un número" in avisos[4], True)
check("mes ilegible", "\"Novembre\", que no es un mes" in avisos[5] if len(avisos) > 5 else False, True)
check("cuadra ya cargada ese mes (anti-duplicado)",
      any("Thames 1590" in a and "ya tiene la orden 408386185" in a for a in avisos), True)
rows =hoja(fila("Thames", "1547", "AR-P312", "AR-RP03", arre="408386185"),
            fila("Thames", "1590", "AR-P112", "AR-RP03"))
ordenes, avisos = c.agrupar(rows)
check("cuadra 15 de Thames ya tiene orden ese mes -> no se crea otra", ordenes, [])
check("y se avisa con el nº de orden", "ya tiene la orden 408386185 de Noviembre" in avisos[0], True)
check("los avisos identifican por dirección, no sólo por fila", avisos[0].startswith("Fila 4 (Thames 1590)"), True)
rows = hoja(fila("Thames", "1547", "AR-P312", "AR-RP03", arre="408386185", mes="Octubre"),
            fila("Thames", "1590", "AR-P112", "AR-RP03"))
check("otro mes no bloquea", len(c.agrupar(rows)[0]), 1)
check("ninguna fila ya cargada vuelve a entrar",
      c.agrupar(hoja(fila("Thames", "1590", "AR-P112", "AR-RP03", arre="1", arme="2")))[0], [])

o_, av_ = c.agrupar(hoja(fila("Nicaragua", "5826", "AR-P111", "AR-RP03", estado="REOK")))
check("Estado SAP sin ARRE (cargada a mano) no se vuelve a cargar", o_, [])
check("y se avisa pidiendo el nº de orden", "dice REOK pero la col ARRE está vacía" in av_[0], True)

print("\n4. título, período y memoria")
o = c.agrupar(hoja(fila("Cnel Diaz", "1876", "AR-P109", "AR-RP01"),
                   fila("Cnel Diaz", "1870", "AR-P209", "AR-RP01")))[0][0]
check("título = calle + cuadra de 100 en 100, no la chapa (Alexis, 17/12/2026)",
      o.titulo_base(), "Cnel Diaz 1800")
check("el caso real: Zabala 2278 -> Zabala 2200",
      c.agrupar(hoja(fila("Zabala", "2278", "AR-P212", "AR-RP03")))[0][0].titulo_base(),
      "Zabala 2200")
costanera, av_c = c.agrupar(hoja(
    fila("Av. Costanera Rafael Obligado 1055", "7", "AR-P212", "AR-RP03"),
    fila("Av. Costanera Rafael Obligado 1055", "31/12/1899", "AR-P312", "AR-RP03"),
    fila("Av. Costanera Rafael Obligado 1055", "", "AR-P112", "AR-RP03")))
check("sin numeración: una sola orden con todos los árboles, aunque la chapa sea una fecha",
      ([len(o.filas) for o in costanera], av_c), ([3], []))
check("y el título va con la altura de la dirección redondeada (Alexis, 17/12/2026)",
      costanera[0].titulo_base(), "Av. Costanera Rafael Obligado 1000")
check("y la altura (destinatario) de cada poda también",
      [f.destinatario for f in costanera[0].filas], ["1000", "1000", "1000"])
check("chapa < 100 en una calle sin altura propia queda como viene",
      c.agrupar(hoja(fila("Zabala", "7", "AR-P212", "AR-RP03")))[0][0].titulo_base(),
      "Zabala 7")
check("el destinatario sigue siendo la chapa de cada árbol",
      [f.chapa for f in o.filas], ["1876", "1870"])
check("período noviembre", c.periodo_de("Noviembre", date(2026, 12, 13)),
      ("01.11.2026", "30.11.2026", "11/2026"))
check("en enero, diciembre es del año anterior", c.periodo_de("diciembre", date(2027, 1, 5)),
      ("01.12.2026", "31.12.2026", "12/2026"))
check("clave de memoria estable", o.clave_registro(), "noviembre :: cnel diaz :: 18")
try:
    c.periodo_de("Cancelado")
    check("mes inválido levanta", "no", "sí")
except ValueError:
    check("mes inválido levanta", "sí", "sí")

print("\n5. motor: operaciones y Cl.actv.PM")
try:
    import sap_poda_lineal as sap
    check("destinatario = chapa sólo en las de poda", sap.operaciones_de(o),
          [("AR-P109", "1876"), ("AR-P209", "1870"), ("AR-RP01", ""), ("AR-RP01", "")])
    check("V26 en 2026", sap.cl_actv_pm("11/2026"), "V26")
    try:
        sap.cl_actv_pm("05/2027")
        check("2027 sin código frena", "no frenó", "frena")
    except sap.OrdenNoCreada:
        check("2027 sin código frena", "frena", "frena")
except ImportError as e:            # sin win32com no se puede importar el motor
    print(f"  (salteado: {e})")


print("\n6. escritura al Drive por contenido")


class HojaFalsa:
    def __init__(self, rows):
        self.rows = [list(r) for r in rows]

    def get_all_values(self):
        return [list(r) for r in self.rows]

    def batch_update(self, updates):
        from gspread.utils import a1_to_rowcol
        for u in updates:
            r, col = a1_to_rowcol(u["range"])
            fila_ = self.rows[r - 1]
            while len(fila_) < col:
                fila_.append("")
            fila_[col - 1] = u["values"][0][0]


rows = hoja(fila("Cnel Diaz", "1806", "AR-P112", "AR-RP03"),
            fila("Cnel Diaz", "1806", "AR-P112", "AR-RP03"))     # dos árboles iguales
h = HojaFalsa(rows)
o = c.agrupar(rows)[0][0]
check("escribe ARRE en los dos árboles iguales", c.escribir(h, o, "408400001", None, None), [])
check("ARRE en ambas filas", [h.rows[2][IDX["ARRE"]], h.rows[3][IDX["ARRE"]]], ["408400001"] * 2)
check("ARME + REOK", c.escribir(h, o, "408400001", "408400002", c.ESTADO_FINAL), [])
check("estado final", [h.rows[2][IDX["Estado SAP"]], h.rows[3][IDX["ARME"]]], ["REOK", "408400002"])

rows = hoja(fila("Cnel Diaz", "1876", "AR-P109", "AR-RP01"))
o = c.agrupar(rows)[0][0]
movida = hoja(fila("Otra", "1", "AR-P1", "AR-RP1"), fila("Cnel Diaz", "1876", "AR-P109", "AR-RP01"))
h = HojaFalsa(movida)
check("fila movida: se reubica por contenido", c.escribir(h, o, "408400003", None, None), [])
check("y escribe en la fila nueva, no en la vieja",
      (h.rows[2][IDX["ARRE"]], h.rows[3][IDX["ARRE"]]), ("", "408400003"))
h = HojaFalsa(hoja(fila("Cnel Diaz", "1876", "AR-P999", "AR-RP01")))
check("si no la encuentra, no escribe en otra", c.escribir(h, o, "408400004", None, None),
      ["Fila 3 (Cnel Diaz 1876)"])

print("\n7. aviso de la primera orden (para que Guido la revise)")
import tempfile
from pathlib import Path
import main_poda_lineal as mp

tmp = Path(tempfile.mkdtemp())
mp.PRIMERA_ORDEN_AVISADA = tmp / "avisada.txt"
enviados = []
reg = {"a": {"arre": "408400010", "arme": "", "fecha": "2027-04-01T15:31:00", "filas": [5]}}
check("orden a medias (sin ARME): no avisa", mp.avisar_primera_orden(reg, lambda t: enviados.append(t) or True), False)
reg["b"] = {"arre": "408400001", "arme": "408400002", "fecha": "2027-04-01T15:35:00",
            "filas": [1027, 1046], "titulo": "Cnel Diaz 1876 - PODA LINEAL"}
check("Telegram falla: no marca (reintenta)", mp.avisar_primera_orden(reg, lambda t: False), False)
check("sin marca todavía", mp.PRIMERA_ORDEN_AVISADA.exists(), False)
check("avisa la primera completa", mp.avisar_primera_orden(reg, lambda t: enviados.append(t) or True), True)
check("con ARRE y ARME en el texto", "408400001" in enviados[-1] and "408400002" in enviados[-1], True)
check("no arranca con ícono de problema (no va al diagnosticador)", enviados[-1][0], "🌳")
check("una sola vez", mp.avisar_primera_orden(reg, lambda t: enviados.append(t) or True), False)
check("se mandó un solo mensaje", len(enviados), 1)

print("\n8. marcar operaciones para la Ampliación con scroll (15/12/2026)")
import sap_poda_lineal as sp

sp._pausa = lambda *_a, **_k: None


class _Fila:
    def __init__(self, tabla, i):
        self._t, self._i = tabla, i

    @property
    def Selected(self):
        return self._i in self._t.marcadas

    @Selected.setter
    def Selected(self, v):
        if v:
            self._t.marcadas.add(self._i)


class _Scroll:
    def __init__(self, maximo):
        self.Position, self.Maximum = 0, maximo


class TablaOperFalsa:
    """Como la de IW31: 22 filas a la vista; GetAbsoluteRow fuera de la vista
    tira 'The method got an invalid argument' (lo que pasó con la operación 23)."""
    VisibleRowCount = 22

    def __init__(self, total):
        self.marcadas: set[int] = set()
        self.VerticalScrollbar = _Scroll(total)

    def GetAbsoluteRow(self, i):
        base = self.VerticalScrollbar.Position
        if not base <= i < base + self.VisibleRowCount:
            raise Exception((-2147352567, "Ocurrió una excepción.",
                             (613, "SAP Frontend Server", "The method got an invalid argument.")))
        return _Fila(self, i)


class SesionFalsa:
    def __init__(self, tabla):
        self.tabla = tabla

    def findById(self, _id):
        return self.tabla


t = TablaOperFalsa(56)
try:
    sp.marcar_operaciones(SesionFalsa(t), 28)          # caso real: 28 árboles, 56 operaciones
    check("28 de poda en una tabla de 22 filas: no corta", True, True)
except Exception as e:
    check("28 de poda en una tabla de 22 filas: no corta", repr(e), "sin error")
check("quedan marcadas exactamente las 28 de poda", sorted(t.marcadas), list(range(28)))
check("y vuelve al principio de la tabla", t.VerticalScrollbar.Position, 0)


class TablaQueDesmarca(TablaOperFalsa):
    """Si el scroll de SAP perdiera las marcas, tiene que cortar, no seguir."""
    def __init__(self, total):
        super().__init__(total)
        self.VerticalScrollbar = self

    @property
    def Position(self):
        return getattr(self, "_pos", 0)

    @Position.setter
    def Position(self, v):
        self._pos = v
        self.marcadas.clear()

    Maximum = 56


try:
    sp.marcar_operaciones(SesionFalsa(TablaQueDesmarca(56)), 28)
    check("si el scroll desmarca, corta", "no cortó", "corta")
except RuntimeError as e:
    check("si el scroll desmarca, corta", "no quedaron marcadas" in str(e), True)

print("\n9. relectura de la tabla Oper cuando no scrollea (ARME 408409467, 18/12/2026)")


class _Texto:
    def __init__(self, t):
        self.Text = t


class TablaLectura:
    """56 operaciones, 22 a la vista. Ignora los primeros `trabada` pedidos de scroll."""
    VisibleRowCount, Maximum = 22, 34

    def __init__(self, ops, trabada=0):
        self.ops, self.trabada, self._pos = ops, trabada, 0
        self.VerticalScrollbar = self

    @property
    def Position(self):
        return self._pos

    @Position.setter
    def Position(self, v):
        if v and self.trabada > 0:
            self.trabada -= 1
        else:
            self._pos = v

    def GetCell(self, r, c):
        return _Texto(self.ops[self._pos + r][c])


OPS56 = [("AR-P112", "1000")] * 28 + [("AR-RP03", "")] * 28
_orig = (sp._ir_a_pestana_oper, sp.columnas_oper, sp._texto_sap, sp._leer_orden_una_vez)
sp._ir_a_pestana_oper = lambda s: None
sp.columnas_oper = lambda t: {"clave": 0, "destinatario": 1}
sp._texto_sap = lambda s: "[] ''"
check("scrollea bien: lee las 56", sp.leer_operaciones(SesionFalsa(TablaLectura(OPS56))), OPS56)
check("un scroll perdido se reintenta", sp.leer_operaciones(SesionFalsa(TablaLectura(OPS56, 1))), OPS56)
try:
    check("si no scrollea nunca, levanta", len(sp.leer_operaciones(SesionFalsa(TablaLectura(OPS56, 10**6)))), "LecturaIncompleta")
except sp.LecturaIncompleta as e:
    check("si no scrollea nunca, levanta", "22 operaciones" in str(e), True)

COST = [fila("Av. Costanera Rafael Obligado 1055", str(i + 1), "AR-P112", "AR-RP03", mes="Diciembre")
        for i in range(28)]
o28 = c.agrupar(hoja(*COST))[0][0]
PERIODO = o28.periodo()[2]


def arme_leido(ops, **extra):
    return {"aufnr": "408409467", "clase": "ARME", "titulo": "Av. Costanera Rafael Oblig - PODA LINEAL",
            "status": "ACEP", "ingpr": "AR3", "ilart": sp.cl_actv_pm(PERIODO), "operaciones": ops,
            "stort": "0022", "beber": "C14", "eqfnr": PERIODO, **extra}


lecturas = [arme_leido([], lectura_incompleta="no scrollea"), arme_leido(OPS56)]
sp._leer_orden_una_vez = lambda n: lecturas.pop(0)
check("reabre la orden y la 2ª lectura sirve", sp.verificar_arme("408409467", o28), [])
sp._leer_orden_una_vez = lambda n: arme_leido([], lectura_incompleta="no scrollea")
p = sp.verificar_arme("408409467", o28)
check("si nunca se lee entera, no dice que faltan operaciones",
      len(p) == 1 and "no se pudieron releer" in p[0], True)
sp._leer_orden_una_vez = lambda n: arme_leido(OPS56[:22])
check("si de verdad faltan, lo dice", "en vez de" in sp.verificar_arme("408409467", o28)[0], True)

print("\n10. la corrida siguiente vuelve a verificar la orden que quedó sin Estado SAP")
ANOTADAS = hoja(*COST)
for r in ANOTADAS[2:]:
    r[IDX["ARRE"]], r[IDX["ARME"]] = "408409466", "408409467"
reg = {"x": {"arre": "408409466", "arme": "408409467"}}
h = HojaFalsa(ANOTADAS)
check("ARME incompleto: no la marca", mp.reverificar_sin_estado(reg, h, h.rows), [])
check("Estado sigue vacío", {r[IDX["Estado SAP"]] for r in h.rows[2:]}, {""})
sp._leer_orden_una_vez = lambda n: arme_leido(OPS56)
check("ARME completo: la resuelve", [r["arme"] for r in mp.reverificar_sin_estado(reg, h, h.rows)], ["408409467"])
check("REOK en las 28 filas", [r[IDX["Estado SAP"]] for r in h.rows[2:]], ["REOK"] * 28)


def _no_leer(n):
    raise AssertionError("no tenía que tocar SAP")


sp._leer_orden_una_vez = _no_leer
check("ya marcada: no vuelve a SAP", mp.reverificar_sin_estado(reg, h, h.rows), [])
sp._ir_a_pestana_oper, sp.columnas_oper, sp._texto_sap, sp._leer_orden_una_vez = _orig

print("\n" + "=" * 70)
print("TODO OK" if not fallos else f"{len(fallos)} FALLO(S): {fallos}")
sys.exit(1 if fallos else 0)
