"""
Inspecciona la pantalla SAP actual y lista todos los IDs de sus elementos.
Usarlo con SAP en el estado que queremos calibrar.
"""
import win32com.client

def listar(obj, n=0):
    try:
        tipo = obj.Type
        id_ = obj.Id
        try:
            texto = obj.Text
        except Exception:
            texto = ""
        print("  " * n + f"[{tipo}] {id_!r}  texto={texto!r}")
        try:
            for i in range(obj.Children.Count):
                listar(obj.Children(i), n + 1)
        except Exception:
            pass
    except Exception as e:
        print("  " * n + f"<error: {e}>")

sap = win32com.client.GetObject("SAPGUI")
app = sap.GetScriptingEngine
conn = app.Children(0)
session = conn.Children(0)

print("=== wnd[0] ===")
listar(session.findById("wnd[0]"))

try:
    print("\n=== wnd[1] (popup) ===")
    listar(session.findById("wnd[1]"))
except Exception:
    print("No hay popup abierto (wnd[1] no existe)")
