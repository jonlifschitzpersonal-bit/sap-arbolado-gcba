"""
=============================================================================
FLUJO PLANTACIONES — auxiliar READ-ONLY (NO mezclar con puntuales)
=============================================================================

Abre una orden ARRE y/o un ARME de PLANTACIONES en IW33 (display) y compara
los valores reales en SAP contra las constantes esperadas del flujo
(`sap_plantaciones.py`). Sirve para validar antes de la primera corrida real
que la calibración de constantes es correcta.

Uso:
    py _inspect_orden_plantaciones.py --orden 408332999 --arme 408333027
    py _inspect_orden_plantaciones.py --orden 408332999
    py _inspect_orden_plantaciones.py --arme 408333027

NO modifica nada en SAP ni en el Drive. Si no puede leer algún campo, lo
reporta como "no leído" sin abortar.
"""

import argparse
import logging
import sys

from sap_client import (
    _get_session,
    _ir_a_transaccion,
    _reset_a_menu_principal,
    _enter,
    _leer_campo,
    _escribir_campo,
    _pausa,
    _seleccionar_tab,
    _tabla_oper_disponible,
    PAUSA,
    PAUSA_L,
    TABLA_OPER,
    NIVELES_ORDEN,
)
from sap_plantaciones import (
    CL_ACTV_PM,
    GRUPO_PLAN_ARRE,
    GRUPO_PLAN_ARME,
    PUESTO_RESPONSABLE,
    RESPONSABLE_ARME,
    UBICACION_TECNICA,
    KOPF_BASE,
    HEADER_BASE,
)


def configurar_logging():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Lectura de campos
# ---------------------------------------------------------------------------

def _safe_read(session, path: str) -> str:
    try:
        return session.findById(path).Text
    except Exception:
        return "<no leido>"


def _abrir_iw33(session, numero: str) -> None:
    """Abre IW33 (display) sobre la orden indicada."""
    _reset_a_menu_principal(session)
    _ir_a_transaccion(session, "IW33")
    _escribir_campo(session, "wnd[0]/usr/ctxtCAUFVD-AUFNR", numero)
    _enter(session, 1)
    _pausa(PAUSA_L)


def _leer_orden(session, numero: str, esperado: dict) -> dict:
    """
    Lee los campos de la cabecera + Oper + Emplazamiento de una orden y los
    compara contra los valores esperados.
    """
    _abrir_iw33(session, numero)

    HEADER = HEADER_BASE + "/subHEADER:SAPLCOIH:0154"
    KOPF = KOPF_BASE

    leido = {
        "Nº orden (AUFNR)":          _safe_read(session, f"{KOPF}/txtCAUFVD-AUFNR"),
        "Clase orden (AUART)":       _safe_read(session, f"{KOPF}/ctxtCAUFVD-AUART"),
        "Título (KTEXT)":            _safe_read(session, f"{KOPF}/txtCAUFVD-KTEXT"),
        "Estado (ASTTX)":            _safe_read(session, f"{KOPF}/txtCAUFVD-ASTTX"),
        "Cl. actv. PM (ILART)":      _safe_read(session, f"{HEADER}/ctxtCAUFVD-ILART"),
        "Grupo plan (INGPR)":        _safe_read(session, f"{HEADER}/ctxtCAUFVD-INGPR"),
        "Resp. pto. trab. (VAPLZ)":  _safe_read(session, f"{HEADER}/ctxtCAUFVD-VAPLZ"),
        "Fecha inicio (GSTRP)":      _safe_read(
            session, f"{HEADER_BASE}/subTERM:SAPLCOIH:7300/ctxtCAUFVD-GSTRP"
        ),
        "Fecha fin (GLTRP)":         _safe_read(
            session, f"{HEADER_BASE}/subTERM:SAPLCOIH:7300/ctxtCAUFVD-GLTRP"
        ),
    }

    # Ir a la pestaña Oper y leer las filas de la tabla de operaciones
    operaciones: list[dict] = []
    if _seleccionar_tab(session, "tabpVGUE"):
        _pausa(PAUSA)
        if _tabla_oper_disponible(session):
            try:
                tabla = session.findById(TABLA_OPER)
                rows = tabla.RowCount
                for r in range(min(rows, 10)):
                    try:
                        clave = session.findById(
                            f"{TABLA_OPER}/ctxtAFVGD-KTSCH[5,{r}]"
                        ).Text.strip()
                    except Exception:
                        clave = ""
                    try:
                        dur = session.findById(
                            f"{TABLA_OPER}/txtAFVGD-DAUNO[13,{r}]"
                        ).Text.strip()
                    except Exception:
                        dur = ""
                    if clave or dur:
                        operaciones.append({"fila": r, "clave": clave, "duracion": dur})
            except Exception as e:
                logger.warning(f"Error leyendo tabla de Oper: {e}")

    # Emplazamiento — campo clasif.
    eqfnr = "<no leido>"
    if _seleccionar_tab(session, "tabpILOA"):
        _pausa(PAUSA)
        sub = (
            "tabsTS_1100/tabpILOA/ssubSUB_AUFTRAG:SAPLCOIH:1150"
            "/subILOA:SAPMILA0:7000/txtILOA-EQFNR"
        )
        for level in NIVELES_ORDEN:
            try:
                eqfnr = session.findById(
                    f"wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:{level}/{sub}"
                ).Text
                break
            except Exception:
                continue
        # Ubicación técnica (TPLNR) — esta es la que pusimos en IW31
        tplnr = "<no leido>"
        for level in NIVELES_ORDEN:
            for path in (
                f"wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:{level}/tabsTS_1100/tabpILOA/ssubSUB_AUFTRAG:SAPLCOIH:1150/subILOA:SAPMILA0:7000/ctxtILOA-TPLNR",
                f"wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:{level}/tabsTS_1100/tabpILOA/ssubSUB_AUFTRAG:SAPLCOIH:1150/subILOA:SAPMILA0:7000/txtILOA-TPLNR",
            ):
                try:
                    tplnr = session.findById(path).Text
                    break
                except Exception:
                    continue
            if tplnr != "<no leido>":
                break
        leido["Ubic. técnica (TPLNR)"] = tplnr

    leido["Campo clasif. (EQFNR)"] = eqfnr
    leido["__operaciones__"] = operaciones
    leido["__esperado__"] = esperado
    return leido


def _imprimir_resultado(titulo: str, leido: dict) -> None:
    esperado = leido.pop("__esperado__", {})
    operaciones = leido.pop("__operaciones__", [])
    print()
    print("=" * 80)
    print(titulo)
    print("=" * 80)
    print(f"{'Campo':30s} | {'Leído':30s} | {'Esperado':20s} | OK")
    print("-" * 80)
    for k, v in leido.items():
        esp = esperado.get(k, "")
        ok = "OK" if (esp == "" or str(v).strip() == str(esp).strip()) else "!!"
        v_show = str(v)[:30]
        print(f"{k:30s} | {v_show:30s} | {str(esp):20s} | {ok}")
    if operaciones:
        print("\nOperaciones (Oper.):")
        for op in operaciones:
            print(f"  fila {op['fila']}: clave={op['clave']!r:15s} duración={op['duracion']!r}")
    else:
        print("\nOperaciones: <no leídas o vacías>")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--orden", type=str, default=None, help="Nº de orden ARRE a inspeccionar")
    parser.add_argument("--arme",  type=str, default=None, help="Nº de ARME a inspeccionar")
    args = parser.parse_args()

    if not args.orden and not args.arme:
        print("Usar --orden NNNN y/o --arme NNNN")
        sys.exit(2)

    configurar_logging()
    session = _get_session()

    if args.orden:
        esperado_arre = {
            "Clase orden (AUART)":      "ARRE",
            "Cl. actv. PM (ILART)":     CL_ACTV_PM,
            "Grupo plan (INGPR)":       GRUPO_PLAN_ARRE,
            "Resp. pto. trab. (VAPLZ)": PUESTO_RESPONSABLE,
            "Ubic. técnica (TPLNR)":    UBICACION_TECNICA,
        }
        leido = _leer_orden(session, args.orden, esperado_arre)
        _imprimir_resultado(f"ORDEN ARRE  {args.orden}", leido)

    if args.arme:
        esperado_arme = {
            "Clase orden (AUART)":      "ARME",
            "Cl. actv. PM (ILART)":     CL_ACTV_PM,
            "Grupo plan (INGPR)":       GRUPO_PLAN_ARME,
            "Resp. pto. trab. (VAPLZ)": RESPONSABLE_ARME,
        }
        leido = _leer_orden(session, args.arme, esperado_arme)
        _imprimir_resultado(f"ARME        {args.arme}", leido)


if __name__ == "__main__":
    main()
