"""
Calibración SÓLO LECTURA de la bajada diaria de reclamos (videollamada del 14/12/2026).

    py _calibrar_bajada.py seleccion    # vuelca la pantalla de selección de IW67
    py _calibrar_bajada.py lista DIR    # ejecuta con los parámetros de Alexis y vuelca la grilla
    py _calibrar_bajada.py aviso NRO    # vuelca el aviso en IW23 (dónde está el comentario)

Usa IW67 (Visualizar medidas) y IW23 (Visualizar aviso): no puede modificar nada.
Correr SÓLO con el semáforo en verde (`entorno.se_puede_tocar_sap`).
Deja los volcados en la carpeta que se le pase (o en la actual).
"""
from __future__ import annotations

import sys
import time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "_alertas"))

import entorno  # noqa: E402
from sap_client import (  # noqa: E402
    _get_session, _ir_a_transaccion, _reset_a_menu_principal, _dump_arbol_wnd,
    _barra_estado,
)


def _semaforo_o_salir() -> None:
    s = entorno.se_puede_tocar_sap()
    if not s.libre:
        print(f"SEMÁFORO EN ROJO: {s.motivo} — no toco SAP")
        sys.exit(9)


def _campo_por_etiqueta(session, etiqueta: str):
    """Los controles de la fila cuyo label empieza con `etiqueta` (dump de ayuda)."""
    usr = session.findById("wnd[0]/usr")
    encontrados = []

    def recorrer(obj):
        try:
            for i in range(obj.Children.Count):
                h = obj.Children(i)
                encontrados.append((h.Type, h.Id, getattr(h, "Text", "")))
                recorrer(h)
        except Exception:
            pass
    recorrer(usr)
    return [(t, i, x) for t, i, x in encontrados if etiqueta.lower() in (x or "").lower()]


def seleccion(salida: Path) -> None:
    s = _get_session()
    _reset_a_menu_principal(s)
    _ir_a_transaccion(s, "IW67")
    time.sleep(1.5)
    print("título:", s.findById("wnd[0]").Text, "| barra:", _barra_estado(s))
    _dump_arbol_wnd(s, "wnd[0]", str(salida / "iw67_seleccion.txt"))
    for et in ("Fecha de aviso", "Grupo planif", "Área de empresa", "Layout", "Sólo medidas"):
        print(et, "->", _campo_por_etiqueta(s, et)[:3])
    _reset_a_menu_principal(s)


def lista(salida: Path, ids: dict) -> None:
    s = _get_session()
    _reset_a_menu_principal(s)
    _ir_a_transaccion(s, "IW67")
    time.sleep(1.5)
    hoy = date.today().strftime("%d.%m.%Y")
    for nombre, (cid, valor) in ids.items():
        valor = valor.replace("HOY", hoy)
        s.findById(cid).Text = valor
        print(f"{nombre}: {cid} = {valor}")
    s.findById("wnd[0]").sendVKey(8)          # Ejecutar
    time.sleep(4)
    print("título:", s.findById("wnd[0]").Text, "| barra:", _barra_estado(s))
    _dump_arbol_wnd(s, "wnd[0]", str(salida / "iw67_lista_arbol.txt"))
    # La grilla ALV: columnas y primeras filas.
    grid = None
    for cid in ("wnd[0]/usr/cntlGRID1/shellcont/shell", "wnd[0]/usr/cntlGRID/shellcont/shell",
                "wnd[0]/usr/cntlCONTAINER/shellcont/shell"):
        try:
            grid = s.findById(cid)
            print("grilla:", cid)
            break
        except Exception:
            continue
    if grid is None:
        print("NO encontré la grilla ALV: ver iw67_lista_arbol.txt")
        _reset_a_menu_principal(s)
        return
    cols = [grid.ColumnOrder(i) for i in range(grid.ColumnCount)]
    titulos = []
    for c in cols:
        try:
            titulos.append(grid.GetColumnTitles(c)(0))
        except Exception:
            titulos.append("?")
    lineas = [f"filas={grid.RowCount}", "columnas:"] + [f"  {c} = {t}" for c, t in zip(cols, titulos)]
    for r in range(min(grid.RowCount, 40)):
        if r % 20 == 0:
            grid.FirstVisibleRow = r
            time.sleep(0.3)
        lineas.append(" | ".join(f"{c}={grid.GetCellValue(r, c)}" for c in cols))
    (salida / "iw67_lista_grilla.txt").write_text("\n".join(lineas), encoding="utf-8")
    print("\n".join(lineas[:20]))
    _reset_a_menu_principal(s)


def aviso(salida: Path, nro: str) -> None:
    s = _get_session()
    _reset_a_menu_principal(s)
    _ir_a_transaccion(s, "IW23")
    time.sleep(1)
    s.findById("wnd[0]/usr/ctxtRIWO00-QMNUM").Text = nro
    s.findById("wnd[0]").sendVKey(0)
    time.sleep(2)
    print("título:", s.findById("wnd[0]").Text, "| barra:", _barra_estado(s))
    _dump_arbol_wnd(s, "wnd[0]", str(salida / f"iw23_{nro.replace('/', '_')}.txt"))
    _reset_a_menu_principal(s)


if __name__ == "__main__":
    _semaforo_o_salir()
    modo = sys.argv[1]
    salida = Path(sys.argv[2]) if len(sys.argv) > 2 and modo != "aviso" else Path(".")
    if modo == "seleccion":
        seleccion(salida)
    elif modo == "aviso":
        aviso(Path(sys.argv[3]) if len(sys.argv) > 3 else Path("."), sys.argv[2])
    else:
        print("modo desconocido")
