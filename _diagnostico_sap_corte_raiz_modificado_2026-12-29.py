r"""
Sólo lectura (29/12/2026): corte de raíz modificados en un RANGO de fechas (IW67).

Alexis: los modificados el 28 y 29/12 no están en el Drive. La bajada carga sólo
"Modificado el" DESDE y deja HASTA vacío: SAP lo toma como fecha exacta. Esto
consulta con los dos extremos y dice en qué solapas del Sheet está cada aviso.

    py _diagnostico_sap_corte_raiz_modificado_2026-12-29.py 11.12.2026 29.12.2026

IW67 es visualizar y el Sheet sólo se lee. El nombre `_diagnostico_sap*` es a
propósito (keep-alive, supervisor y turno_sap lo ven como una corrida).
"""
import sys
import time
from datetime import date

import bajada_reclamos_drive as d
import sap_bajada_reclamos as b
from sap_client import _get_session, _ir_a_transaccion, _reset_a_menu_principal, _barra_estado


def consultar(bajo: str, alto: str) -> list[dict]:
    s = _get_session()
    _reset_a_menu_principal(s)
    try:
        _ir_a_transaccion(s, "IW67")
        time.sleep(1.0)
        s.findById(b.ID_DESDE).Text = "01.01.2025"
        s.findById(b.ID_HASTA).Text = date.today().strftime("%d.%m.%Y")
        s.findById(b.ID_MODIFICADO_DESDE).Text = bajo
        s.findById(b.ID_MODIFICADO_HASTA).Text = alto
        s.findById(b.ID_GRUPO).Text = b.GRUPO
        s.findById(b.ID_AREA).Text = b.AREA
        s.findById(b.ID_LAYOUT).Text = b.LAYOUT
        if not s.findById(b.ID_SOLO_SIN_CONCLUIR).Selected:
            s.findById(b.ID_SOLO_SIN_CONCLUIR).Selected = True
        s.findById("wnd[0]").sendVKey(8)
        time.sleep(3.0)
        try:
            g = s.findById(b.ID_GRILLA)
        except Exception:
            print(f"  sin lista: barra '{_barra_estado(s)}' pantalla '{s.findById('wnd[0]').Text}'")
            return []
        out = []
        for r in range(g.RowCount):
            if r % 30 == 0:
                g.FirstVisibleRow = r
                time.sleep(0.2)
            out.append({c: (g.GetCellValue(r, c) or "").strip() for c in b.COLUMNAS})
        return out
    finally:
        _reset_a_menu_principal(s)


def main() -> None:
    bajo, alto = sys.argv[1], sys.argv[2]
    ss = d.get_spreadsheet()
    titulos = [w.title for w in ss.worksheets()]
    donde: dict[str, list[str]] = {}
    for t, vr in zip(titulos, ss.values_batch_get([f"'{t}'" for t in titulos])["valueRanges"]):
        for i, f in enumerate(vr.get("values", []), 1):
            for a in d.avisos_de_texto(" ".join(f), numericos=True):
                donde.setdefault(a, []).append(f"{t}:{i}")
    filas = consultar(bajo, alto)
    print(f"modificado {bajo} a {alto}: {len(filas)} medidas abiertas")
    vistos = set()
    for f in sorted(filas, key=lambda x: (x[b.COL_TEXTO_CODIGO], x[b.COL_MODIFICADO])):
        a = f[b.COL_AVISO].upper()
        if (a, f[b.COL_TEXTO_CODIGO]) in vistos:
            continue
        vistos.add((a, f[b.COL_TEXTO_CODIGO]))
        print(f"{f[b.COL_TEXTO_CODIGO][:32]:32} | {a:13} | aviso {f[b.COL_FECHA]} | mod "
              f"{f[b.COL_MODIFICADO]} | orden {f[b.COL_ORDEN] or '-':10} | "
              f"{f[b.COL_DESCRIPCION][:38]:38} | {donde.get(a, ['NO ESTÁ EN EL DRIVE'])[:4]}")


if __name__ == "__main__":
    main()
