"""
Fija que la solapa EEVV se lee —y se graba— por NOMBRE de header y no por
posición fija. Correr tras tocar `eevv_drive.COLUMNAS` o `resolver_columnas`.

    py test_columnas_eevv_por_nombre.py

Al Sheet le reordenan columnas sin avisar, y leer por índice fijo falla EN
SILENCIO: el filtro mira la columna de al lado, no encuentra pendientes y la
corrida informa "0 pendientes" como si estuviera todo al día. Escribir por
índice fijo es peor todavía: graba el nº de orden encima de otra columna.

Las columnas CRÍTICAS (ESTADO, LINK PRESUPUESTO, ORDEN SAP) frenan la corrida
si no aparecen por nombre. Las ACCESORIAS (ESPACIO, PRESUPUESTO) caen al índice
histórico y siguen: a PRESUPUESTO MANTELECTRIC le borraron el texto del
encabezado el 18/09/2026 y quedó así a propósito (Jonathan, 22/09/2026), así
que frenar por eso dejaría el flujo muerto sin motivo.
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from eevv_drive import (COL_K_PRESUPUESTO, COL_P_ESTADO, COL_T_ORDEN_SAP,
                        ColumnasEEVVError, FilaEEVV, escribir_orden_sap,
                        resolver_columnas)

# La fila 1 real del Sheet al 22/09/2026: a la col K le borraron el texto.
HEADER_REAL = [
    "", "ESPACIO", "REFERENCIA", " INTERVENCIÓN", "ESPECIE", "COORDENADAS",
    "DAP", "ALT", "OBSERVACIONES GENERALES O ADICIONALES", "FOTO",
    "", "LINK PRESUPUESTO MANTELECTRIC", "MONTO", "OK", "aprobacion sharon",
    "ESTADO", "FECHA DE APROBACIÓN", "FECHA DE EJECUCIÓN PLANIFICADA MANTELECTRIC",
    "FOTO DEL TRABAJO REALIZADO MANTELECTRIC", "ORDEN SAP",
]

fallos = 0


def check(nombre, obtenido, esperado):
    global fallos
    ok = obtenido == esperado
    print(f"[{'OK ' if ok else 'FAIL'}] {nombre}")
    if not ok:
        print(f"        esperaba {esperado!r}, obtuve {obtenido!r}")
        fallos += 1


# 1) El Sheet tal como está hoy: K sin texto, el resto en su lugar.
cols = resolver_columnas(HEADER_REAL)
check("header real: ESTADO por nombre", cols["estado"], COL_P_ESTADO)
check("header real: ORDEN SAP por nombre", cols["orden_sap"], COL_T_ORDEN_SAP)
check("header real: PRESUPUESTO cae al indice historico",
      cols["presupuesto"], COL_K_PRESUPUESTO)

# 2) Le insertan dos columnas al principio: todo se corre dos lugares.
movido = ["NUEVA 1", "NUEVA 2"] + HEADER_REAL
cols = resolver_columnas(movido)
check("columnas movidas: ESTADO sigue la mudanza",
      cols["estado"], COL_P_ESTADO + 2)
check("columnas movidas: ORDEN SAP sigue la mudanza",
      cols["orden_sap"], COL_T_ORDEN_SAP + 2)
check("columnas movidas: LINK sigue la mudanza", cols["link_pdf"], 11 + 2)
# La accesoria no tiene header, así que NO puede seguir la mudanza: se queda en
# el índice viejo. Es la consecuencia asumida de dejar el encabezado vacío.
check("columnas movidas: PRESUPUESTO sin header queda en el historico",
      cols["presupuesto"], COL_K_PRESUPUESTO)

# 3) Mayúsculas, acentos y espacios de más no importan.
raro = list(HEADER_REAL)
raro[15] = "  estado  "
raro[19] = "Orden Sap"
cols = resolver_columnas(raro)
check("normalizacion: 'estado' con espacios", cols["estado"], 15)
check("normalizacion: 'Orden Sap'", cols["orden_sap"], 19)

# 4) Si falta una CRÍTICA, frena.
for critica, idx in (("ESTADO", 15), ("ORDEN SAP", 19),
                     ("LINK PRESUPUESTO MANTELECTRIC", 11)):
    sin = list(HEADER_REAL)
    sin[idx] = ""
    try:
        resolver_columnas(sin)
        check(f"falta {critica}: frena", "no levanto excepcion", "ColumnasEEVVError")
    except ColumnasEEVVError as e:
        check(f"falta {critica}: frena con el nombre adentro",
              critica.split()[0] in str(e), True)

# 5) Una hoja vacía frena en vez de devolver "0 pendientes".
try:
    resolver_columnas([])
    check("hoja sin headers: frena", "no levanto excepcion", "ColumnasEEVVError")
except ColumnasEEVVError:
    check("hoja sin headers: frena", True, True)

# 6) La escritura usa la columna con la que se LEYÓ la fila.
logs = []
h = logging.Handler()
h.emit = lambda r: logs.append(r.getMessage())
lg = logging.getLogger("eevv_drive")
lg.addHandler(h)
lg.setLevel(logging.INFO)

fila_t = FilaEEVV(row_index=42, espacio="x", estado="realizado", presupuesto="1",
                  link_pdf="u", orden_sap="")
escribir_orden_sap(None, fila_t, "408000001", dry_run=True)
check("escritura por defecto en T", any("T=408000001" in m for m in logs), True)

logs.clear()
fila_v = FilaEEVV(row_index=42, espacio="x", estado="realizado", presupuesto="1",
                  link_pdf="u", orden_sap="", col_orden_sap=21)  # col V
escribir_orden_sap(None, fila_v, "408000002", dry_run=True)
check("ORDEN SAP movida a V: graba en V, no en T",
      any("V=408000002" in m for m in logs), True)
check("...y no escribe en T", any("T=408000002" in m for m in logs), False)

# 7) End to end sobre una solapa simulada: el filtro de pendientes tiene que
#    seguir la mudanza de las columnas. Este es el caso que motivó todo — con
#    índices fijos, dos columnas insertadas al principio daban "0 pendientes"
#    sin cargar nada y sin que nadie se enterara.
import eevv_drive as m


def _link(n):
    return f"https://drive.google.com/file/d/1ZZZ{n}TESTTESTTESTTESTTESTTEST/view"


def _fila(espacio, ppto, lnk, estado, orden):
    r = [""] * 20
    r[1], r[10], r[11], r[15], r[19] = espacio, ppto, lnk, estado, orden
    return r


DATOS = [
    _fila("PLAZA URUGUAY", "20013", _link("A"), "REALIZADO", ""),
    _fila("PLAZA PERU", "20014", _link("B"), "PENDIENTE DE EJECUCION", ""),
    _fila("PLAZA MALVA", "20015", _link("C"), "REALIZADO", "408111111"),
    _fila("PLAZA SOL", "20016", _link("D"), "SOLICITADO", ""),
]
# Pendientes: las dos primeras. La tercera ya tiene orden, la cuarta está en un
# estado que el flujo no carga.
ESPERADAS = [(2, "20013"), (3, "20014")]


class _FakeSheet:
    def __init__(self, filas):
        self._f = filas

    def get_all_values(self):
        return self._f

    def row_values(self, n):
        return self._f[n - 1]


def _pendientes(filas):
    m._get_sheet = lambda: _FakeSheet(filas)
    m._leer_uris_col_L = lambda s: {}          # sin smart-chips en el simulado
    m.cargar_registro_ordenes = lambda: {}     # sin registro local
    return sorted((f.row_index, f.presupuesto) for f in m.leer_pendientes())


_orig_get_sheet = m._get_sheet
_orig_uris = m._leer_uris_col_L
_orig_registro = m.cargar_registro_ordenes
try:
    h_ok = list(HEADER_REAL)
    h_ok[10] = "PRESUPUESTO MANTELECTRIC"
    check("filtro: headers completos", _pendientes([h_ok] + DATOS), ESPERADAS)
    check("filtro: con K sin texto, igual que siempre",
          _pendientes([HEADER_REAL] + DATOS), ESPERADAS)

    h_mov = ["NUEVA 1", "NUEVA 2"] + h_ok
    d_mov = [["", ""] + d for d in DATOS]
    check("filtro: 2 columnas insertadas al principio (antes daba 0 falso)",
          _pendientes([h_mov] + d_mov), ESPERADAS)

    # Y la fila leída se acuerda de dónde grabar: ORDEN SAP quedó en V.
    m._get_sheet = lambda: _FakeSheet([h_mov] + d_mov)
    filas = m.leer_pendientes()
    check("la fila leida recuerda la columna ORDEN SAP movida",
          {f.col_orden_sap for f in filas}, {COL_T_ORDEN_SAP + 2})
finally:
    m._get_sheet = _orig_get_sheet
    m._leer_uris_col_L = _orig_uris
    m.cargar_registro_ordenes = _orig_registro

# 8) ESTADO sin título (P1 vacía, 28/10/2026): se reconoce por contenido.
ESTADOS = ["PENDIENTE DE EJECUCIÓN", "REALIZADO", "SOLICITADO",
           "PRESUPUESTO ENTREGADO"]
H_SIN_P = list(HEADER_REAL)
H_SIN_P[15] = ""
MUCHAS = [_fila(f"PLAZA {i}", str(30000 + i), _link(i), ESTADOS[i % 4], "")
          for i in range(40)]

logs.clear()
lg.setLevel(logging.WARNING)
cols = resolver_columnas(H_SIN_P, MUCHAS)
check("P1 vacia: ESTADO reconocido por contenido en P", cols["estado"], 15)
check("P1 vacia: deja el WARNING con la letra",
      any("celda P1" in x and "ESTADO" in x for x in logs), True)

logs.clear()
resolver_columnas(H_SIN_P, MUCHAS, avisar=False)
check("avisar=False: no repite el WARNING", logs, [])

# El texto no cambia entre corridas (el watcher deduplica por texto).
logs.clear()
resolver_columnas(H_SIN_P, MUCHAS[:25])
resolver_columnas(H_SIN_P, MUCHAS)
check("el WARNING es identico con distinta cantidad de filas",
      len(set(logs)), 1)

# Movida además de sin título: la sigue igual, porque mira contenido.
d_mov = [["", ""] + d for d in MUCHAS]
cols = resolver_columnas(["N1", "N2"] + H_SIN_P, d_mov)
check("P1 vacia + columnas movidas: ESTADO en R", cols["estado"], 17)


def _frena(nombre, header, datos):
    try:
        resolver_columnas(header, datos)
        check(nombre, "no frenó", "ColumnasEEVVError")
    except ColumnasEEVVError as e:
        check(nombre, "ESTADO" in str(e), True)


_frena("sin datos: frena como antes", H_SIN_P, None)
_frena("pocas filas (<20): frena", H_SIN_P, MUCHAS[:10])

# Dos columnas candidatas: no se elige ninguna.
dos = [r + [r[15]] for r in MUCHAS]
_frena("dos columnas de estados: frena", H_SIN_P + [""], dos)

# Columna con muchos valores ajenos: no es ESTADO.
mezcla = [list(r) for r in MUCHAS]
for i, r in enumerate(mezcla):
    if i % 3 == 0:
        r[15] = "otra cosa"
_frena("columna con 1/3 de valores ajenos: frena", H_SIN_P, mezcla)

# End to end: leer_pendientes con P1 vacía carga los mismos casos que con título.
try:
    h_sin = list(h_ok)
    h_sin[15] = ""
    relleno = [_fila(f"RELLENO {i}", "", "", ESTADOS[2 + i % 2], "")
               for i in range(20)]
    check("filtro: P1 vacia da los mismos pendientes que con titulo",
          _pendientes([h_sin] + DATOS + relleno),
          _pendientes([h_ok] + DATOS + relleno))
finally:
    m._get_sheet = _orig_get_sheet
    m._leer_uris_col_L = _orig_uris
    m.cargar_registro_ordenes = _orig_registro

print("=" * 70)
print("TODO OK" if not fallos else f"{fallos} FALLO(S)")
sys.exit(1 if fallos else 0)
