"""Lee el grupo planif (VIQMEL-INGRP) de una lista de avisos en IW23 (read-only)."""
import sys, time, win32com.client

AVISOS = sys.argv[1:] if len(sys.argv) > 1 else [
    "S00673518/26", "S00673291/26", "S00671827/26", "S00671811/26", "S00675208/26",
    "S00667081/26",  # cargo OK ayer (sesion 12)
]

s = win32com.client.GetObject("SAPGUI").GetScriptingEngine.Children(0).Children(0)

def reset():
    s.findById("wnd[0]/tbar[0]/okcd").Text = "/n"
    s.findById("wnd[0]").sendVKey(0); time.sleep(0.5)

for av in AVISOS:
    try:
        reset()
        s.findById("wnd[0]/tbar[0]/okcd").Text = "/nIW23"
        s.findById("wnd[0]").sendVKey(0); time.sleep(0.7)
        s.findById("wnd[0]/usr/ctxtRIWO00-QMNUM").Text = av
        s.findById("wnd[0]").sendVKey(0); time.sleep(1.2)
        # leer titulo + estado + INGRP
        try:
            tit = s.findById("wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/subNOTIF_TYPE:SAPLIQS0:1051/txtVIQMEL-QMTXT").Text
        except Exception:
            tit = "(no titulo)"
        try:
            est = s.findById("wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/txtRIWO00-ASTXT").Text
        except Exception:
            est = "(no estado)"
        # Probar varios paths del grupo planif
        ingrp = None
        for path in (
            "wnd[0]/usr/tabsTAB_GROUP_10/tabp10\\TAB01/ssubSUB_GROUP_10:SAPLIQS0:7235/subCUSTOM_SCREEN:SAPLIQS0:7212/subSUBSCREEN_2:SAPLIQS0:7326/ctxtVIQMEL-INGRP",
            "wnd[0]/usr/ctxtVIQMEL-INGRP",
        ):
            try:
                ingrp = s.findById(path).Text
                break
            except Exception:
                continue
        print(f"{av} | est={est!r} | INGRP={ingrp!r} | tit={tit!r}")
    except Exception as e:
        print(f"{av} | ERROR: {e}")
