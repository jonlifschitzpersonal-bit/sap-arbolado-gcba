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
sel = d.seleccionar(medidas, desde, conocidos={"S01329318/26"})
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

# --- Aviso de fin por Telegram (15/12/2026) ---------------------------------
from main_bajada_reclamos import mensaje_fin  # noqa: E402
from cola_diagnostico import es_problema  # noqa: E402
t0 = datetime(2026, 12, 15, 9, 0, 5)
ok2 = [{"aviso": "S01339332/26", "direccion": "BONPLAND 1481", "solapa": "PUNTUALES", "fila": 223},
       {"aviso": "S01339773/26", "direccion": "GORRITI <5113>", "solapa": "PUNTUALES", "fila": 224},
       {"aviso": "S01340001/26", "direccion": "HONDURAS 4100", "solapa": "EXTRACCIONES", "fila": 98}]
m = mensaje_fin(t0, ok2, [], 25, 22)
check("fin: título con fecha y hora", m.splitlines()[0], "📥 <b>Bajada de reclamos — 15/12 09:00</b>")
check("fin: total copiado", "<b>3 reclamos nuevos copiados al Drive</b>" in m, True)
check("fin: conteo por solapa", ("• EXTRACCIONES: 1" in m, "• PUNTUALES: 2" in m), (True, True))
check("fin: cada reclamo con aviso + dirección, no sólo la fila",
      "S01339332/26 · BONPLAND 1481 → PUNTUALES (fila 223)" in m, True)
check("fin: la dirección se escapa para el HTML de Telegram", "GORRITI &lt;5113&gt;" in m, True)
check("fin: no va al diagnosticador", es_problema(m), False)
m = mensaje_fin(t0, [], [], 25, 25)
check("fin con 0 nuevos: igual sale, y lo dice",
      m.splitlines()[2], "Sin reclamos nuevos: de las 25 medidas abiertas en SAP, 25 ya estaban en el Drive.")
m = mensaje_fin(t0, ok2[:1], [{"aviso": "S1/26", "direccion": "", "error": "APIError 503"}], 25, 23)
check("fin con error: singular y el error con su caso",
      ("<b>1 reclamo nuevo copiado al Drive</b>" in m, "S1/26 · s/dirección: APIError 503" in m), (True, True))
check("fin con error: tampoco va al diagnosticador (lo técnico lo avisa el watcher)", es_problema(m), False)
m = mensaje_fin(t0, [dict(ok2[0], aviso=f"S{i}/26") for i in range(25)], [], 30, 5)
check("fin: lista topeada", ("… y 5 más" in m, "S20/26" in m), (True, False))
check("fin parcial: se marca", "corrida a mano" in mensaje_fin(t0, [], [], 0, 0, parcial=True), True)

print("\n" + "=" * 70)
print(f"{_ok}/{_ok + _fail} OK")
sys.exit(1 if _fail else 0)
