"""
Simulacro del choque del 18/08/2026 sobre la guarda anti-duplicado de puntuales.

    py test_guarda_orden_puntuales.py

No toca SAP ni el Drive: arma las filas a mano y ejercita
`drive_client.filtrar_ya_cargados`.

Ese día Ale creó a mano la orden 408363281 para el aviso S00899053/26 (ZABALA
2112 / 2136) y la escribió en la col C, pero dejó la col E en INIC. El filtro de
pendientes mira sólo la col E, así que el flujo fue a IW22 a crearle una SEGUNDA
orden. Zafamos de casualidad: SAP no mostró el popup de clase de orden (el aviso
ya tenía una) y la corrida se cortó sola. Una orden de más se liquida y se paga.

Con la guarda puesta, ese aviso NO se procesa.
"""
from __future__ import annotations

import sys

from drive_client import Aviso, Posicion, filtrar_ya_cargados

# Índices de la solapa PUNTUALES: A=direccion, B=aviso, C=ARRE, D=ARME, E=estado.
ANCHO = 22


def fila(direccion: str, aviso: str, orden: str = "", estado: str = "INIC") -> list[str]:
    r = [""] * ANCHO
    r[0], r[1], r[2], r[4] = direccion, aviso, orden, estado
    return r


def aviso_de(numero: str, filas: list[int], direccion: str = "") -> Aviso:
    av = Aviso(numero=numero)
    for f in filas:
        av.posiciones.append(Posicion(
            row_index=f, aviso=numero, especie="fresno", altura="10",
            clave_poda="AR-PP01", clave_retiro="AR-RP01", condicion="aceptado",
            estado="INIC", direccion=direccion))
    return av


def correr(nombre: str, avisos: list[Aviso], data_rows: list[list[str]],
           esperados: list[str]) -> int:
    print("=" * 72)
    print(nombre)
    obtenido = [a.numero for a in filtrar_ya_cargados(avisos, data_rows)]
    ok = obtenido == esperados
    print(f"  procesables esperados={esperados}  obtenidos={obtenido}")
    print(f"  => {'OK' if ok else '*** FAIL ***'}\n")
    return 0 if ok else 1


def main() -> int:
    fallos = 0

    # 1. El escenario exacto del 18/08: las 3 filas del aviso ya traen la orden
    #    que Ale creó a mano, pero la col E sigue en INIC.
    data_rows = [
        fila("SINCLAIR 2955 ex", "S00899905/26"),
        fila("SINCLAIR 2955 LA1", "S00899905/26"),
        fila("SINCLAIR 2955 LD1", "S00899905/26"),
        fila("ZABALA 2112 LD1", "S00899053/26", "408363281"),
        fila("ZABALA 2112 EX", "S00899053/26", "408363281"),
        fila("ZABALA 2136", "S00899053/26", "408363281"),
    ]
    fallos += correr(
        "18/08: aviso con orden ya cargada a mano en la col C",
        [aviso_de("S00899905/26", [2], "SINCLAIR 2955 ex"),
         aviso_de("S00899053/26", [5, 6, 7], "ZABALA 2112 LD1")],
        data_rows,
        ["S00899905/26"])

    # 2. Aviso a medio cargar: una fila ya cargada (PROG) y otra que quedó en INIC.
    #    Es el caso peligroso — el aviso entero tiene que quedar afuera.
    data_rows = [
        fila("ZABALA 2112 LD1", "S00899053/26", "408363281", "PROG"),
        fila("ZABALA 2136", "S00899053/26", "", "INIC"),
    ]
    fallos += correr(
        "aviso a medio cargar: una posición en PROG con orden, otra en INIC",
        [aviso_de("S00899053/26", [3], "ZABALA 2136")],
        data_rows,
        [])

    # 3. Sin orden en la col C no se saltea nada, y la orden de OTRO aviso no molesta.
    data_rows = [
        fila("ZABALA 2112 LD1", "S00899053/26"),
        fila("SINCLAIR 2955 ex", "S00899905/26", "408363282", "PROG"),
    ]
    fallos += correr(
        "col C vacía: el aviso se procesa normalmente",
        [aviso_de("S00899053/26", [2], "ZABALA 2112 LD1")],
        data_rows,
        ["S00899053/26"])

    print("=" * 72)
    print(f"{3 - fallos}/3 OK")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
