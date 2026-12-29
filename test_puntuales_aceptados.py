# -*- coding: utf-8 -*-
"""
Puntuales aceptados (14/12/2026): el reparto con puntuales y los mensajes.

    py test_puntuales_aceptados.py

No toca SAP ni el Drive. Fija:
  - la regla de mes (Guido + Jonathan, 14/12/2026): todas las filas del reclamo
    con el MISMO mes de liquidación, y ese mes el en curso, el anterior o el siguiente;
  - que el reparto entre `main.py` y `main_puntuales_aceptados.py` sea disjunto
    y completo (una fila no la toman los dos ni queda sin que la tome ninguno);
  - que con la col T fuera de lugar todo vuelva a `main.py`, como antes;
  - que `cambiar de prestación y aceptado` no se cargue por ninguno de los dos
    mientras Guido no conteste quién cambia la prestación;
  - el canal de cada mensaje: col T inconsistente -> PDF de Guido; ARME que no
    quedó aceptado -> Telegram.
"""
from __future__ import annotations

import logging
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "_alertas"))

logging.disable(logging.CRITICAL)

from drive_client import (                                             # noqa: E402
    agrupar_pendientes, clasificar_aceptacion, aviso_se_acepta, repartir_aceptados,
    col_t_es_mes_de_liquidacion, msg_mes_liquidacion_inconsistente,
    condicion_canonica, _normalizar, ESTADOS_VALIDOS,
    COL_A, COL_B, COL_E, COL_O, COL_Q, COL_R, COL_T, COL_U, COL_V,
)
import drive_client as dc                                              # noqa: E402
from incidencias import extraer, filtrar_tecnicas, es_motivo_tecnico   # noqa: E402

HOY = date(2026, 12, 14)
ENERO = date(2027, 1, 5)
ANCHO = 24
_ok = _fail = 0


def check(nombre: str, obtenido, esperado) -> None:
    global _ok, _fail
    if obtenido == esperado:
        _ok += 1
        print(f"[OK ] {nombre}")
    else:
        _fail += 1
        print(f"[MAL] {nombre}\n       esperado={esperado!r}  obtenido={obtenido!r}")


def fila(direccion, aviso, estado, condicion, mes="", u="AR-PP01", v="AR-RP01"):
    r = [""] * ANCHO
    r[COL_A], r[COL_B], r[COL_E], r[COL_O] = direccion, aviso, estado, condicion
    r[COL_Q], r[COL_R], r[COL_T], r[COL_U], r[COL_V] = "fresno", "12", mes, u, v
    return r


def un_aviso(*filas):
    avisos = agrupar_pendientes(list(filas), filas_blancas=None)
    assert len(avisos) == 1, avisos
    return avisos[0]


print("--- regla de mes ---")
check("diciembre en diciembre -> se acepta",
      clasificar_aceptacion(un_aviso(fila("CHARCAS 4599", "S01324040/26", "INIC", "aceptado", "diciembre")), HOY),
      (True, ""))
check("noviembre en diciembre (mes anterior) -> se acepta",
      aviso_se_acepta(un_aviso(fila("X 1", "S1/26", "INIC", "aceptado", "noviembre")), HOY), True)
check("diciembre en enero (mes anterior, cambio de año) -> se acepta",
      aviso_se_acepta(un_aviso(fila("X 1", "S1/26", "INIC", "aceptado", "Diciembre ")), ENERO), True)
# Alexis, 29/12/2026: el mes siguiente también se acepta.
check("enero en diciembre (mes siguiente, cambio de año) -> se acepta",
      aviso_se_acepta(un_aviso(fila("X 1", "S1/26", "INIC", "aceptado", "Enero")), HOY), True)
check("febrero en enero (mes siguiente) -> se acepta",
      aviso_se_acepta(un_aviso(fila("X 1", "S1/26", "INIC", "aceptado", "febrero")), ENERO), True)
check("febrero en diciembre (dos meses después) -> no se acepta",
      aviso_se_acepta(un_aviso(fila("X 1", "S1/26", "INIC", "aceptado", "febrero")), HOY), False)
check("en diciembre, 'Enero' es el del año que viene",
      dc.periodo_de_aceptacion("Enero", HOY), ("01.01.2027", "31.01.2027", "01/2027"))
check("en enero, 'Enero' es el mismo", dc.periodo_de_aceptacion("Enero", ENERO)[2], "01/2027")
check("en enero, 'diciembre' es el del año anterior",
      dc.periodo_de_aceptacion("diciembre", ENERO)[2], "12/2026")
check("en diciembre, noviembre y diciembre siguen igual",
      [dc.periodo_de_aceptacion(m, HOY)[2] for m in ("noviembre", "Diciembre")], ["11/2026", "12/2026"])
check("en noviembre, 'diciembre' es el de este año",
      dc.periodo_de_aceptacion("diciembre", date(2026, 11, 30))[2], "12/2026")
check("octubre en diciembre (viejo) -> no se acepta y no se avisa",
      clasificar_aceptacion(un_aviso(fila("X 1", "S1/26", "INIC", "aceptado", "octubre")), HOY),
      (False, ""))
check("col T vacía -> no se acepta y no se avisa (lo normal)",
      clasificar_aceptacion(un_aviso(fila("X 1", "S1/26", "INIC", "aceptado")), HOY), (False, ""))

mixto = un_aviso(
    fila("PARAGUAY 5205", "S01325814/26", "INIC", "aceptado", "diciembre"),
    fila("", "S01325814/26", "", "segunda posicion", ""),
)
se, detalle = clasificar_aceptacion(mixto, HOY)
check("una fila con mes y otra sin -> no se acepta", se, False)
check("... y se avisa con las dos filas", "fila 2 = 'diciembre'" in detalle and "fila 3 = 'vacía'" in detalle, True)
check("meses distintos -> no se acepta",
      aviso_se_acepta(un_aviso(fila("X 1", "S1/26", "INIC", "aceptado", "diciembre"),
                               fila("", "S1/26", "", "segunda posicion", "noviembre")), HOY), False)
check("'Cancelado' en la col T -> no se acepta y se avisa",
      clasificar_aceptacion(un_aviso(fila("X 1", "S1/26", "INIC", "aceptado", "Cancelado")), HOY)[1] != "",
      True)
check("tres posiciones con el mismo mes -> se acepta",
      aviso_se_acepta(un_aviso(fila("PARAGUAY 5205", "S9/26", "INIC", "aceptado", "diciembre"),
                               fila("", "S9/26", "", "segunda posicion", "diciembre"),
                               fila("", "S9/26", "", "tercer posicion", "diciembre")), HOY), True)

print("\n--- reparto: disjunto y completo ---")
rows = [
    fila("CHARCAS 4599", "S01/26", "INIC", "aceptado", "diciembre"),
    fila("PARAGUAY 5205", "S02/26", "INIC", "aceptado", "diciembre"),
    fila("", "S02/26", "", "segunda posicion", ""),
    fila("BAEZ 739", "S03/26", "INIC", "aceptado", ""),
    fila("SOLER 4167", "S04/26", "INIC", "aceptado", "noviembre"),
    fila("ZOLA 5151", "S05/26", "INIC", "ACEPTADO.", "octubre"),
]
todos = agrupar_pendientes(rows, filas_blancas=None)
de_main = repartir_aceptados(todos, False, True, HOY)
de_acep = repartir_aceptados(todos, True, True, HOY)
n_main = {a.numero for a in de_main}
n_acep = {a.numero for a in de_acep}
check("aceptados = los de mes en curso/anterior", sorted(n_acep), ["S01/26", "S04/26"])
check("main.py = el resto", sorted(n_main), ["S02/26", "S03/26", "S05/26"])
check("disjuntos", n_main & n_acep, set())
check("completos", n_main | n_acep, {a.numero for a in todos})

print("\n--- col T fuera de lugar: todo a main.py, como antes ---")
check("aceptados no toma nada", repartir_aceptados(todos, True, False, HOY), [])
check("main.py toma todo", len(repartir_aceptados(todos, False, False, HOY)), len(todos))
hdr = [""] * ANCHO
hdr[COL_T] = "MES DE LIQUIDACION"
check("header en su lugar", col_t_es_mes_de_liquidacion([[], hdr]), True)
hdr2 = [""] * ANCHO
hdr2[COL_T + 1] = "MES DE LIQUIDACION"
check("header corrido una columna", col_t_es_mes_de_liquidacion([[], hdr2]), False)
hdr3 = [""] * ANCHO
hdr3[COL_T] = "Mes de liquidación"
check("header con acento y minúsculas también vale", col_t_es_mes_de_liquidacion([[], hdr3]), True)

print("\n--- cambiar prestación: sólo el texto del desplegable se carga (Guido, 14/12) ---")
for texto in ("cambiar de prestación y aceptado", "cambiar prestacion", "cambiar de prestacion"):
    canon = condicion_canonica(_normalizar(texto))
    check(f"'{texto}' no es una condición que se cargue", canon in ESTADOS_VALIDOS, False)
cp = agrupar_pendientes([fila("X 1", "S7/26", "INIC", "cambiar de prestación y aceptado", "diciembre")],
                        filas_blancas=None)
check("... y no arma ningún aviso, ni para main.py ni para aceptados", cp, [])
cp = agrupar_pendientes([
    fila("X 1", "S7/26", "INIC", "Cambiar prestacion y aceptado", "diciembre"),
    fila("X 1", "S7/26", "", "segunda posicion", "diciembre"),
    fila("X 2", "S8/26", "INIC", "Aceptado", "diciembre"),
    fila("X 3", "S9/26", "", "Cambiar prestacion y aceptado", "diciembre")], filas_blancas=None)
# Con la col E vacía también abre (Alexis, 21/12/2026: el reclamo siempre está en INIC).
check("el del desplegable entra con su 2ª posición; con la col E vacía también",
      [(a.numero, len(a.posiciones), a.cambiar_prestacion) for a in cp],
      [("S7/26", 2, True), ("S8/26", 1, False), ("S9/26", 1, True)])
check("y se reparte por mes como cualquier aceptado",
      [a.numero for a in repartir_aceptados(cp, True, True, HOY)], ["S7/26", "S8/26", "S9/26"])

print("\n--- canales ---")
msg = msg_mes_liquidacion_inconsistente(mixto, detalle)
check("col T inconsistente: no es técnico", es_motivo_tecnico(msg), False)
incs = extraer("2026-12-14 13:02:28,490 [WARNING] " + msg)
check("col T inconsistente: una incidencia", len(incs), 1)
if incs:
    check("col T inconsistente: va al PDF (no a Telegram)", bool(filtrar_tecnicas(incs, "puntuales")), False)
    check("col T inconsistente: identificada por dirección + aviso",
          "S01325814/26" in incs[0].ident and "PARAGUAY" in incs[0].ident, True)

err = ("Aviso S01305166/26 (GUATEMALA 4477, fila 145): ARME 408406300 creado pero status "
       "'EJEC', no ACEP — se anotó la orden sin marcar REOK (queda PROG); revisar a mano")
check("ARME que no quedó aceptado: es técnico (Telegram)", es_motivo_tecnico(err), True)
err2 = ("Aviso S01305166/26 (GUATEMALA 4477, fila 145): orden 408406299 creada pero el ARME no "
        "se creó — crearlo a mano (IW36, aceptado) y anotar C, D y E en el Drive")
check("ARME no creado: es técnico (Telegram)", es_motivo_tecnico(err2), True)

print("\n--- hermanas sin ESTADO: el caso espera (COSTA 3055, 14/12/2026) ---")
from drive_client import (                                             # noqa: E402
    hermanas_sin_listo, filtrar_hermanas_sin_listo, msg_hermanas_sin_listo, COL_C, COL_D,
)
principal = fila("COSTA, EDUARDO 3055", "S01324623/26", "INIC", "Aceptado", "diciembre")
sin_estado = fila("", "S01324623/26", "INIC", "", "diciembre")
lote = [principal, sin_estado, sin_estado]
av = un_aviso(*lote)
check("la 1ª pasada arma el aviso con la fila lista sola", [p.row_index for p in av.posiciones], [2])
check("las filas 3 y 4 sin ESTADO frenan el caso", hermanas_sin_listo(av, lote), [3, 4])
check("... y el filtro lo saca del lote", filtrar_hermanas_sin_listo([av], lote), [])

listas = [principal, fila("", "S01324623/26", "INIC", "segunda posicion", "diciembre")]
av2 = un_aviso(*listas)
check("con todas las filas listas, no frena", hermanas_sin_listo(av2, listas), [])

cancelada = [principal, fila("", "S01324623/26", "INIC", "cancelado", "diciembre")]
check("una hermana cancelada no frena", hermanas_sin_listo(un_aviso(*cancelada), cancelada), [])

resuelta = fila("", "S01324623/26", "", "", "diciembre")
con_resuelta = [principal, resuelta]
av3 = un_aviso(*con_resuelta)
check("col E vacía y NO blanca (ya resuelta) no frena",
      hermanas_sin_listo(av3, con_resuelta, filas_blancas={2}), [])
check("col E vacía y blanca, sin ESTADO, frena",
      hermanas_sin_listo(av3, con_resuelta, filas_blancas={2, 3}), [3])

con_orden = fila("", "S01324623/26", "INIC", "", "diciembre")
con_orden[COL_C], con_orden[COL_D] = "408406709", "408406712"
check("una fila que ya tiene orden no frena", hermanas_sin_listo(av, [principal, con_orden]), [])

otro = [principal, fila("OTRA 1", "S09999999/26", "INIC", "", "diciembre")]
check("una fila de OTRO aviso no frena", hermanas_sin_listo(un_aviso(principal), otro), [])

msg_h = msg_hermanas_sin_listo(av, [3, 4])
check("hermanas sin ESTADO: no es técnico", es_motivo_tecnico(msg_h), False)
incs_h = extraer("2026-12-14 13:11:40,314 [WARNING] " + msg_h)
check("hermanas sin ESTADO: una incidencia", len(incs_h), 1)
if incs_h:
    check("hermanas sin ESTADO: va al PDF (no a Telegram)",
          bool(filtrar_tecnicas(incs_h, "puntuales_aceptados")), False)
    check("hermanas sin ESTADO: identificada por dirección + aviso",
          "S01324623/26" in incs_h[0].ident and "COSTA" in incs_h[0].ident, True)

print("\n" + "=" * 70)
print(f"{_ok}/{_ok + _fail} OK")
sys.exit(1 if _fail else 0)
