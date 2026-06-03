"""Pre-flight check para corridas programadas.

Verifica que SAP GUI esté abierto, con sesión activa y logueado al sistema GCBA.
Si algo falla, sale con exit code != 0 para que el .bat aborte sin tocar nada.
"""
import sys
try:
    import win32com.client
    SapGuiAuto = win32com.client.GetObject("SAPGUI")
    app = SapGuiAuto.GetScriptingEngine
    if app.Children.Count == 0:
        print("PREFLIGHT FAIL: SAP GUI abierto pero sin conexiones.")
        sys.exit(2)
    conn = app.Children(0)
    if conn.Children.Count == 0:
        print(f"PREFLIGHT FAIL: conexion '{conn.Description}' sin sesion activa (no logueado).")
        sys.exit(3)
    session = conn.Children(0)
    user = session.Info.User
    if not user or user.strip() == "":
        print("PREFLIGHT FAIL: sesion sin usuario logueado.")
        sys.exit(4)
    # Todo OK
    print(f"PREFLIGHT OK: SAP '{conn.Description}' | user={user} | transaccion={session.Info.Transaction}")
    sys.exit(0)
except Exception as e:
    print(f"PREFLIGHT FAIL: no se pudo conectar a SAP GUI: {e}")
    sys.exit(1)
