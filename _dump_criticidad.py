"""
_dump_criticidad.py — auxiliar de calibración

Volca la estructura completa de la pantalla wnd[0] cuando hay un aviso de
extracción abierto en IW22, para identificar:
  - el path de la solapa "Criticidad" (tabsTABSTRIP_TAB/tabp???)
  - el path del campo "Riesgo" (cmb o ctxt)
  - los valores válidos del combo

Uso:
  1. Abrir SAP, conectar VPN.
  2. Ejecutar IW22 y abrir un aviso de extracción real (col Q con criticidad cargada).
  3. py _dump_criticidad.py > _criticidad_dump.txt
  4. Buscar en el dump los IDs reales y actualizar:
       sap_extracciones.ID_CRITICIDAD_TAB_CANDIDATOS
       sap_extracciones.ID_CRITICIDAD_CAMPOS_CANDIDATOS
       sap_extracciones.CRITICIDAD_CODIGO_SAP  (si SAP usa keys numéricos)

Read-only: no toca nada, solo lee.
"""

import sys
import win32com.client


def dump_id(obj, depth=0, max_depth=6) -> None:
    if depth > max_depth:
        return
    try:
        tid = obj.Id
    except Exception:
        return
    try:
        ttype = obj.Type
    except Exception:
        ttype = "?"
    try:
        ttext = (obj.Text or "")[:60]
    except Exception:
        ttext = ""
    print(f"{'  '*depth}[{ttype}] {tid}  text={ttext!r}")
    # Si es combo, listar entries
    try:
        if ttype.startswith("GuiComboBox"):
            for e in obj.Entries:
                print(f"{'  '*(depth+1)}  entry: key={e.Key!r} value={e.Value!r}")
    except Exception:
        pass
    # Recurso a hijos
    try:
        for i in range(obj.Children.Count):
            dump_id(obj.Children(i), depth + 1, max_depth)
    except Exception:
        pass


def main() -> int:
    sap = win32com.client.GetObject("SAPGUI")
    session = sap.GetScriptingEngine.Children(0).Children(0)
    try:
        wnd0 = session.findById("wnd[0]")
    except Exception as e:
        print(f"No se pudo obtener wnd[0]: {e}", file=sys.stderr)
        return 1
    print("=== Dump wnd[0] (IW22 detalle, esperando ver solapa Criticidad) ===")
    dump_id(wnd0)
    return 0


if __name__ == "__main__":
    sys.exit(main())
