"""
Inspecciona la pantalla SAP actual y lista todos los IDs de sus elementos.
Usarlo con SAP en el estado que queremos calibrar.

Escribe el resultado a _inspector_dump.txt (en la carpeta del proyecto) y también
a la consola. El nombre del archivo se puede pasar como primer argumento.
"""
import sys
import win32com.client

OUT_PATH = sys.argv[1] if len(sys.argv) > 1 else "_inspector_dump.txt"
_lineas = []

def emit(linea: str) -> None:
    _lineas.append(linea)
    try:
        print(linea)
    except Exception:
        pass

def listar(obj, n=0):
    try:
        tipo = obj.Type
        id_ = obj.Id
        try:
            texto = obj.Text
        except Exception:
            texto = ""
        emit("  " * n + f"[{tipo}] {id_!r}  texto={texto!r}")
        try:
            for i in range(obj.Children.Count):
                listar(obj.Children(i), n + 1)
        except Exception:
            pass
    except Exception as e:
        emit("  " * n + f"<error: {e}>")

sap = win32com.client.GetObject("SAPGUI")
app = sap.GetScriptingEngine
conn = app.Children(0)
session = conn.Children(0)

emit("=== wnd[0] ===")
listar(session.findById("wnd[0]"))

try:
    emit("\n=== wnd[1] (popup) ===")
    listar(session.findById("wnd[1]"))
except Exception:
    emit("No hay popup abierto (wnd[1] no existe)")

with open(OUT_PATH, "w", encoding="utf-8") as f:
    f.write("\n".join(_lineas))

print(f"\n>>> Dump guardado en {OUT_PATH} ({len(_lineas)} lineas)")
