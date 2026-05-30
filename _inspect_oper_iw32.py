"""
Read-only: abre IW32 con una orden cargada y dumpea la tabla Oper para inspeccionar
los IDs reales de las columnas (que difieren de la pantalla de creacion).

Uso: py _inspect_oper_iw32.py [orden]
     default: 408327520 (orden completa del lote de hoy)
"""
import sys
import time
import win32com.client


ORDEN_DEFAULT = "408327520"
TABLA_OPER_LVL1107 = ("wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1107"
                      "/tabsTS_1100/tabpVGUE/ssubSUB_AUFTRAG:SAPLCOVG:3010/tblSAPLCOVGTCTRL_3010")
TABLA_OPER_LVL1100 = ("wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1100"
                      "/tabsTS_1100/tabpVGUE/ssubSUB_AUFTRAG:SAPLCOVG:3010/tblSAPLCOVGTCTRL_3010")
TAB_OPER = ("wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1100"
            "/tabsTS_1100/tabpVGUE")


def session():
    sap = win32com.client.GetObject("SAPGUI")
    return sap.GetScriptingEngine.Children(0).Children(0)


def main():
    nro = sys.argv[1] if len(sys.argv) > 1 else ORDEN_DEFAULT
    s = session()
    s.StartTransaction("IW32")
    time.sleep(1.0)
    try:
        s.findById("wnd[1]").sendVKey(0)
        time.sleep(0.3)
    except Exception:
        pass
    s.findById("wnd[0]/usr/ctxtCAUFVD-AUFNR").Text = nro
    s.findById("wnd[0]").sendVKey(0)
    time.sleep(1.5)
    # confirmar advertencias
    for _ in range(3):
        try:
            barra = s.findById("wnd[0]/sbar").Text
            if barra:
                s.findById("wnd[0]").sendVKey(0)
                time.sleep(0.4)
        except Exception:
            break

    # Ir a Oper
    try:
        s.findById(TAB_OPER).Select()
        time.sleep(1.0)
    except Exception as e:
        print(f"no se pudo activar Oper: {e}")
        return

    # Buscar la tabla en ambos niveles
    tabla = None
    tabla_id = None
    for path in (TABLA_OPER_LVL1107, TABLA_OPER_LVL1100):
        try:
            tabla = s.findById(path)
            tabla_id = path
            break
        except Exception:
            pass
    if tabla is None:
        print("no encuentro la tabla en niveles 1107/1100")
        return

    print(f"TABLA: {tabla_id}")
    print(f"RowCount: {tabla.RowCount}")
    print(f"VisibleRowCount: {tabla.VisibleRowCount}")
    print(f"Columns: {tabla.Columns.Count}")
    print()

    # Dump de cada hijo de la tabla (los controles de las celdas visibles)
    print("Hijos directos de la tabla (primeras 60):")
    children = tabla.Children
    n = min(children.Count, 60)
    for i in range(n):
        c = children(i)
        try:
            t = c.Type
        except Exception:
            t = "?"
        try:
            iid = c.Id
        except Exception:
            iid = "?"
        try:
            txt = c.Text
        except Exception:
            txt = "?"
        # acortar id para legibilidad: solo la última parte
        short = iid.rsplit("/", 1)[-1] if isinstance(iid, str) else iid
        print(f"  [{i:3d}] type={t:6s} id={short!r:40s} text={txt!r}")
    if children.Count > n:
        print(f"  ... ({children.Count - n} hijos más)")

    # Probar la API GetCellValue (si existe)
    print()
    print("Probando GetCellValue / lecturas indexadas:")
    for col_name in ("KTSCH", "VORNR", "LTXA1", "DAUNO", "ARBEI"):
        try:
            v = tabla.GetCellValue(0, col_name)
            print(f"  GetCellValue(0, {col_name!r}) = {v!r}")
        except Exception as e:
            print(f"  GetCellValue(0, {col_name!r}) ERROR: {e.__class__.__name__}: {e}")

    print()
    print("Probando lecturas con varios indices de columna para KTSCH:")
    for idx in range(0, 12):
        path = f"{tabla_id}/ctxtAFVGD-KTSCH[{idx},0]"
        try:
            v = s.findById(path).Text
            print(f"  ctxtAFVGD-KTSCH[{idx},0] = {v!r}  <-- existe")
        except Exception:
            pass


if __name__ == "__main__":
    main()
