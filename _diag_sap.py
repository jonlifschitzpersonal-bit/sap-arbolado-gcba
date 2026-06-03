"""Diagnostico rápido del estado actual de SAP GUI."""
import win32com.client

try:
    SapGuiAuto = win32com.client.GetObject("SAPGUI")
    app = SapGuiAuto.GetScriptingEngine
    print(f"Conexiones abiertas: {app.Children.Count}")
    for i in range(app.Children.Count):
        conn = app.Children(i)
        print(f"  Conexion {i}: {conn.Description}")
        print(f"    Sesiones: {conn.Children.Count}")
        for j in range(conn.Children.Count):
            ses = conn.Children(j)
            print(f"    Sesion {j}: Info={ses.Info.Transaction} | User={ses.Info.User}")
            print(f"      Ventanas:")
            wnd = ses.findById("wnd[0]")
            print(f"        wnd[0] titulo: '{wnd.Text}'")
            try:
                wnd1 = ses.findById("wnd[1]")
                print(f"        wnd[1] titulo: '{wnd1.Text}' <-- HAY POPUP ABIERTO")
            except Exception:
                print(f"        wnd[1]: no hay popup")
            # barra de estado
            try:
                sbar = ses.findById("wnd[0]/sbar")
                print(f"        barra estado: '{sbar.Text}'")
            except Exception:
                pass
except Exception as e:
    print(f"ERROR conectando a SAP: {e}")
