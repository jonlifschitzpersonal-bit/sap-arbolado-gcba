"""
Simulacro del error 613 que mató la corrida de puntuales del 24/08/2026 17:00.

    py test_titulo_ppu.py

No toca SAP: usa un doble del campo GUI con `MaxLength`, y ejercita
`sap_client._escribir_titulo_con_sufijo`.

Ese día el aviso S00919343/26 traía el título ya en 40/40 —'SANTA FE AV. Y
CARRANZA, ANGEL JUSTINIAN', que SUACI había cortado de 'JUSTINIANO'— y el flujo
le concatenaba ' PPU' sin mirar el largo del campo: `.Text` falló con
"invalid argument" (613) y la corrida terminó 0/1 avisos.

Lo que se fija acá, y que es la razón de no copiar `_set_ktext` de plantaciones:
**el sufijo nunca se recorta.** Truncar el resultado entero a 40 devuelve el
título original sin ' PPU', y como el flujo decide si ya procesó un aviso con
`endswith("PPU")`, ese aviso volvería a procesarse en cada corrida para siempre.
"""
from __future__ import annotations

import sys

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

from sap_client import _escribir_titulo_con_sufijo

fallos = []


class CampoFalso:
    """Doble de un campo GUI de SAP: rechaza lo que no entra, como el real."""

    def __init__(self, maxlength=40, texto=""):
        self.MaxLength = maxlength
        self.Text = texto
        self.escrito = None

    def __setattr__(self, nombre, valor):
        if nombre == "Text" and hasattr(self, "MaxLength"):
            if self.MaxLength and len(valor) > self.MaxLength:
                # Igual que SAP: com_error 613 "The method got an invalid argument".
                raise RuntimeError(
                    f"invalid argument: {len(valor)} > MaxLength {self.MaxLength}")
            object.__setattr__(self, "escrito", valor)
        object.__setattr__(self, nombre, valor)


class SesionFalsa:
    def __init__(self, campo):
        self._campo = campo

    def findById(self, _id):
        return self._campo


def check(nombre, obtenido, esperado):
    if obtenido == esperado:
        print(f"  OK   {nombre}")
    else:
        print(f"  FAIL {nombre}\n         esperado: {esperado!r}\n         obtenido: {obtenido!r}")
        fallos.append(nombre)


def escribir(base, sufijo=" PPU", maxlength=40):
    campo = CampoFalso(maxlength=maxlength)
    return _escribir_titulo_con_sufijo(SesionFalsa(campo), "id", base, sufijo), campo


def main() -> int:
    # --- 1. el caso real del 24/08/2026 --------------------------------------
    print("1. aviso S00919343/26 — título ya en 40/40")
    REAL = "SANTA FE AV. Y CARRANZA, ANGEL JUSTINIAN"
    check("el título de ese día medía 40", len(REAL), 40)
    valor, campo = escribir(REAL)
    check("entra en el campo", len(valor) <= 40, True)
    check("conserva el sufijo entero", valor.endswith(" PPU"), True)
    check("y por lo tanto vuelve a matchear endswith('PPU')",
          valor.strip().upper().endswith("PPU"), True)
    check("se escribió de verdad en el campo", campo.escrito, valor)
    check("queda legible", valor, "SANTA FE AV. Y CARRANZA, ANGEL JUSTI PPU")

    # --- 2. la trampa: truncar a ciegas ---------------------------------------
    # Es lo que haría copiar `_set_ktext` de plantaciones tal cual.
    print("\n2. por qué NO alcanza con truncar el resultado entero")
    a_ciegas = (REAL + " PPU")[:40]
    check("truncar a ciegas devuelve el título original", a_ciegas, REAL)
    check("  ...o sea que PIERDE el sufijo", a_ciegas.upper().endswith("PPU"), False)
    check("  y el flujo lo reprocesaría para siempre",
          a_ciegas.strip().upper().endswith("PPU"), False)
    check("el helper NO cae en eso", valor.upper().endswith("PPU"), True)

    # --- 3. títulos que sí entran no se tocan ---------------------------------
    print("\n3. títulos cortos: no se toca nada")
    for corto in ("ARAOZ 2396", "MONTIEL 4744", "A" * 36):
        v, _ = escribir(corto)
        check(f"'{corto[:18]}' queda intacto + sufijo", v, corto + " PPU")

    # --- 4. bordes ------------------------------------------------------------
    print("\n4. bordes del largo")
    v, _ = escribir("B" * 36)          # 36 + 4 = 40 justo
    check("36 chars entra exacto (40)", v, "B" * 36 + " PPU")
    check("  y mide 40", len(v), 40)
    v, _ = escribir("C" * 37)          # 37 + 4 = 41, se pasa por uno
    check("37 chars se recorta a 36", v, "C" * 36 + " PPU")
    check("  y mide 40", len(v), 40)

    # --- 5. sin MaxLength legible: no se inventa un largo ---------------------
    print("\n5. si no se puede leer MaxLength, no se trunca")
    campo = CampoFalso(maxlength=0)
    v = _escribir_titulo_con_sufijo(SesionFalsa(campo), "id", "D" * 50, " PPU")
    check("escribe sin recortar (comportamiento de antes)", v, "D" * 50 + " PPU")

    print()
    if fallos:
        print(f"{len(fallos)} FALLO(S): " + ", ".join(fallos))
        return 1
    print("todo OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
