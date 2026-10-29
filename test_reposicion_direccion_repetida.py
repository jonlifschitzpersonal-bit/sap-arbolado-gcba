"""
Reposición nueva sobre una dirección que ya tuvo una (26/10/2026).

    py test_reposicion_direccion_repetida.py

No toca SAP ni el Drive: reemplaza la hoja y el registro local por unos falsos.

Qué pasó. Darwin 1601 LA1, Darwin 1601 LA4 y Céspedes 2280 Exacta tuvieron su
ARRE/ARME el 10/08/2026 (filas 644, 643 y 487, en REOK). Después volvieron a
entrar como reposiciones nuevas, en otras filas, con la col D vacía. El registro
local las tenía por dirección y las frenaba como si fueran la misma orden.

Regla: si la orden del registro está COMPLETA (ARRE + ARME) y ya figura anotada
en OTRA fila del Sheet, la fila nueva se carga. Si al registro le falta el ARME
(el IW36 falló) o su orden no está anotada en ninguna otra fila (se cayó antes de
escribir al Drive), sigue frenando: ése es el agujero para el que existe.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

import reposiciones_client as rc

HEADER = ["n", "Direccion", "Aviso", "ARRE", "ARME", "Estado \nSAP", "Observaciones",
          "Especie", "Clave modelo"]


def fila(direccion, arre="", estado="INIC"):
    return ["", direccion, "", arre, "", estado, "REPOSICION REALIZADA", "Tipuana tipu", "AR-PEC2"]


HOJA = [
    ["banner"], HEADER, ["banner"],
    fila("Darwin 1601 LA1", arre="408360980", estado="REOK"),   # 4: la vieja
    fila("Darwin 1601 LA1"),                                    # 5: nueva -> se carga
    fila("Guatemala 9999 Exacta"),                              # 6: registro sin ARME -> frena
    fila("Uriarte 1 Exacta"),                                   # 7: completa, no anotada -> frena
]

REGISTRO = {
    "DARWIN 1601 LA1": {"direccion": "Darwin 1601 LA1", "fila": 4, "arre": "408360979", "arme": "408360980"},
    "GUATEMALA 9999 EXACTA": {"direccion": "Guatemala 9999 Exacta", "fila": 6, "arre": "111"},
    "URIARTE 1 EXACTA": {"direccion": "Uriarte 1 Exacta", "fila": 7, "arre": "222", "arme": "223"},
}


class HojaFalsa:
    def get_all_values(self):
        return HOJA


def resolver_columnas_falso(header):
    i = header.index
    return rc.ColsRepo(direccion=i("Direccion"), aviso=i("Aviso"), arre=i("ARRE"), arme=i("ARME"),
                       estado=i("Estado \nSAP"), observaciones=i("Observaciones"),
                       especie=i("Especie"), clave=i("Clave modelo"))


def main() -> int:
    fallas = []
    with tempfile.TemporaryDirectory() as tmp:
        reg = Path(tmp) / "reg.json"
        reg.write_text(json.dumps(REGISTRO), encoding="utf-8")
        rc.REGISTRO_ORDENES = reg
        rc._get_sheet = lambda: HojaFalsa()
        rc.resolver_columnas = resolver_columnas_falso

        pendientes = rc.leer_filas_pendientes()
        cargadas = [(f.direccion, f.row_index) for f in pendientes]
        if cargadas != [("Darwin 1601 LA1", 5)]:
            fallas.append(f"pendientes esperados [('Darwin 1601 LA1', 5)], salió {cargadas}")

        # Al crear la ARRE nueva, la orden vieja se archiva y el ARME viejo NO
        # queda pegado a la ARRE nueva (parecería completa sin el IW36).
        nueva = pendientes[0] if pendientes else None
        if nueva:
            rc.registrar_orden(nueva, arre="408390001")
            e = json.loads(reg.read_text(encoding="utf-8"))["DARWIN 1601 LA1"]
            if e.get("arre") != "408390001" or e.get("arme"):
                fallas.append(f"tras la ARRE nueva la entrada quedó {e}")
            if e.get("anteriores", [{}])[0].get("arme") != "408360980":
                fallas.append(f"la orden vieja no quedó archivada: {e}")
            # Con ARRE nueva y sin ARME, la fila nueva vuelve a frenarse.
            if [f.row_index for f in rc.leer_filas_pendientes()]:
                fallas.append("con la ARRE nueva sin ARME la fila volvió a pendientes")
            rc.registrar_orden(nueva, arre="408390001", arme="408390002")
            e = json.loads(reg.read_text(encoding="utf-8"))["DARWIN 1601 LA1"]
            if e.get("arme") != "408390002" or len(e.get("anteriores", [])) != 1:
                fallas.append(f"al completar el ARME la entrada quedó {e}")

    for f in fallas:
        print("FALLA:", f)
    print("OK" if not fallas else f"{len(fallas)} falla(s)")
    return 1 if fallas else 0


if __name__ == "__main__":
    os.chdir(Path(__file__).parent)
    sys.exit(main())
