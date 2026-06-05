"""Reproduce el flujo del script hasta el click en btnXICON_ORDER y dumpea el
estado de SAP justo después, para ver POR QUÉ no aparece el popup de clase de
orden. Uso: py _repro_fallo.py S00661869/26"""
import sys, time, win32com.client

AVISO = sys.argv[1] if len(sys.argv) > 1 else "S00661869/26"

SapGuiAuto = win32com.client.GetObject("SAPGUI")
app = SapGuiAuto.GetScriptingEngine
session = app.Children(0).Children(0)

def dump_estado(etiqueta):
    print(f"\n========== {etiqueta} ==========")
    try:
        wnd0 = session.findById("wnd[0]")
        print(f"wnd[0] titulo: '{wnd0.Text}'")
    except Exception as e:
        print(f"wnd[0] error: {e}")
    try:
        sbar = session.findById("wnd[0]/sbar")
        msg_type = sbar.MessageType if hasattr(sbar, "MessageType") else "?"
        print(f"barra estado: type='{msg_type}' text='{sbar.Text}'")
    except Exception as e:
        print(f"sbar error: {e}")
    for i in (1, 2):
        try:
            w = session.findById(f"wnd[{i}]")
            print(f"wnd[{i}]: '{w.Text}'  <-- POPUP")
            # listar hijos del popup
            try:
                usr = session.findById(f"wnd[{i}]/usr")
                for j in range(usr.Children.Count):
                    c = usr.Children(j)
                    try:
                        print(f"    [{c.Type}] {c.Id.split('/')[-1]} text='{c.Text}'")
                    except Exception:
                        pass
            except Exception:
                pass
        except Exception:
            pass

# Reset
session.findById("wnd[0]/tbar[0]/okcd").Text = "/n"
session.findById("wnd[0]").sendVKey(0)
time.sleep(1)

# Abrir IW22
session.findById("wnd[0]/tbar[0]/okcd").Text = "/nIW22"
session.findById("wnd[0]").sendVKey(0)
time.sleep(1)
session.findById("wnd[0]/usr/ctxtRIWO00-QMNUM").Text = AVISO
session.findById("wnd[0]").sendVKey(0)
time.sleep(2)

dump_estado("01 - Recien abierto IW22")

# Leer estado actual y avanzar solo lo necesario (igual que main.py)
estado_actual = ""
try:
    estado_actual = session.findById("wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/txtRIWO00-ASTXT").Text
except Exception:
    pass
print(f"\nEstado actual del aviso: '{estado_actual}'")

def _fijar(codigo):
    session.findById("wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/btnANWENDERSTATUS").press()
    time.sleep(1)
    TBL = "wnd[1]/usr/tblSAPLBSVATC_E"
    try:
        tabla = session.findById(TBL)
        for row in range(tabla.RowCount):
            try:
                code = session.findById(f"{TBL}/txtJEST_BUF_E-ETX04[2,{row}]").Text.strip().upper()
            except Exception:
                continue
            if code == codigo:
                session.findById(f"{TBL}/radJ_STMAINT-ANWS[0,{row}]").Select()
                break
    except Exception as e:
        print(f"  (status {codigo} popup: {e})")
    try:
        session.findById("wnd[1]").sendVKey(0)
    except Exception:
        pass
    time.sleep(0.5)

if "VERI" not in estado_actual:
    if "PLAN" not in estado_actual:
        _fijar("PLAN")
    _fijar("VERI")
else:
    print("  (ya esta en VERI, no se toca status)")

dump_estado("02 - Despues de cambiar status PLAN/VERI")

# Guardar
try:
    session.findById("wnd[0]/mbar/menu[0]/menu[7]").Select()
    time.sleep(2)
except Exception as e:
    print(f"Guardar error: {e}")

dump_estado("03 - Despues de guardar")

# Reabrir detalle
try:
    session.findById("wnd[0]/tbar[0]/okcd").Text = "/nIW22"
    session.findById("wnd[0]").sendVKey(0)
    time.sleep(1)
    session.findById("wnd[0]/usr/ctxtRIWO00-QMNUM").Text = AVISO
    session.findById("wnd[0]").sendVKey(0)
    time.sleep(2)
except Exception as e:
    print(f"Reabrir error: {e}")

dump_estado("04 - Reabierto en IW22 post-VERI")

# Verificar si el boton existe ANTES de clickear
try:
    btn = session.findById("wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/btnXICON_ORDER")
    print(f"\nbtnXICON_ORDER EXISTE: tip='{btn.Tooltip}'")
except Exception as e:
    print(f"\nbtnXICON_ORDER NO existe: {e}")

# Listar TODOS los botones del subSCREEN_1 para ver que opciones hay
print("\n--- Botones en subSCREEN_1 ---")
try:
    sub = session.findById("wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050")
    def list_btns(obj, depth=0):
        if depth > 5:
            return
        try:
            if obj.Type == "GuiButton":
                print(f"  [BTN] {obj.Id.split('/')[-1]} tip='{obj.Tooltip}'")
        except Exception:
            pass
        try:
            for i in range(obj.Children.Count):
                list_btns(obj.Children(i), depth+1)
        except Exception:
            pass
    list_btns(sub)
except Exception as e:
    print(f"  error listando: {e}")

# Click en XICON_ORDER y dumpear lo que sigue
try:
    session.findById("wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/btnXICON_ORDER").press()
    time.sleep(2)
except Exception as e:
    print(f"\nClick XICON_ORDER error: {e}")

dump_estado("05 - Despues de click en btnXICON_ORDER")

# Dump completo del popup wnd[1] a archivo (para ver TODOS los hijos anidados)
def _dump_arbol(obj, lineas, n=0):
    try:
        try:
            t = obj.Text
        except Exception:
            t = ""
        lineas.append("  " * n + f"[{obj.Type}] {obj.Id!r} text={t!r}")
        for i in range(obj.Children.Count):
            _dump_arbol(obj.Children(i), lineas, n + 1)
    except Exception:
        pass

try:
    lineas = []
    _dump_arbol(session.findById("wnd[1]"), lineas)
    with open("_popup_prestaciones_dump.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(lineas))
    print(f"\nDump wnd[1] -> _popup_prestaciones_dump.txt ({len(lineas)} lineas)")
except Exception as e:
    print(f"No hay wnd[1] que dumpear: {e}")
