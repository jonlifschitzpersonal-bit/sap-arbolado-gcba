"""Abre un aviso en IW23 (visualizar - read only) y reporta título + status."""
import sys, time, win32com.client

AVISO = sys.argv[1] if len(sys.argv) > 1 else "S00627042/26"

SapGuiAuto = win32com.client.GetObject("SAPGUI")
app = SapGuiAuto.GetScriptingEngine
session = app.Children(0).Children(0)

# /n primero para limpiar
session.findById("wnd[0]/tbar[0]/okcd").Text = "/n"
session.findById("wnd[0]").sendVKey(0)
time.sleep(1)

# Ir a IW23 (visualizar aviso, read only)
session.findById("wnd[0]/tbar[0]/okcd").Text = "/nIW23"
session.findById("wnd[0]").sendVKey(0)
time.sleep(1.5)

# Pegar el número de aviso
session.findById("wnd[0]/usr/ctxtRIWO00-QMNUM").Text = AVISO
session.findById("wnd[0]").sendVKey(0)  # Enter
time.sleep(2)

# Cerrar popups si hubiera
try:
    session.findById("wnd[1]").sendVKey(0)
    time.sleep(0.5)
except Exception:
    pass

# Reportar
wnd0 = session.findById("wnd[0]")
print(f"=== Aviso {AVISO} ===")
print(f"Titulo pantalla: '{wnd0.Text}'")

try:
    titulo_aviso = session.findById("wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/subNOTIF_TYPE:SAPLIQS0:1051/txtVIQMEL-QMTXT").Text
    print(f"Titulo aviso: '{titulo_aviso}'")
except Exception as e:
    print(f"(no leyo titulo del aviso: {e})")

try:
    status_sistema = session.findById("wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/txtVIQMEL-STTXT").Text
    print(f"Status sistema: '{status_sistema}'")
except Exception:
    # probar otros ids
    for sid in ["txtRIWO00-STTXT", "txtRIWO00-ASTXT"]:
        try:
            t = session.findById(f"wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/{sid}").Text
            print(f"  {sid}: '{t}'")
        except Exception:
            pass

try:
    orden = session.findById("wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/txtVIQMEL-AUFNR").Text
    print(f"Orden vinculada: '{orden}'")
except Exception:
    pass

# Texto explicativo (codificacion)
try:
    cod = session.findById("wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/subNOTIF_TYPE:SAPLIQS0:1051/ctxtVIQMEL-QMKAT").Text
    print(f"Catalogo (QMKAT): '{cod}'")
except Exception:
    pass

# Buscar el campo de estado usuario "INIC" visible
try:
    estado_usr = session.findById("wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/txtRIWO00-ASTXT").Text
    print(f"Estado usuario: '{estado_usr}'")
except Exception:
    pass

# Probar leer el "Status mensaje" (que en el screenshot era MEAB MEAB)
# Es un campo de readonly STAT/STTXT
for sid in ["txtRIWO00-STTXT", "txtVIQMEL-STTXT", "txtSYSTEMSTAT"]:
    try:
        t = session.findById(f"wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/{sid}").Text
        print(f"  campo {sid}: '{t}'")
    except Exception:
        pass
