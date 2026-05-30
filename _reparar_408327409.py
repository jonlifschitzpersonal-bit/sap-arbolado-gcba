"""
Reparación puntual de la orden 408327409 (aviso S00462133/26).
Le agrega la operación AR-PP01 + AR-RP01 + Ampliación (bahuinia, altura 3) que se
perdió cuando el script de completar pisó la posición original por el bug del contador.
"""
import logging
import time
import win32com.client

from _completar_ordenes import completar_orden, _get_session

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

ORDEN = "408327409"
FALTANTES = [
    {"U": "AR-PP01", "V": "AR-RP01", "especie": "bahuinia", "altura": "3"},
]

if __name__ == "__main__":
    s = _get_session()
    completar_orden(s, ORDEN, FALTANTES)
    print(f"Reparacion {ORDEN} terminada.")
