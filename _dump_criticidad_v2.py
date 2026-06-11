"""Activa la tab Criticidad y dumpea su contenido."""

import sys
import win32com.client


def dump_id(obj, depth=0, max_depth=10) -> None:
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
        ttext = (obj.Text or "")[:80]
    except Exception:
        ttext = ""
    try:
        tname = obj.Name
    except Exception:
        tname = ""
    print(f"{'  '*depth}[{ttype}] {tid}  name={tname!r}  text={ttext!r}")
    try:
        if ttype.startswith("GuiComboBox"):
            for e in obj.Entries:
                print(f"{'  '*(depth+1)}  entry: key={e.Key!r} value={e.Value!r}")
    except Exception:
        pass
    try:
        for i in range(obj.Children.Count):
            dump_id(obj.Children(i), depth + 1, max_depth)
    except Exception:
        pass


def main() -> int:
    sap = win32com.client.GetObject("SAPGUI")
    session = sap.GetScriptingEngine.Children(0).Children(0)

    tab_id = "wnd[0]/usr/tabsTAB_GROUP_10/tabp10\\TAB09"
    print(f"=== Activando tab Criticidad ({tab_id}) ===")
    session.findById(tab_id).Select()
    import time; time.sleep(1.0)

    print("=== Dump de la tab Criticidad activa ===")
    dump_id(session.findById(tab_id))
    return 0


if __name__ == "__main__":
    sys.exit(main())
