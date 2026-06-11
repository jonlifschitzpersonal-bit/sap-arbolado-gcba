"""
Abre un aviso en IW22 (read-only desde el punto de vista del aviso: no toca
estado, no graba) y deja SAP parado en el detalle, listo para correr
_dump_criticidad.py.

Uso:
  py _abrir_aviso_para_calibrar.py S00647762/26
"""

import sys
import win32com.client


def main() -> int:
    if len(sys.argv) != 2:
        print("Uso: py _abrir_aviso_para_calibrar.py <aviso>")
        return 1
    aviso = sys.argv[1]
    sap = win32com.client.GetObject("SAPGUI")
    session = sap.GetScriptingEngine.Children(0).Children(0)

    # Reset a menu principal
    session.findById("wnd[0]/tbar[0]/okcd").Text = "/nIW22"
    session.findById("wnd[0]").sendVKey(0)
    import time; time.sleep(1.0)

    session.findById("wnd[0]/usr/ctxtRIWO00-QMNUM").Text = aviso
    session.findById("wnd[0]").sendVKey(0)
    time.sleep(1.5)

    # Por si aparece algún popup
    try:
        session.findById("wnd[1]/tbar[0]/btn[0]").Press()
    except Exception:
        pass

    print(f"Aviso {aviso} abierto en IW22. SAP quedó en el detalle.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
