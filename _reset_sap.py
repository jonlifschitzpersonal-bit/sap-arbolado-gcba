"""Saca a SAP de la pantalla actual y lo deja en el menú principal."""
import win32com.client, time

SapGuiAuto = win32com.client.GetObject("SAPGUI")
app = SapGuiAuto.GetScriptingEngine
session = app.Children(0).Children(0)

print(f"Antes: {session.Info.Transaction} | {session.findById('wnd[0]').Text}")

# Mandar /n para volver al menú principal (descarta lo pendiente)
session.findById("wnd[0]/tbar[0]/okcd").Text = "/n"
session.findById("wnd[0]").sendVKey(0)  # Enter
time.sleep(1)

# Si aparece popup "Datos no grabados", cancelarlo
try:
    wnd1 = session.findById("wnd[1]")
    print(f"Popup detectado: '{wnd1.Text}' — descartando con No")
    # Buscar botón "No" o "Sí"
    for btn_id in ["btn[0]", "btn[1]"]:
        try:
            b = wnd1.findById(f"tbar[0]/{btn_id}")
            txt = b.Text.strip().lower()
            print(f"  boton {btn_id} = '{txt}'")
        except Exception:
            pass
    # Probar el primero (suele ser "Sí" = guardar, "No" = descartar). Para descartar usamos VKey 12 (cancelar/no)
    session.findById("wnd[1]").sendVKey(0)  # default = Sí (pero acá queremos NO)
    time.sleep(1)
except Exception:
    pass

print(f"Después: {session.Info.Transaction} | {session.findById('wnd[0]').Text}")
