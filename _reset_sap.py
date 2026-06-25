"""Saca a SAP de la pantalla actual y lo deja en el menu principal (SAP Easy Access).

Robusto contra transacciones que NO responden a /n (ej. ZAVISOSFULL, el reporte de
avisos que mantiene vivo el keep-alive): si tras /n SAP sigue fuera del menu,
fuerza el menu con StartTransaction('S000') y reintenta hasta 3 veces. Verifica el
resultado y sale con codigo != 0 si no logra llegar al menu.

Contexto (sesion 22, 16/06/2026): la corrida programada de las 13:00 quedo atascada
en ZAVISOSFULL; el /n no proceso y los 3 cancelados fallaron en cascada ('control
could not be found by id') SIN que el .bat lo notara (reporto exit 0). Antes este
reset solo mandaba /n una vez y no verificaba el resultado. Ahora reintenta, fuerza
el menu y valida, para que ZAVISOSFULL no vuelva a saltear cancelados en silencio.
"""
import sys
import time
import win32com.client

MENU_TCODES = {"SESSION_MANAGER", "S000"}


def _en_menu(session) -> bool:
    try:
        return session.Info.Transaction in MENU_TCODES
    except Exception:
        return False


def _descartar_popups(session) -> None:
    """Descarta hasta 3 popups apilados (ej. 'Datos no grabados') con Enter."""
    for _ in range(3):
        try:
            session.findById("wnd[1]")
        except Exception:
            return
        try:
            session.findById("wnd[1]").sendVKey(0)
            time.sleep(0.8)
        except Exception:
            return


def main() -> None:
    SapGuiAuto = win32com.client.GetObject("SAPGUI")
    app = SapGuiAuto.GetScriptingEngine
    session = app.Children(0).Children(0)

    print(f"Antes: {session.Info.Transaction} | {session.findById('wnd[0]').Text}")

    for intento in range(1, 4):
        # 1) Camino normal: /n cierra la transaccion y vuelve al menu.
        try:
            session.findById("wnd[0]/tbar[0]/okcd").Text = "/n"
            session.findById("wnd[0]").sendVKey(0)  # Enter
            time.sleep(1)
        except Exception as e:
            print(f"  intento {intento}: /n fallo ({e})")
        _descartar_popups(session)
        if _en_menu(session):
            break

        # 2) Fallback duro: forzar el menu principal (S000 = SAP Easy Access).
        #    Cubre transacciones que ignoran /n (ZAVISOSFULL y similares).
        try:
            print(f"  intento {intento}: sigue en {session.Info.Transaction}; forzando S000")
            session.StartTransaction("S000")
            time.sleep(1)
        except Exception as e:
            print(f"  intento {intento}: StartTransaction('S000') fallo ({e})")
        _descartar_popups(session)
        if _en_menu(session):
            break

    print(f"Despues: {session.Info.Transaction} | {session.findById('wnd[0]').Text}")

    if not _en_menu(session):
        print("RESET FAIL: SAP no quedo en el menu principal.")
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
