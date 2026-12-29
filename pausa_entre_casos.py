"""`for caso in entre_casos(casos)`: frena entre dos casos si SAP está muy lento.

La lógica está en `..\\_alertas\\pausa_lentitud.py`. Si no se puede importar, recorre los
casos sin pausas: esto nunca puede impedir una carga.
"""
import sys
from pathlib import Path

try:
    sys.path.append(str(Path(__file__).resolve().parent.parent / "_alertas"))
    from pausa_lentitud import entre_casos
except Exception:
    def entre_casos(casos):
        return iter(casos)
