"""Pre-flight check para corridas programadas.

Verifica que SAP GUI esté abierto, con sesión activa, logueado al sistema GCBA
**y que el servidor conteste**. Si algo falla, sale con exit code != 0 para que
el .bat aborte sin tocar nada.

El chequeo del servidor (round-trip) vive en `..\\_alertas\\entorno.py` y lo
comparten los preflight de los 3 proyectos y `supervisor_entorno.py`. Existe
porque los chequeos de acá abajo son todos **locales**: `GetObject`,
`Children.Count` e `Info.User` siguen contestando desde caché con la VPN caída y
la ventana de SAP abierta, así que el preflight daba OK sobre una sesión muerta
y la corrida se rompía después, ya con SAP tocado.

Exit codes:
    0 OK · 1 no se pudo conectar · 2 sin conexiones · 3 sin sesión ·
    4 sin usuario logueado · 5 la sesión no llega al servidor (VPN caída)
"""
import sys
from pathlib import Path

_DIR_ALERTAS = Path(r"C:\Users\GCBA\Desktop\claude\_alertas")

# Import defensivo, igual que en `_alertar.py`: si la carpeta compartida no está,
# el preflight tiene que seguir funcionando con el chequeo local de siempre en
# vez de abortar todas las corridas.
try:
    if str(_DIR_ALERTAS) not in sys.path:
        sys.path.insert(0, str(_DIR_ALERTAS))
    import entorno
except Exception as _e:
    entorno = None
    print(f"(chequeo de servidor no disponible: {_e})")


# Estado de `entorno.estado_sap()` -> exit code del preflight.
_SALIDAS = {
    "SIN_GUI": 1,
    "SIN_CONEXION": 2,
    "SIN_LOGIN": 4,
    "SIN_SERVIDOR": 5,
}


def _chequeo_local() -> int:
    """El chequeo de siempre, para cuando `_alertas\\entorno.py` no está."""
    try:
        import win32com.client
        SapGuiAuto = win32com.client.GetObject("SAPGUI")
        app = SapGuiAuto.GetScriptingEngine
        if app.Children.Count == 0:
            print("PREFLIGHT FAIL: SAP GUI abierto pero sin conexiones.")
            return 2
        conn = app.Children(0)
        if conn.Children.Count == 0:
            print(f"PREFLIGHT FAIL: conexion '{conn.Description}' sin sesion activa (no logueado).")
            return 3
        session = conn.Children(0)
        user = session.Info.User
        if not user or user.strip() == "":
            print("PREFLIGHT FAIL: sesion sin usuario logueado.")
            return 4
        print(f"PREFLIGHT OK: SAP '{conn.Description}' | user={user} "
              f"| transaccion={session.Info.Transaction}")
        return 0
    except Exception as e:
        print(f"PREFLIGHT FAIL: no se pudo conectar a SAP GUI: {e}")
        return 1


def main() -> int:
    if entorno is None:
        return _chequeo_local()

    vpn = entorno.estado_vpn()
    if not vpn.conectada:
        # No se corta acá: el que manda es el estado de SAP. Se informa porque es
        # la causa que hay que ir a mirar primero.
        print(f"AVISO: la VPN figura caída ({vpn.detalle})")

    sap = entorno.estado_sap(round_trip=True)
    if sap.utilizable:
        print(f"PREFLIGHT OK: {sap.detalle}")
        return 0

    print(f"PREFLIGHT FAIL: {sap.detalle}")
    if sap.estado == entorno.SAP_SIN_SERVIDOR and not vpn.conectada:
        print("PREFLIGHT FAIL: la VPN está caída — hay que reconectar FortiClient.")
    return _SALIDAS.get(sap.estado, 1)


if __name__ == "__main__":
    sys.exit(main())
