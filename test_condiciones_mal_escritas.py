# -*- coding: utf-8 -*-
"""
La col O la escribe a mano el inspector: typos y variantes de la misma condición.

    py test_condiciones_mal_escritas.py

No toca SAP ni el Drive: arma las filas a mano.

Dos cosas se fijan acá, las dos del 31/08/2026 (Jonathan), las dos con el mismo
modo de falla — una redacción que el filtro no reconoce se come la fila:

1. `denegaod no hay motivos de poda` (ACUÑA DE FIGUEROA 1637 / S00930072/26).
   No matcheaba el prefijo `denegado`, así que `drive_client` no la cargaba y
   `_cancelar_denegados` tampoco la cancelaba: quedaba en un limbo, reapareciendo
   en el PDF de Guido corrida tras corrida sin que nadie pudiera resolverla.
   Los DOS módulos comparan ahora con `es_condicion_no_se_carga`, así que no
   pueden volver a contradecirse.

2. `2da posicion` / `3ra posicion` — la misma condición que `segunda`/`tercera`,
   con el número. Al 31/08 había 4 filas así (229, 230, 232 y 233: FITZ ROY
   2406 y GASCON 1744/1750) en blanco, col E vacía y con la orden del reclamo ya
   creada. `detectar_posiciones_huerfanas` filtra por `ESTADOS_VALIDOS`, así que
   no se cargaban NI se reportaban: dos órdenes liquidándose por menos árboles
   de los relevados, en silencio.
"""
from __future__ import annotations

import sys

from drive_client import (
    agrupar_pendientes, detectar_posiciones_huerfanas,
    es_condicion_no_se_carga, _condicion_alertable, _normalizar, condicion_canonica,
    ESTADOS_VALIDOS, DEFAULT_V_POR_CONDICION,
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
print("1. `denegaod` — el typo real de la fila 209 (31/08/2026)")
print("=" * 78)
check("el typo cuenta como denegado",
      es_condicion_no_se_carga(_normalizar("denegaod no hay motivos de poda")), True)
check("y por lo tanto NO se alerta como condición rara",
      _condicion_alertable(_normalizar("denegaod no hay motivos de poda")), False)
check("el bien escrito sigue contando",
      es_condicion_no_se_carga(_normalizar("Denegado. No se observa conflicto")), True)
check("con tilde y mayúsculas también",
      es_condicion_no_se_carga(_normalizar("DENEGADO ya se realizó la poda")), True)
check("cancelado, igual",
      es_condicion_no_se_carga(_normalizar("cancelado por el vecino")), True)

print()
print("  -- otros typos de una sola edición --")
for variante in ("denegao", "dnegado", "denegadoo", "deneagdo", "denegada",
                 "cancelado", "cancelaod"):
    check(f"{variante!r} cuenta como denegado/cancelado",
          es_condicion_no_se_carga(_normalizar(f"{variante} sin motivo")), True)

print()
print("  -- lo que NO tiene que agarrar --")
# Si el fuzzy se comiera una de estas, una fila que hay que CARGAR se cancelaría.
for condicion in ("aceptado", "segunda posicion", "tercera posicion",
                  "tercer posicion", "2da posicion", "3ra posicion"):
    check(f"{condicion!r} NO es denegado",
          es_condicion_no_se_carga(condicion), False)
# Las redacciones libres reales que hoy quedan en limbo y las decide Guido:
# tienen que seguir llegando al PDF, no cancelarse solas.
for condicion in ("cambiar prestacion", "lineal con hidro",
                  "asociar a s00336339/26 es la misma que reclama",
                  "ya fue realizado con otro reclamo", "nada que ver con arbolado"):
    check(f"{condicion!r} NO es denegado",
          es_condicion_no_se_carga(condicion), False)
    check(f"{condicion!r} sigue alertándose",
          _condicion_alertable(condicion), True)
check("la col O vacía no alerta (137 filas sin relevar)",
      _condicion_alertable(""), False)

# --------------------------------------------------------------------------
print()
print("=" * 78)
print("2. `2da posicion` / `3ra posicion` — FITZ ROY y GASCON (31/08/2026)")
print("=" * 78)
check("2da posicion es una condición que se carga",
      "2da posicion" in ESTADOS_VALIDOS, True)
check("3ra posicion también",
      "3ra posicion" in ESTADOS_VALIDOS, True)
check("y a 2da le corresponde AR-RP02",
      DEFAULT_V_POR_CONDICION["2da posicion"], "AR-RP02")
check("y a 3ra, AR-RP03",
      DEFAULT_V_POR_CONDICION["3ra posicion"], "AR-RP03")

print()
print("  -- entran igual que las escritas con palabra --")
fitzroy = [
    fila("FITZ ROY 2456 LA1", "S00938693/26", "INIC", "aceptado", v="AR-RP03"),
    fila("FITZ ROY 2406 LD1", "S00938693/26", "", "2da posicion"),
    fila("FITZ ROY 2406 EX", "S00938693/26", "", "3ra posicion"),
]
av = agrupar_pendientes(fitzroy)
check("las 3 filas del aviso entran juntas",
      filas_de(av, "S00938693/26"), [2, 3, 4])
# Desde el 26/11/2026 (Guido) la 2ª/3ª posición NO se autocompleta: U y V
# vacías quedan vacías y `filtrar_claves_faltantes` frena el caso.
check("la 2da y la 3ra no inventan claves",
      [(p.clave_poda, p.clave_retiro) for p in av[0].posiciones[1:]], [("", ""), ("", "")])

# --------------------------------------------------------------------------
print()
print("=" * 78)
print("3. El caso real: la orden YA existe -> posición huérfana, no carga nueva")
print("=" * 78)
# Así estaban FITZ ROY y GASCON en el Sheet al 31/08: la principal en PROG con su
# orden, las hermanas en blanco y sin C/D. No hay que crear una orden nueva —eso
# la duplicaría—, hay que reportarlas para que `_completar_ordenes` las agregue.
huerfanas = [
    fila("FITZ ROY 2456 LA1", "S00938693/26", "PROG", "aceptado",
         orden="408366725", arme="408366726"),
    fila("FITZ ROY 2406 LD1", "S00938693/26", "", "2da posicion"),
    fila("FITZ ROY 2406 EX", "S00938693/26", "", "3ra posicion"),
]
msgs = detectar_posiciones_huerfanas(huerfanas, filas_blancas={3, 4})
check("se detectan las 2 posiciones que le faltan a la orden", len(msgs), 2)
check("y nombran la orden a completar",
      all("408366725" in m for m in msgs), True)
check("identificadas por dirección + aviso, no sólo por nº de fila",
      "FITZ ROY 2406 LD1" in msgs[0] and "S00938693/26" in msgs[0], True)

# El fondo manda: si la fila está coloreada, ya se resolvió (Guido, 25/08/2026).
# Es el caso de las 4 de Nicaragua, que YA estaban cargadas al 31/08.
nicaragua = [
    fila("Nicaragua 6022", "S00940900/26", "REOK", "aceptado",
         orden="408366789", arme="408366790"),
    fila("Nicaragua 6028", "S00940900/26", "REOK", "2da posicion", arme="408366790"),
    fila("Nicaragua 6042", "S00940900/26", "REOK", "3ra posicion", arme="408366790"),
]
check("las de Nicaragua NO se reportan: tienen ARME y no están en blanco",
      detectar_posiciones_huerfanas(nicaragua, filas_blancas=set()), [])
check("y tampoco vuelven al lote de carga (REOK, no INIC ni vacía)",
      agrupar_pendientes(nicaragua), [])

# --------------------------------------------------------------------------
print()
print("=" * 78)
print("4. `ACEPTADO.` / `ACEPTADO. EI Y BC` — aceptado + una nota (13/10/2026)")
print("=" * 78)
# Las 5 filas reales del informe de la semana del 05/10.
for texto in ("ACEPTADO.", "aceptado", "Aceptado", "ACEPTADO. EI Y BC",
              "ACEPTADO. EI CON EDIFICIO",
              "ACEPTADO. EJEMPLAR EN ORO 1887 EX.\nNecesitan que se realice antes del 16/10"):
    check(f"{texto[:30]!r} se carga como aceptado",
          condicion_canonica(_normalizar(texto)), "aceptado")

print()
print("  -- lo que NO tiene que agarrar --")
# Sólo cuenta la PRIMERA palabra: estas dos son las filas 124 y 125 de ese día.
denegado = _normalizar("DENEGADO. YA ESTA ACEPTADO CON OTRO RECLAMO")
check("'denegado. ya esta aceptado ...' sigue siendo denegado",
      condicion_canonica(denegado) == denegado and es_condicion_no_se_carga(denegado), True)
for texto in ("no aceptado", "aceptar con reservas", "cambio de prestacion. emergencia",
              "asociar al informe de plaza peru"):
    check(f"{texto!r} NO pasa a aceptado", condicion_canonica(texto), texto)
for texto in ("segunda posicion", "3ra posicion", ""):
    check(f"{texto!r} queda igual", condicion_canonica(texto), texto)

print()
print("  -- entran al lote, con la clave de retiro de 'aceptado' --")
oct13 = [
    fila("SOLDADO DE LA INDEPENDENCIA 750", "S01059175/26", "INIC", "ACEPTADO."),
    fila("MALABIA 2162", "S01075172/26", "INIC", "ACEPTADO. EI Y BC"),
    fila("NICARAGUA 4966", "S01097490/26", "INIC", "CAMBIO DE PRESTACION. EMERGENCIA"),
    fila("11 DE SEPTIEMBRE DE 1888 1071", "S01105547/26", "INIC",
         "DENEGADO. YA ESTA ACEPTADO CON OTRO RECLAMO"),
]
av = agrupar_pendientes(oct13)
check("entran las dos aceptadas y nada más",
      [a.numero for a in av], ["S01059175/26", "S01075172/26"])
# Las claves vacías no se inventan, tampoco la U de la 1ª (Alexis, 18/12/2026).
check("con las claves vacías, sin inventar ninguna",
      [(a.posiciones[0].clave_poda, a.posiciones[0].clave_retiro) for a in av],
      [("", ""), ("", "")])
check("y la condición que viaja es la que escribió el inspector",
      av[1].posiciones[0].condicion, "ACEPTADO. EI Y BC")

# --------------------------------------------------------------------------
print()
print("=" * 78)
print("4. `denegado` en cualquier parte del texto (Jonathan, 03/11/2026)")
print("=" * 78)
# BULLRICH 300 / S01159434/26: llegó 9 veces al PDF como condición no reconocida.
for texto in ("Reclamo por semaforo. denegado.",
              "reclamo por semaforo, denegado por la empresa",
              "no corresponde poda: DENEGADO",
              "reclamo por semaforo. denegaod",       # typo, en el medio
              "ya se poda la proxima semana. denegada"):
    c = _normalizar(texto)
    check(f"{texto!r} es denegado", es_condicion_no_se_carga(c), True)
    check(f"{texto!r} no se alerta", _condicion_alertable(c), False)
# Aceptado con la col E vacía: se CARGA como si dijera INIC (Alexis, 21/12/2026),
# salvo que el reclamo ya tenga orden o la fila no esté en blanco.
sin_e = [
    fila("MAURE 2258", "S01342573/26", "", "Aceptado"),                          # fila 2: sí
    fila("MAURE 2258", "S01342573/26", "", "segunda posicion"),                  # se suma
    fila("ESLOVENIA 1985", "S01344868/26", "", "Cambiar prestacion y aceptado"),  # fila 4: sí
    fila("CON INIC", "S00000001/26", "INIC", "segunda posicion"),
    fila("CON INIC", "S00000001/26", "", "Aceptado"),                            # una sola vez
    fila("CON ORDEN", "S00000002/26", "PROG", "Aceptado", orden="408400000"),
    fila("CON ORDEN", "S00000002/26", "", "Aceptado"),                           # no: tiene orden
    fila("DENEGADA", "S00000003/26", "", "Denegado"),
    fila("YA RESUELTA", "S00000004/26", "", "Aceptado"),                          # fila 10: con color
    fila("SOLO 2DA", "S00000005/26", "", "segunda posicion"),                    # no abre sola
]
lote = {a.numero: [p.row_index for p in a.posiciones]
        for a in agrupar_pendientes(sin_e, {2, 3, 4, 5, 6, 7, 8, 9, 11})}
check("col E vacía: se cargan los que nadie toma, con sus posiciones", lote,
      {"S01342573/26": [2, 3], "S01344868/26": [4], "S00000001/26": [5, 6]})
check("sin poder leer el color, una E vacía no abre nada",
      [a.numero for a in agrupar_pendientes(sin_e, set())], ["S00000001/26"])
# Pegado a lo que sigue, con carácter raro o mal escrito (13/11/2026)
for texto in ("ACEPTADO.MISMO RECLAMO QUE S00938196/26", "aceptado-ei", "*aceptado*",
              "acpetado", "aceptdo. EI", "ACEPTADO,ver foto", "aseptado"):
    check(f"{texto!r} se carga como aceptado",
          condicion_canonica(_normalizar(texto)), "aceptado")
# Si dice "aceptado" y "denegado", manda el denegado: si no, la misma fila
# crearía una orden (puntuales) Y se cancelaría el aviso (_cancelar_denegados).
mixto = _normalizar("ACEPTADO. luego denegado por la empresa")
check("'aceptado ... denegado' NO pasa a aceptado", condicion_canonica(mixto), mixto)
check("'aceptado ... denegado' es denegado", es_condicion_no_se_carga(mixto), True)
# "cancelado" sigue mirando sólo la primera palabra: no se pidió más.
check("'ya fue cancelado' en el medio NO cuenta",
      es_condicion_no_se_carga("reclamo ya fue cancelado"), False)

# --------------------------------------------------------------------------
print()
print("=" * 78)
print(f"{'TODO OK' if not fallos else f'*** {fallos} FALLO(S) ***'}")
print("=" * 78)
sys.exit(1 if fallos else 0)
