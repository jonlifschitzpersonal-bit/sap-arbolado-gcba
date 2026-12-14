# -*- coding: utf-8 -*-
"""
Las posiciones 2ª/3ª de un mismo reclamo vienen con la col E VACÍA.

    py test_posiciones_hermanas.py

No toca SAP ni el Drive: arma las filas a mano y ejercita `agrupar_pendientes`,
`detectar_posiciones_huerfanas` y `localizar_filas_para_escribir`.

El caso que lo destapó (25/08/2026): el backup del Sheet de las 13:01 del 24/08
—tomado ANTES de la corrida— tenía las dos filas de MALABIA 2222 presentes:

    206, MALABIA 2222 ex , S00922183/26, , , INIC, aceptado
    207, MALABIA 2222 LA1, S00922183/26, , ,     , segunda posicion   <- col E vacía

La corrida de las 13:01 creó la orden 408365264 con UNA sola posición
(`reportes/historial_2026-08-24.json`), porque el filtro pedía `col E == INIC`
literal. La fila 207 no volvió nunca más al lote: la 206 pasó a PROG y el aviso
dejó de estar pendiente. La orden se liquida por menos árboles de los relevados.

No es la "hermana tardía" de corte de raíz: las dos filas estaban desde el vamos.
"""
from __future__ import annotations

import sys

from drive_client import (
    agrupar_pendientes, detectar_posiciones_huerfanas, filtrar_ya_cargados,
    localizar_filas_para_escribir, es_blanco,
    COL_A, COL_B, COL_C, COL_D, COL_E, COL_O, COL_Q, COL_R, COL_U, COL_V,
)

ANCHO = 24   # A..X (ESTADO insertado en la O el 14/12/2026)
fallos = 0


def fila(direccion: str, aviso: str, estado: str, condicion: str,
         orden: str = "", arme: str = "", u: str = "", v: str = "") -> list[str]:
    r = [""] * ANCHO
    r[COL_A], r[COL_B], r[COL_C], r[COL_D], r[COL_E] = direccion, aviso, orden, arme, estado
    r[COL_O], r[COL_Q], r[COL_R], r[COL_U], r[COL_V] = condicion, "platano", "20", u, v
    return r


def check(nombre: str, obtenido, esperado) -> None:
    global fallos
    ok = obtenido == esperado
    if not ok:
        fallos += 1
    print(f"  {'OK  ' if ok else 'FAIL'} {nombre}")
    if not ok:
        print(f"       esperado={esperado}")
        print(f"       obtenido={obtenido}")


def filas_de(avisos, numero):
    for a in avisos:
        if a.numero == numero:
            return [p.row_index for p in a.posiciones]
    return None


# --------------------------------------------------------------------------
print("=" * 78)
print("1. MALABIA 2222 — el caso real del 24/08/2026")
print("=" * 78)
# Las filas arrancan en la 2: data_rows[0] es la fila 2 de la hoja.
malabia = [fila("", "", "", "")] * 203 + [
    fila("MALABIA 2222 ex", "S00922183/26", "INIC", "aceptado", v="AR-RP02"),
    fila("MALABIA 2222 LA1", "S00922183/26", "", "segunda posicion"),
]
av = agrupar_pendientes(malabia)
check("las dos filas entran como UNA orden de 2 posiciones",
      filas_de(av, "S00922183/26"), [205, 206])
# Desde el 26/11/2026 (Guido) la 2ª/3ª posición NO se autocompleta: U y V
# vacías quedan vacías y `filtrar_claves_faltantes` frena el caso.
check("la V de la 2ª posición queda vacía (no se inventa)",
      [p.clave_retiro for p in av[0].posiciones], ["AR-RP02", ""])
check("no hay posiciones huérfanas: el aviso todavía no tiene orden",
      detectar_posiciones_huerfanas(malabia), [])

# --------------------------------------------------------------------------
print()
print("=" * 78)
print("2. Una fila con col E vacía NO puede abrir un aviso por su cuenta")
print("=" * 78)
suelta = [fila("SINCLAIR 2955 LA1", "S00899905/26", "", "segunda posicion")]
check("sin ninguna fila en INIC, el aviso no entra al lote",
      agrupar_pendientes(suelta), [])

# El aviso ya tiene orden: la hermana NO se carga (duplicaría), se informa.
sinclair = [
    fila("SINCLAIR 2955 ex", "S00899905/26", "PROG", "aceptado",
         orden="408363282", arme="408363285"),
    fila("SINCLAIR 2955 LA1", "S00899905/26", "", "segunda posicion"),
    fila("SINCLAIR 2955 LD1", "S00899905/26", "", "tercera posicion"),
]
check("con la principal ya en PROG, no se procesa nada",
      agrupar_pendientes(sinclair), [])
huerfanas = detectar_posiciones_huerfanas(sinclair)
check("las dos hermanas se informan como posiciones faltantes", len(huerfanas), 2)
check("el mensaje nombra la fila, la dirección y la orden a completar",
      all("408363282" in h for h in huerfanas)
      and "Fila 3 (SINCLAIR 2955 LA1" in huerfanas[0], True)

# Una fila con ARME pero sin ARRE ya se cargó: el Drive quedó a medio escribir.
a_medio = [
    fila("COSTA RICA 4840 exacta", "S00739574/26", "REOK", "aceptado", orden="408346255"),
    fila("COSTA RICA 4840 LA1", "S00739574/26", "REOK", "segunda posicion", arme="408346256"),
]
check("una fila con ARME no cuenta como posición faltante",
      detectar_posiciones_huerfanas(a_medio), [])

# --------------------------------------------------------------------------
print()
print("=" * 78)
print("3. `tercer posicion` — sin la 'a', como está escrito en el Sheet")
print("=" * 78)
charcas = [
    fila("CHARCAS 4986 LA1", "S00730288/26", "INIC", "aceptado"),
    fila("CHARCAS 4986 LA3", "S00730288/26", "", "TERCER POSICION"),
]
av = agrupar_pendientes(charcas)
check("la variante entra igual que 'tercera posicion'",
      filas_de(av, "S00730288/26"), [2, 3])
# Desde el 26/11/2026 (Guido) la 2ª/3ª posición NO se autocompleta: U y V
# vacías quedan vacías y `filtrar_claves_faltantes` frena el caso.
check("y no se le inventan claves",
      (av[0].posiciones[1].clave_poda, av[0].posiciones[1].clave_retiro), ("", ""))

# --------------------------------------------------------------------------
print()
print("=" * 78)
print("3-bis. El fondo BLANCO manda sobre las columnas (Guido, 25/08/2026)")
print("=" * 78)
# Una fila de 2ª posición en verde ya se resolvió, aunque en el Sheet no tenga nº
# de orden. Sin este criterio, `detectar_posiciones_huerfanas` daba 6 falsos
# positivos el 25/08/2026 (filas 42, 43, 51, 81, 83, 141: verdes y en REOK).
verde = [
    fila("CHARCAS 4986 LA1", "S00730288/26", "REOK", "aceptado", orden="408340201"),
    fila("CHARCAS 4986 LA2", "S00730288/26", "REOK", "SEGunda posicion"),
]
check("una hermana que NO está en blanco no se informa como faltante",
      detectar_posiciones_huerfanas(verde, filas_blancas={2}), [])
check("la misma fila, en blanco, sí se informa",
      len(detectar_posiciones_huerfanas(verde, filas_blancas={2, 3})), 1)

# Ídem en la 2ª pasada del filtro: no se suma una posición ya resuelta.
malabia_pintada = malabia[:]
check("una fila de col E vacía que no está en blanco no se suma",
      filas_de(agrupar_pendientes(malabia_pintada, filas_blancas={205}), "S00922183/26"),
      [205])
check("y en blanco sí se suma",
      filas_de(agrupar_pendientes(malabia_pintada, filas_blancas={205, 206}), "S00922183/26"),
      [205, 206])

# Si el color no se pudo leer, `leer_avisos_pendientes` pasa set(): no se suma nada.
check("sin color legible, la 2ª pasada no suma (ante la duda, no cargar de más)",
      filas_de(agrupar_pendientes(malabia_pintada, filas_blancas=set()), "S00922183/26"),
      [205])

check("es_blanco: sin formato es blanco", es_blanco(None), True)
check("es_blanco: verde no", es_blanco((0.58, 0.77, 0.49)), False)

# --------------------------------------------------------------------------
print()
print("=" * 78)
print("4. La guarda anti-duplicado sigue mandando")
print("=" * 78)
# El caso del 18/08/2026: orden creada a mano, col E olvidada en INIC.
zabala = [
    fila("ZABALA 2112", "S00899053/26", "INIC", "aceptado", orden="408363281"),
    fila("ZABALA 2136", "S00899053/26", "", "segunda posicion"),
]
av = agrupar_pendientes(zabala)
check("agrupar toma las 2 filas...", filas_de(av, "S00899053/26"), [2, 3])
check("...pero la guarda las frena: el aviso ya tiene orden",
      filtrar_ya_cargados(av, zabala), [])

# --------------------------------------------------------------------------
print()
print("=" * 78)
print("5. Desfase de filas con una hermana de col E vacía")
print("=" * 78)
# Si `localizar_filas_para_escribir` reubicara pidiendo sólo INIC, encontraría 1
# fila donde hay 2 posiciones, no cerraría la cuenta y abortaría la escritura de
# una orden YA creada en SAP.
# OJO con los índices: `agrupar_pendientes` recibe data_rows (sin header) y numera
# desde 2; `localizar_filas_para_escribir` recibe el snapshot ENTERO y numera desde
# 1. El header va adelante para que las dos numeraciones den la misma fila de hoja.
av = agrupar_pendientes(malabia)
HEADER = [fila("Direccion", "Aviso", "Estado SAP", "Observaciones")]

filas, ok = localizar_filas_para_escribir(HEADER + malabia, av[0].posiciones)
check("sin desfase, devuelve las filas cacheadas", (filas, ok), ([205, 206], True))

fresco = HEADER + [fila("", "", "", "")] * 2 + malabia  # insertaron 2 filas arriba
filas, ok = localizar_filas_para_escribir(fresco, av[0].posiciones)
check("con desfase, reubica las 2 filas corridas", (filas, ok), ([207, 208], True))

# Y si no cierra la cuenta, sigue sin escribir.
recortado = HEADER + [fila("", "", "", "")] * 2 + malabia[:-1]
filas, ok = localizar_filas_para_escribir(recortado, av[0].posiciones)
check("si falta una fila, NO escribe", (filas, ok), ([], False))

# --------------------------------------------------------------------------
print()
print("=" * 78)
print(f"{'TODO OK' if not fallos else f'*** {fallos} FALLO(S) ***'}")
print("=" * 78)
sys.exit(1 if fallos else 0)
