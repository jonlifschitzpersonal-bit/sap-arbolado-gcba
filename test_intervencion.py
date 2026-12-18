"""
Tests del flujo "Problemas de intervención de arbolado" (lado Drive).

    py test_intervencion.py

No toca SAP ni el Sheet: usa filas en memoria y un doble de la hoja de gspread.
Fija las reglas de la videollamada del 11/12/2026 (Guido y Alexis) y las guardas
del proyecto: columnas por header, escritura por contenido, anti-duplicado en la
solapa destino.
"""
from __future__ import annotations

import sys

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

import intervencion_drive as d

fallos: list[str] = []


def check(nombre, obtenido, esperado):
    ok = obtenido == esperado
    print(f"  {'OK ' if ok else 'MAL'} {nombre}" + ("" if ok else f": {obtenido!r} != {esperado!r}"))
    if not ok:
        fallos.append(nombre)


HDR = ["Direccion", "aviso", "Fecha de ingreso SAP", "Fecha limite de ejecución",
       "estado en sap", "comentario del vecino", "Estado", "OBSERVACIONES"]


def fila(direccion, aviso, e="", g=""):
    return [direccion, aviso, "11/12/2026", "13/12/2026", e, "texto", g, ""]


class HojaFalsa:
    """Doble mínimo de gspread.Worksheet: get_all_values / update_acell / acell."""

    def __init__(self, filas, perder_escritura=False):
        self.filas = [list(f) for f in filas]
        self.perder = perder_escritura

    def get_all_values(self):
        return [list(f) for f in self.filas]

    def _rc(self, a1):
        letras = "".join(c for c in a1 if c.isalpha())
        n = int("".join(c for c in a1 if c.isdigit()))
        col = 0
        for c in letras:
            col = col * 26 + ord(c.upper()) - 64
        return n - 1, col - 1

    def update_acell(self, a1, valor):
        if self.perder:
            return
        r, c = self._rc(a1)
        while len(self.filas[r]) <= c:
            self.filas[r].append("")
        self.filas[r][c] = valor

    def acell(self, a1):
        r, c = self._rc(a1)
        v = self.filas[r][c] if c < len(self.filas[r]) else ""
        return type("Celda", (), {"value": v})()


def main() -> int:
    print("1. mapeo del desplegable (Guido y Alexis, 11/12/2026)")
    esperado = {
        "CANCELADO": ("cancelar", "", "", "", ""),
        "Realizado": ("cancelar", "", "", "", ""),
        "Mantenimiento": ("cancelar", "", "", "", "El ejemplar no requiere intervención."),
        "Puntual": ("derivar", "6.06", "", "PUNTUALES", ""),
        "Corte de raiz": ("derivar", "6.09", "", "CORTE DE RAIZ", ""),
        "Extraccion": ("derivar", "6.11", "", "EXTRACCIONES", ""),
        "Plantaciones": ("derivar", "6.10", "", "PLANTACIONES", ""),
        "Rubro B": ("derivar", "6.10", "", "RUBRO B", ""),
        "Poda lineal": ("derivar", "6.06", "AR1", "PODA", ""),
    }
    for opcion, (acc, pres, grp, sol, txt) in esperado.items():
        x = d.DESTINOS[d.norm(opcion)]
        check(opcion, (x.accion, x.prestacion, x.grupo_planif, x.solapa, x.texto),
              (acc, pres, grp, sol, txt))
    check("derivar deja DERIVADO", d.DESTINOS["puntual"].estado_final, "DERIVADO")
    check("cancelar deja CANC", d.DESTINOS["realizado"].estado_final, "CANC")
    check("con tilde y mayúsculas igual", d.DESTINOS.get(d.norm("EXTRACCIÓN")) is not None, True)
    opciones_sheet = ["CANCELADO", "Corte de raiz", "Puntual", "Extraccion", "Plantaciones",
                      "Mantenimiento", "Poda lineal", "Realizado", "Rubro B"]
    check("el desplegable de hoy no trae opciones nuevas", d.opciones_nuevas(opciones_sheet), [])
    check("una opción nueva se detecta", d.opciones_nuevas(opciones_sheet + ["Emergencia"]),
          ["Emergencia"])

    print("\n2. qué filas quedan pendientes")
    filas = [HDR,
             fila("CHARCAS 1", "S00000001/26", "CANC", "CANCELADO"),        # ya resuelta
             fila("CHARCAS 2", "S00000002/26", "DERIVADO", "Puntual"),      # ya resuelta
             fila("CHARCAS 3", "S00000003/26", "", ""),                     # sin relevar
             fila("CHARCAS 4", "S00000004/26", "", "Puntual"),              # pendiente
             fila("CHARCAS 5", "s00000005/26", "INIC", "Mantenimiento"),    # pendiente (INIC)
             fila("CHARCAS 6", "S00000006/26", "", "Emergencia"),           # opción desconocida
             fila("CHARCAS 7", "S0000007", "", "Puntual"),                  # aviso mal escrito
             fila("CHARCAS 8", "", "", "Puntual"),                          # sin aviso
             ]
    lec = d.leer_casos(filas)
    check("pendientes", [(c.aviso, c.estado_raw, c.row_index) for c in lec.casos],
          [("S00000004/26", "Puntual", 5), ("S00000005/26", "Mantenimiento", 6)])
    check("dos incidencias", len(lec.incidencias), 2)
    check("la incidencia nombra aviso y dirección, no sólo la fila",
          lec.incidencias[0].startswith("S00000006/26: CHARCAS 6"), True)
    check("aviso mal escrito nombra la dirección", "CHARCAS 7" in lec.incidencias[1], True)
    check("ident lleva dato del caso + fila como ayuda", lec.casos[0].ident(),
          "S00000004/26: CHARCAS 4 (fila 5)")
    # El token 'aviso ' + palabra en minúscula se lee como campo mal cargado
    # (RE_AVISO_INVALIDO, CLAUDE.md): los mensajes no lo usan.
    check("los mensajes no dicen 'aviso <palabra>'",
          any(" aviso " in m.lower().replace("aviso s0", "") for m in lec.incidencias), False)

    print("\n2b. --reprocesar: el Sheet dice que se hizo pero en SAP no (14/12/2026)")
    filas = [HDR,
             fila("MALABIA 2062", "S01325921/26", "DERIVADO", "Plantaciones"),
             fila("REPUBLICA DE LA INDIA 2995", "S01328397/26", "CANC", "CANCELADO"),
             fila("CHARCAS 3760", "S01305683/26", "DERIVADO", "CANCELADO"),   # E contradice G
             fila("OTRA 1", "S00000050/26", "DERIVADO", "Puntual")]           # no pedida
    check("sin --reprocesar no se toman", d.leer_casos(filas).casos, [])
    pedidos = frozenset({"S01325921/26", "S01328397/26", "S01305683/26"})
    lec = d.leer_casos(filas, pedidos)
    check("con --reprocesar se toman sólo los pedidos y coherentes",
          [c.aviso for c in lec.casos], ["S01325921/26", "S01328397/26"])
    check("E que contradice al Estado ⇒ no se toca, se avisa",
          [m.split(":")[0] for m in lec.incidencias], ["S01305683/26"])

    print("\n3. columnas por nombre de header, no por posición")
    movidas = [["aviso", "Estado", "Direccion", "estado en sap"],
               ["S00000009/26", "Rubro B", "PARAGUAY 4187", ""]]
    lec = d.leer_casos(movidas)
    check("lee con las columnas reordenadas",
          [(c.aviso, c.direccion, c.destino.solapa) for c in lec.casos],
          [("S00000009/26", "PARAGUAY 4187", "RUBRO B")])
    sin_header = [["Direccion", "aviso", "estado en sap", "Relevamiento"]]
    check("falta 'Estado' ⇒ frena", d.leer_casos(sin_header).problemas, ["falta el header 'estado'"])
    duplicado = [["Direccion", "aviso", "estado en sap", "Estado", "Estado"]]
    check("header repetido ⇒ frena", bool(d.leer_casos(duplicado).problemas), True)

    print("\n4. dirección → calle + chapa (solapa PODA)")
    for dire, esp in [("SOLDADO DE LA INDEPENDENCIA 1352", ("SOLDADO DE LA INDEPENDENCIA", "1352")),
                      ("3 DE FEBRERO 1246", ("3 DE FEBRERO", "1246")),
                      ("VEGA, NICETO, CNEL. 4984", ("VEGA, NICETO, CNEL.", "4984")),
                      ("HONDURAS 4921 LA1", ("HONDURAS 4921 LA1", "")),
                      ("RUFINO ELIZALDE y castilla", ("RUFINO ELIZALDE y castilla", "")),
                      ("  CABELLO   3075 ", ("CABELLO", "3075"))]:
        check(dire, d.partir_direccion(dire), esp)

    print("\n5. layout de las solapas destino (como están hoy)")
    puntuales = [[""] * 5, ["Direccion", "Aviso", "ARRE", "ARME", "Estado SAP"],
                 ["SOLER 4501", "S00000010/26", "", "", "INIC"]]
    lay, err = d.resolver_layout("PUNTUALES", puntuales)
    check("PUNTUALES: header en fila 2, A/B y Estado SAP", (lay.fila_header, lay.cols),
          (2, {"aviso": 1, "direccion": 0, "estado": 4}))

    class HojaDestino(HojaFalsa):
        row_count = 1000

        def batch_update(self, cambios, value_input_option=""):
            for x in cambios:
                f, co = self._rc(x["range"])
                while len(self.filas) <= f:
                    self.filas.append([""] * 5)
                self.filas[f][co] = x["values"][0][0]

        def row_values(self, n):
            return self.filas[n - 1]

    def copiar(filas):
        h = HojaDestino(filas)
        ss = type("SS", (), {"worksheet": lambda self, t: h})()
        return d.copiar_a_destino(ss, "PUNTUALES", "S00000012/26", "MAURE 2258"), h.filas[3]

    esperado = ("copiado a PUNTUALES fila 4", ["MAURE 2258", "S00000012/26", "", "", "INIC"])
    check("PUNTUALES: la copia deja INIC en Estado SAP", copiar(puntuales), esperado)
    check("... y un INIC precargado no cuenta como fila usada",
          copiar(puntuales + [["", "", "", "", "INIC"]]), esperado)
    plant = [[""] * 4, ["n", "Direccion", "Aviso", "ARRE"],
             ["621", "ALVAREZ 1938", "S00000011/26", ""],
             ["622", "", "", ""], ["623", "", "", ""]]
    lay, err = d.resolver_layout("PLANTACIONES", plant)
    check("PLANTACIONES: B/C", lay.cols, {"aviso": 2, "direccion": 1})
    check("PLANTACIONES: el nº precargado de la col A no ocupa la fila",
          d.proxima_fila_libre(plant, lay), 4)
    rubro = [[" ", "Aviso", "Comentario"], ["Medrano 1502", "", ""],
             ["PARAGUAY 4187", "S00000012/26", "x"]]
    lay, err = d.resolver_layout("RUBRO B", rubro)
    check("RUBRO B: header en fila 1, dirección en la col sin título", (lay.fila_header, lay.cols),
          (1, {"aviso": 1, "direccion": 0}))
    check("RUBRO B: próxima fila", d.proxima_fila_libre(rubro, lay), 4)
    rubro_mal = [["Calle", "Aviso", "Comentario"]]
    lay, err = d.resolver_layout("RUBRO B", rubro_mal)
    check("RUBRO B con título en la dirección ⇒ no adivina", lay, None)
    poda = [[""] * 4, ["aviso", "Calle", "Chapa", "Ubicación"]]
    lay, err = d.resolver_layout("PODA", poda)
    check("PODA: al revés", lay.cols, {"aviso": 0, "calle": 1, "chapa": 2})
    check("PODA: valores", d.valores_a_copiar("PODA", "S00000013/26", "CABELLO 3075"),
          {"aviso": "S00000013/26", "calle": "CABELLO", "chapa": "3075"})
    check("sin fila con 'Aviso' ⇒ no adivina", d.resolver_layout("PUNTUALES", [["a", "b"]])[0], None)

    print("\n6. anti-duplicado en la solapa destino")
    lay, _ = d.resolver_layout("PUNTUALES", puntuales)
    check("ya está ⇒ devuelve la fila", d.aviso_ya_copiado(puntuales, lay, "S00000010/26"), 3)
    check("no está ⇒ None", d.aviso_ya_copiado(puntuales, lay, "S00000099/26"), None)
    doble = puntuales + [["X 1", "S00000020/26 S00000021/26", "", "", ""]]
    check("aviso dentro de una celda con dos", d.aviso_ya_copiado(doble, lay, "S00000021/26"), 4)
    check("no confunde el número de fila del header",
          d.aviso_ya_copiado([["Aviso"], ["Direccion", "Aviso"]], d.resolver_layout(
              "PUNTUALES", [[""], ["Direccion", "Aviso", "Estado SAP"]])[0], "S00000010/26"), None)

    print("\n7. escribir 'estado en sap' por contenido")
    base = [HDR, fila("A 1", "S00000030/26", "", "Puntual"), fila("A 2", "S00000031/26", "", "CANCELADO")]
    hoja = HojaFalsa(base)
    hoja.filas.insert(1, fila("INSERTADA 1", "S00000099/26", "", ""))   # editaron durante la corrida
    n = d.escribir_estado_sap(hoja, "S00000031/26", "CANC")
    check("la fila se relocaliza por aviso", n, 4)
    check("quedó escrito", hoja.filas[3][4], "CANC")
    check("idempotente", d.escribir_estado_sap(hoja, "S00000031/26", "CANC"), 4)
    for nombre, h, aviso in [
        ("ya dice otra cosa ⇒ no pisa", HojaFalsa([HDR, fila("A", "S00000040/26", "DERIVADO", "")]),
         "S00000040/26"),
        ("aviso en dos filas ⇒ no elige", HojaFalsa([HDR, fila("A", "S00000041/26"),
                                                    fila("B", "S00000041/26")]), "S00000041/26"),
        ("aviso que ya no está ⇒ no escribe", HojaFalsa([HDR]), "S00000042/26"),
        ("la escritura no persiste ⇒ error", HojaFalsa([HDR, fila("A", "S00000043/26")],
                                                       perder_escritura=True), "S00000043/26"),
    ]:
        try:
            d.escribir_estado_sap(h, aviso, "CANC")
            check(nombre, "escribió", "error")
        except RuntimeError:
            check(nombre, "error", "error")

    print("\n8. tabla de prestaciones de SAP: las filas vacías vienen con subrayados")
    import sap_intervencion as sap

    class SesionTabla:
        """Doble de la sesión con la tabla como la leyó IW23 el 11/12/2026."""
        def __init__(self, celdas):
            self.celdas = celdas

        def findById(self, path):
            for clave, v in self.celdas.items():
                if path.endswith(clave):
                    return type("C", (), {"Text": v, "Select": lambda s: None})()
            if path.endswith("TAB11"):
                return type("T", (), {"Select": lambda s: None})()
            raise Exception("control could not be found by id")

    vacia = "________"
    celdas = {"MNGRP[1,0]": "6", "MNCOD[2,0]": "6.13",
              "TXTCDSM[3,0]": "PROBLEMAS CON INTERVENCION DE ARBOLADO"}
    for i in range(1, 6):
        celdas.update({f"MNGRP[1,{i}]": vacia, f"MNCOD[2,{i}]": "____", f"TXTCDSM[3,{i}]": vacia * 10})
    sap._pausa = lambda *_: None
    leidas = sap._leer_prestaciones(SesionTabla(celdas))
    check("una sola prestación, no seis", leidas, [("6", "6.13", "PROBLEMAS CON INTERVENCION DE ARBOLADO")])

    print()
    if fallos:
        print(f"{len(fallos)} FALLO(S): " + ", ".join(fallos))
        return 1
    print("todo OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
