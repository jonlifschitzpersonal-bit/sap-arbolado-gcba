"""Abre un aviso en IW23 y vuelca toda la estructura de la pantalla a un archivo
para poder diffear dos avisos. Uso:
    py _diff_aviso.py S00627042/26 _dump_OK.txt
    py _diff_aviso.py S00661869/26 _dump_FAIL.txt
"""
import sys, time, win32com.client

if len(sys.argv) < 3:
    print("Uso: py _diff_aviso.py <aviso> <archivo_salida>")
    sys.exit(1)

AVISO = sys.argv[1]
OUT = sys.argv[2]

SapGuiAuto = win32com.client.GetObject("SAPGUI")
app = SapGuiAuto.GetScriptingEngine
session = app.Children(0).Children(0)

# Reset
session.findById("wnd[0]/tbar[0]/okcd").Text = "/n"
session.findById("wnd[0]").sendVKey(0)
time.sleep(1)

# IW23 (visualizar)
session.findById("wnd[0]/tbar[0]/okcd").Text = "/nIW23"
session.findById("wnd[0]").sendVKey(0)
time.sleep(1.5)

session.findById("wnd[0]/usr/ctxtRIWO00-QMNUM").Text = AVISO
session.findById("wnd[0]").sendVKey(0)
time.sleep(2)

# Cerrar popups
for _ in range(3):
    try:
        session.findById("wnd[1]").sendVKey(0)
        time.sleep(0.5)
    except Exception:
        break

lines = [f"=== Aviso {AVISO} ===\n"]

def safe_get(obj, attr, default="?"):
    try:
        return getattr(obj, attr)
    except Exception:
        return default

def walk(obj, depth=0, max_depth=15):
    if depth > max_depth:
        return
    try:
        kind = safe_get(obj, "Type", "?")
        oid = safe_get(obj, "Id", "?")
        # quedarnos solo con la parte final del id para que sea más legible
        oid_short = oid.split("/")[-1] if isinstance(oid, str) else "?"
        name = safe_get(obj, "Name", "")
        text = safe_get(obj, "Text", "")
        tooltip = safe_get(obj, "Tooltip", "")
        if isinstance(text, str) and len(text) > 200:
            text = text[:200] + "..."
        indent = "  " * depth
        # solo loguear los que tienen contenido relevante
        useful = kind in (
            "GuiTextField", "GuiCTextField", "GuiButton", "GuiTab", "GuiTabStrip",
            "GuiLabel", "GuiCheckBox", "GuiRadioButton", "GuiComboBox",
            "GuiTitlebar", "GuiStatusbar", "GuiOkCodeField", "GuiTableControl",
            "GuiGridView", "GuiShell", "GuiUserArea", "GuiContainerShell",
            "GuiSimpleContainer", "GuiCustomControl", "GuiSubScreen",
        )
        if useful or depth <= 4:
            lines.append(f"{indent}[{kind}] {oid_short} name='{name}' text='{text}' tip='{tooltip}'\n")
    except Exception as e:
        lines.append(f"{indent}<error: {e}>\n")
        return
    # recursion
    try:
        children = obj.Children
        for i in range(children.Count):
            walk(children(i), depth + 1, max_depth)
    except Exception:
        pass

lines.append(f"\n--- wnd[0] titulo: '{session.findById('wnd[0]').Text}' ---\n")
lines.append(f"--- barra estado: '{session.findById('wnd[0]/sbar').Text}' ---\n\n")

walk(session.findById("wnd[0]/usr"))

with open(OUT, "w", encoding="utf-8") as f:
    f.writelines(lines)

print(f"Dump escrito en {OUT} ({len(lines)} lineas)")
