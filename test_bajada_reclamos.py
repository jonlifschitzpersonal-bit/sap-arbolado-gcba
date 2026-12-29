# -*- coding: utf-8 -*-
"""
Bajada diaria de reclamos (14/12/2026): reglas, sin tocar SAP ni el Drive.

    py test_bajada_reclamos.py

Fija lo que pidió Alexis en la videollamada y el WhatsApp del 14/12:
  - qué prestación va a qué solapa (y que Veredas/Cordón no se bajan);
  - qué es un reclamo nuevo: ventana de fechas + que no esté en el Drive;
  - corte de raíz mira "Modificado el";
  - el comentario del vecino sin el encabezado de SUACI (renglones reales de
    S01335741/26, COSTA RICA 4186, calibrado en IW23);
  - dónde se escribe en cada solapa (headers reales al 14/12) y que las filas
    vacías preparadas (INIC, nº, Oficio, fórmula) no cuentan como usadas.
"""
from __future__ import annotations

import logging
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "_alertas"))
logging.disable(logging.CRITICAL)

import bajada_reclamos_drive as d                      # noqa: E402
from sap_bajada_reclamos import Medida, texto_del_vecino  # noqa: E402
from incidencias import es_motivo_tecnico, flujo_siempre_tecnico, extraer, filtrar_tecnicas  # noqa: E402

_ok = _fail = 0


def check(nombre, obtenido, esperado):
    global _ok, _fail
    if obtenido == esperado:
        _ok += 1
        print(f"[OK ] {nombre}")
    else:
        _fail += 1
        print(f"[MAL] {nombre}\n       esperado={esperado!r}  obtenido={obtenido!r}")


def med(aviso, texto, fecha, modificado=None, orden="", desc="CALLE 123", clase="SU"):
    return Medida(aviso=aviso, orden=orden, clase=clase, grupo="ARS", fecha_aviso=fecha,
                  codigo="", texto_codigo=texto, descripcion=desc, modificado=modificado)


PODA = "ARBOL: PODA DE RAMAS INTEGRAL Y DESPEJES"
CDR = "ARBOL: CORTE DE RAICES QUE PRODUCEN ROTU"

print("--- mapeo de Alexis (WhatsApp 14/12) ---")
for texto, solapa in [
    (PODA, "PUNTUALES"), ("ARBOL: SOLICITUD DE EXTRACCION", "EXTRACCIONES"),
    (CDR, "CORTE DE RAIZ"), ("PROBLEMAS CON INTERVENCION DE ARBOLADO", d.INTERVENCION),
    ("RAMAS Y TRONCOS: SOLICITUD DE RETIRO DE", d.INTERVENCION),
    ("ARBOL: SOLICITUD DE PLANTACIONES", "PLANTACIONES"), ("ARBOL: ENFERMEDADES", d.INTERVENCION),
    ("Resoluciones Urbanas - Veredas", None), ("CORDON: ROTO Y/O FALTANTE", None),
]:
    check(f"{texto[:40]} -> {solapa}", d.solapa_de(texto), solapa)

print("\n--- ventana ---")
check("sin bajada previa, un lunes -> desde el viernes",
      d.inicio_ventana({}, date(2026, 12, 14)), date(2026, 12, 11))
check("sin bajada previa, un martes -> desde el lunes",
      d.inicio_ventana({}, date(2026, 12, 15)), date(2026, 12, 14))
check("con bajada OK el 14 -> desde el 13 (un día de margen)",
      d.inicio_ventana({"ultima_ok": "2026-12-14T12:15:30"}, date(2026, 12, 15)), date(2026, 12, 13))

print("\n--- qué es nuevo ---")
desde = date(2026, 12, 11)
medidas = [
    med("S01335741/26", PODA, date(2026, 12, 13), desc="COSTA RICA 4186"),       # nuevo
    med("S01335741/26", PODA, date(2026, 12, 13), desc="COSTA RICA 4186"),       # repetido
    med("S01329318/26", PODA, date(2026, 12, 11), desc="URIARTE 2496"),          # ya en Drive
    med("S00004691/25", "ARBOL: ENFERMEDADES", date(2025, 1, 3)),                # viejo
    med("S01191005/26", CDR, date(2026, 11, 3), modificado=date(2026, 12, 11),
        desc="RAVIGNANI, EMILIO, DR. 2307"),                                     # CDR derivado: nuevo
    med("S01202122/26", CDR, date(2026, 11, 5), modificado=date(2026, 11, 24)),  # CDR viejo
    med("S01335999/26", CDR, date(2026, 12, 12)),                                # CDR sin modificado: usa aviso
    med("S01302772/26", PODA, date(2026, 12, 12), orden="408405968"),            # con orden
    med("S01400000/26", "CORDON: ROTO Y/O FALTANTE", date(2026, 12, 13)),        # sin solapa
    med("11135304", PODA, date(2026, 12, 12), clase="OF", desc="Honduras y J.Alvarez"),  # OF nuevo
]
sel = d.seleccionar(medidas, desde, conocidos={"PUNTUALES": {"S01329318/26"}})
check("nuevos (uno por aviso, en orden)",
      [(r.aviso, r.solapa) for r in sel.nuevos],
      [("S01335741/26", "PUNTUALES"), ("S01191005/26", "CORTE DE RAIZ"),
       ("S01335999/26", "CORTE DE RAIZ"), ("11135304", "PUNTUALES")])
check("CDR derivado: la fecha es 'Modificado el'", sel.nuevos[1].fecha, date(2026, 12, 11))
check("CDR sin 'Modificado el': la fecha de aviso", sel.nuevos[2].fecha, date(2026, 12, 12))
check("ya en el Drive", sel.ya_en_drive, 1)
check("con orden", sel.con_orden, 1)
check("anteriores a la ventana", sel.viejos, 2)
check("sin solapa", sel.sin_solapa, {"CORDON: ROTO Y/O FALTANTE": 1})

print("\n--- cada reclamo en la solapa de su prestación (Alexis, 29/12/2026) ---")
for titulo, destino in [
    ("PUNTUALES", "PUNTUALES"), ("HISTORIAL PUNTUALES 2026", "PUNTUALES"), ("PODA", "PUNTUALES"),
    ("EMERGENCIAS PODA", "PUNTUALES"), ("CORTE DE RAIZ", "CORTE DE RAIZ"),
    ("HISTORIAL CR 2026", "CORTE DE RAIZ"), ("CDR 2015-25", "CORTE DE RAIZ"),
    ("PLANTACIONES", "PLANTACIONES"), ("RUBRO B", "PLANTACIONES"),
    ("HISTRORIAL RUBRO B 2026", "PLANTACIONES"), ("EXTRACCIONES", "EXTRACCIONES"),
    ("Problemas de intervención de ar", d.INTERVENCION),
    ("HISTORIAL Problemas de intervención de ar", d.INTERVENCION),
    ("SLA 18/12", None), ("RU", None), ("EEVV", None), ("Rubro A", None), ("RECLAMOS", None),
]:
    check(f"solapa {titulo} -> {destino}", d.destino_que_cubre(titulo), destino)
INTERV, PLANT = "PROBLEMAS CON INTERVENCION DE ARBOLADO", "ARBOL: SOLICITUD DE PLANTACIONES"
en_drive = {"PUNTUALES": {"S01251978/26"}, d.INTERVENCION: {"S01352665/26", "S01400001/26"},
            "PLANTACIONES": {"S01352665/26"}, "CORTE DE RAIZ": {"S01370492/26"}}
sel = d.seleccionar([
    med("S01251978/26", CDR, date(2026, 11, 20), modificado=date(2026, 12, 29)),     # de PUNTUALES a CDR
    med("S01370492/26", CDR, date(2026, 12, 22), modificado=date(2026, 12, 28)),     # ya en CDR
    med("S01336676/26", INTERV, date(2026, 12, 14), modificado=date(2026, 12, 28)),  # viejo, modificado
    med("S01352665/26", PLANT, date(2026, 12, 17), modificado=date(2026, 12, 28)),   # derivado y copiado
    med("S01400001/26", PODA, date(2026, 12, 1), modificado=date(2026, 12, 29), orden="408412869"),
    med("S01400002/26", PODA, date(2026, 12, 1), modificado=date(2026, 12, 10)),     # sin movimiento
], date(2026, 12, 28), en_drive)
check("entran el que cambió de prestación y el viejo modificado",
      [(r.aviso, r.solapa) for r in sel.nuevos],
      [("S01251978/26", "CORTE DE RAIZ"), ("S01336676/26", d.INTERVENCION)])
check("dice en qué otra solapa ya figura", sel.nuevos[0].tambien_en, ["PUNTUALES"])
check("corte de raíz lleva la fecha de modificación", sel.nuevos[0].fecha, date(2026, 12, 29))
check("las demás llevan la fecha de aviso", sel.nuevos[1].fecha, date(2026, 12, 14))
check("no se repite lo que ya está en su solapa", (sel.ya_en_drive, sel.con_orden, sel.viejos), (2, 1, 1))


check("cambió de prestación: ya no tiene la de PUNTUALES", sel.nuevos[0].cambio_de, ["PUNTUALES"])
dos = d.seleccionar([
    med("S01251978/26", PODA, date(2026, 11, 20), modificado=date(2026, 12, 29)),
    med("S01251978/26", CDR, date(2026, 11, 20), modificado=date(2026, 12, 29)),
], date(2026, 12, 28), en_drive)
check("con las dos prestaciones abiertas no cambió: se suma sin nota",
      [(r.solapa, r.cambio_de) for r in dos.nuevos], [("CORTE DE RAIZ", [])])

print("\n--- nota en la fila vieja (Jonathan, 29/12/2026) ---")


class _Hoja:
    def __init__(self, title, filas): self.title, self.filas, self.escrito = title, filas, []
    def get_all_values(self): return [list(f) for f in self.filas]
    def row_values(self, n): return self.filas[n - 1]
    def batch_update(self, cambios, value_input_option):
        for c in cambios:
            letra, n = c["range"][0], int(c["range"][1:])
            self.filas[n - 1][ord(letra) - 65] = c["values"][0][0]
            self.escrito.append(c["range"])


class _Libro:
    def __init__(self, *hojas): self.h = {x.title: x for x in hojas}
    def worksheets(self): return list(self.h.values())
    def worksheet(self, t): return self.h[t]


def libro():
    return _Libro(
        _Hoja("PUNTUALES", [[""] * 5, ["Direccion", "Aviso", "ESTADO", "Observaciones", "Observaciones"],
                            ["OTRA", "S1/26", "", "", ""],
                            ["3 DE FEBRERO 1223", "S01251978/26", "", "Visto 20/11/26.", ""],
                            ["3 DE FEBRERO 1223", "S01251978/26", "segunda posicion", "", ""]]),
        _Hoja("PODA", [["aviso", "Observaciones"], ["", ""]]),
        _Hoja("EMERGENCIAS PODA", [["", "Observaciones"], ["", ""]]),
        _Hoja("PLANTACIONES", [["Direccion", "Aviso", "Observaciones"],
                               ["ARCOS 1320", "S01107718/26\nS01153617/26", ""],
                               ["X", "S01400005/26", "REPOSICION REALIZADA"]]),
        _Hoja("RUBRO B", [[" ", "Aviso", "Observaciones"], ["", "", ""]]))


def rec(aviso, solapa, desde): return d.Reclamo(aviso, solapa, "D", None, "SU", cambio_de=[desde])


L = libro()
d.anotar_cambio(L, rec("S01251978/26", "CORTE DE RAIZ", "PUNTUALES"))
P = L.h["PUNTUALES"]
check("agrega la nota sin borrar lo que decía", P.filas[3][3],
      "Visto 20/11/26. - Cambiado de prestación a CORTE DE RAIZ")
check("sólo toca esa celda", P.escrito, ["D4"])
d.anotar_cambio(L, rec("S01251978/26", "CORTE DE RAIZ", "PUNTUALES"))
check("de nuevo no la repite", P.escrito, ["D4"])
d.anotar_cambio(L, rec("S01153617/26", d.INTERVENCION, "PLANTACIONES"))
check("con dos avisos en la celda dice cuál", L.h["PLANTACIONES"].filas[1][2],
      "Cambiado de prestación a Problemas de intervención (S01153617/26)")
d.anotar_cambio(L, rec("S01400005/26", "PUNTUALES", "PLANTACIONES"))
check("REPOSICION REALIZADA no se toca (hace cargar la reposición)",
      L.h["PLANTACIONES"].filas[2][2], "REPOSICION REALIZADA")
check("si la fila vieja está en un historial, no anota nada",
      d.anotar_cambio(libro(), rec("S01999999/26", "PUNTUALES", "PLANTACIONES")), [])
import drive_client as dc  # noqa: E402
check("puntuales reconoce la nota de cualquier destino",
      [dc.MARCA_CAMBIO_PRESTACION in dc._normalizar("algo - " + d.nota_cambio(s)) for s in d.CAMPOS],
      [True] * 5)
pedidos = []
_msg, dc.msg_estado_vacio = dc.msg_estado_vacio, lambda *a: pedidos.append(a[2]) or "x"
def fila_puntual(aviso, obs):
    f = [""] * 60
    f[0], f[1], f[4], f[dc.COL_P] = "CALLE 123", aviso, "INIC", obs
    return f
_avisos = dc.agrupar_pendientes([fila_puntual("S01400006/26", "Visto. - " + d.nota_cambio("CORTE DE RAIZ")),
                                 fila_puntual("S01400007/26", "Visto, falta relevar")])
dc.msg_estado_vacio = _msg
check("la fila anotada no se carga ni le pide el ESTADO a Guido; la otra sí se pide",
      (len(_avisos), pedidos), (0, ["S01400007/26"]))
check("la nota no parece un denegado ni un cancelado",
      [x in d.norm(d.nota_cambio(s)) for s in d.CAMPOS for x in ("deneg", "cancel", "sos")], [False] * 15)


class _SS:
    class _W:
        def __init__(self, t): self.title = t
    datos = {"PUNTUALES": [["Direccion", "Aviso"], ["3 DE FEBRERO 1223", "S01251978/26"], ["X", "11135304"]],
             "SLA 18/12": [["ID"], ["S01999999/26"]], "RUBRO B": [["", "Aviso"], ["Y", "S01352665/26"]]}
    def worksheets(self): return [self._W(t) for t in self.datos]
    def values_batch_get(self, rangos):
        return {"valueRanges": [{"values": self.datos[r.strip("'")]} for r in rangos]}


en = d.avisos_en_drive(_SS())
check("avisos por prestación; SLA no cuenta", {k: v for k, v in en.items() if v},
      {"PUNTUALES": {"S01251978/26", "11135304"}, "PLANTACIONES": {"S01352665/26"}})
mem = {"S1/26": {"solapa": "INTERVENCION", "fila": 5, "fecha": "2026-12-15T09:00:00"}}
d.recordar(mem, "S1/26", "PLANTACIONES", 9, datetime(2026, 12, 29, 19, 0))
check("la memoria recuerda las dos solapas", d.solapas_en_memoria(mem["S1/26"]), ["INTERVENCION", "PLANTACIONES"])
con = d.sumar_memoria({}, mem)
check("lo copiado no vuelve a ninguna de las dos", con, {"INTERVENCION": {"S1/26"}, "PLANTACIONES": {"S1/26"}})

print("\n--- avisos en una celda ---")
check("S + numérico en la columna aviso",
      d.avisos_de_texto("S01335741/26 y 11135304", numericos=True), {"S01335741/26", "11135304"})
check("fuera de la columna aviso, sólo los S (los números pueden ser órdenes)",
      d.avisos_de_texto("orden 408405968 de S01302772/26"), {"S01302772/26"})
check("un nº de orden de 9 dígitos en la col aviso no se confunde con una fecha",
      d.avisos_de_texto("13/12/2026", numericos=True), set())

print("\n--- comentario del vecino (renglones reales de IW23) ---")
lineas = ["13.12.2026 20:02:53 UTC-3  CRMUSER (CRMUSER)", "Nota de alta de incidente",
          "13.12.2026          20:02:53            SUACI_CRM",
          "Hay dos árboles que tienen Muchisimas ramas que pegan sobre mi balcon y",
          "molestan, golpean los vidrios de mi cerramiento y desprenden  mucha",
          "basura, tengo problemas respiratorios por ello, necesito que las poden",
          "todas son muy tupidas", "", "", ""]
check("sin encabezado, en un renglón",
      texto_del_vecino(lineas),
      "Hay dos árboles que tienen Muchisimas ramas que pegan sobre mi balcon y molestan, "
      "golpean los vidrios de mi cerramiento y desprenden mucha basura, tengo problemas "
      "respiratorios por ello, necesito que las poden todas son muy tupidas")
check("corta en una nota posterior con fecha",
      texto_del_vecino(lineas[:4] + ["15.12.2026 09:00:00 UTC-3  GUIDO", "otra nota"]),
      "Hay dos árboles que tienen Muchisimas ramas que pegan sobre mi balcon y")
check("sin texto -> vacío", texto_del_vecino(lineas[:3] + [""]), "")

print("\n--- layout de cada solapa (headers reales al 14/12) ---")
HEADERS = {
    "PUNTUALES": (2, ["Direccion", "Aviso", "ARRE", "ARME", "Estado SAP", "Fecha de aviso",
                      "Fecha limite \n(4 días )", "NIÑO", "HIDRO", "Nombre", "Tel \ncontacto",
                      "Comentario vecino"]),
    "EXTRACCIONES": (2, ["Dirección", "Aviso", "ARRE", "ARME", "Estado SAP", "Fecha de aviso",
                         "Fecha limite", "Comentario de SUACI", "Tel contacto"]),
    "CORTE DE RAIZ": (2, ["Direccion", "Aviso", "ARRE", "ARME", "Fecha de  aviso", "Fecha limite",
                          "Estado SAP", "Oficio", "Comentario", "contacto vecino",
                          "OBSERVACIONES GUIDO", "observaciones"]),
    "PLANTACIONES": (2, ["n", "Direccion", "Aviso", "ARRE", "ARME", "Estado  SAP", "Fecha",
                         "Fecha limite", "ESTADO DICIEMBRE", "Comentario"]),
    d.INTERVENCION: (1, ["Direccion", "aviso", "Fecha de ingreso SAP", "Fecha limite de ejecución",
                         "estado en sap", "comentario del vecino", "Estado", "OBSERVACIONES"]),
}
ESPERADO = {
    "PUNTUALES": {"direccion": 0, "aviso": 1, "fecha": 5, "comentario": 11, "estado": 4},
    "EXTRACCIONES": {"direccion": 0, "aviso": 1, "fecha": 5, "comentario": 7, "estado": 4},
    "CORTE DE RAIZ": {"direccion": 0, "aviso": 1, "fecha": 4, "comentario": 8, "estado": 6},
    "PLANTACIONES": {"direccion": 1, "aviso": 2, "fecha": 6, "comentario": 9, "estado": 5},
    d.INTERVENCION: {"direccion": 0, "aviso": 1, "fecha": 2, "comentario": 5},
}
for solapa, (fh, hdr) in HEADERS.items():
    filas = [[""] * len(hdr)] * (fh - 1) + [hdr]
    lay, err = d.resolver_layout(solapa, filas)
    check(f"{solapa}: columnas", (lay.fila_header, lay.cols) if lay else err, (fh, ESPERADO[solapa]))

print("\n--- próxima fila libre: las filas preparadas no cuentan ---")
fh, hdr = HEADERS["PLANTACIONES"]
lay, _ = d.resolver_layout("PLANTACIONES", [[""] * 10, hdr])
filas = [[""] * 10, hdr,
         ["897", "ALVAREZ 1938", "S01096357/26", "", "", "INIC"],
         ["898", "", "", "", "", "INIC"],
         ["899", "", "", "", "", "INIC"]]
check("PLANTACIONES: después de la última con dirección/aviso", d.proxima_fila_libre(filas, lay), 4)
fh, hdr = HEADERS[d.INTERVENCION]
lay, _ = d.resolver_layout(d.INTERVENCION, [hdr])
filas = [hdr, ["MALABIA 1260", "S01330110/26", "46367", "=C2+2"], ["", "", "", "=C3+2"]]
check("intervención: la fórmula de la fecha límite no cuenta", d.proxima_fila_libre(filas, lay), 3)

print("\n--- canales ---")
check("no poder leer el comentario es técnico (Telegram)",
      es_motivo_tecnico("Aviso S01335741/26 (COSTA RICA 4186): no pude leer el comentario del "
                        "vecino en IW23 — se copia sin comentario: control could not be found"), True)
check("la bajada es un flujo siempre técnico (no carga órdenes)",
      flujo_siempre_tecnico("bajada_reclamos"), True)
incs = extraer("2026-12-14 09:01:02,000 [ERROR] Aviso S01335741/26 (COSTA RICA 4186): no se "
               "pudo copiar a PUNTUALES: APIError 503")
check("no poder copiar al Drive va a Telegram, aunque el texto no lo diga",
      bool(incs) and bool(filtrar_tecnicas(incs, "bajada_reclamos")), True)

print("\n--- fecha límite: la fórmula de arriba, ajustada (CORTE DE RAIZ 14/12) ---")
from bajada_reclamos_drive import ajustar_formula, col_fecha_limite, Layout as _L  # noqa: E402
check("=E387+35 -> =E388+35", ajustar_formula("=E387+35", 387, 388), "=E388+35")
check("absoluta no cambia", ajustar_formula("=E387+$B$1", 387, 388), "=E388+$B$1")
check("fila absoluta no cambia", ajustar_formula("=E$387+1", 387, 388), "=E$387+1")
check("otra fila no cambia", ajustar_formula("=E386+E387", 387, 388), "=E386+E388")
check("WORKDAY", ajustar_formula("=WORKDAY(F211;4)", 211, 212), "=WORKDAY(F212;4)")
hdr = [["", ""], ["Direccion", "Aviso", "ARRE", "ARME", "Fecha de \naviso", "Fecha limite",
                  "Estado SAP", "Fecha limite de ejecución"]]
check("CORTE DE RAIZ: la de al lado de la fecha, no 'de ejecución'",
      col_fecha_limite(hdr, _L(2, {"fecha": 4})), 5)
hdr_p = [[""], ["Direccion", "Aviso", "Fecha de aviso", "Fecha limite \n(4 días )"]]
check("PUNTUALES: 'Fecha limite (4 días)'", col_fecha_limite(hdr_p, _L(2, {"fecha": 2})), 3)
check("al lado no dice 'Fecha limite' -> None",
      col_fecha_limite([["Aviso", "Fecha", "Estado"]], _L(1, {"fecha": 1})), None)


class _HojaFalsa:
    """Sólo la columna G (fecha límite), filas 1-based: {fila: fórmula}."""
    def __init__(self, g):
        self.g, self.escrito = dict(g), {}

    def get(self, rango, value_render_option=None):
        a, b = rango.split(":") if ":" in rango else (rango, rango)
        return [[self.g.get(n, "")] for n in range(int(a[1:]), int(b[1:]) + 1)]

    def update(self, range_name, values, value_input_option=None):
        self.escrito[range_name] = values[0][0]
        self.g[int(range_name[1:])] = values[0][0]


from bajada_reclamos_drive import _completar_fecha_limite  # noqa: E402
hdr_e = [[""], ["Direccion", "Aviso", "", "", "Estado SAP", "Fecha de aviso", "Fecha limite"]]
lay_e = _L(2, {"fecha": 5})
h = _HojaFalsa({101: "=F101+20"})          # 102 = CARCANO Y NOBLE, cargada a mano sin fórmula
_completar_fecha_limite(h, hdr_e, lay_e, 103)
check("EXTRACCIONES: saltea la fila sin fórmula y copia la de la 101", h.escrito, {"G103": "=F103+20"})
h = _HojaFalsa({101: "=F101+20", 103: "15/01/2027"})
_completar_fecha_limite(h, hdr_e, lay_e, 103)
check("celda con algo: no se pisa", h.escrito, {})
h = _HojaFalsa({80: "=F80+20"})
_completar_fecha_limite(h, hdr_e, lay_e, 103)
check("fórmula a más de 10 filas: no se inventa nada", h.escrito, {})


print("\n" + "=" * 70)
print(f"{_ok}/{_ok + _fail} OK")
sys.exit(1 if _fail else 0)
