"""
Read-only: abre cada aviso del skip en IW22 y lee estado + orden vinculada.
No modifica nada en SAP.
"""
import time
import win32com.client

AVISOS = ["S00527619/26", "S00599038/26"]


def get_session():
    sap = win32com.client.GetObject("SAPGUI")
    app = sap.GetScriptingEngine
    conn = app.Children(0)
    return conn.Children(0)


def leer(session, id_):
    try:
        return session.findById(id_).Text
    except Exception as e:
        return f"<no-leido: {e.__class__.__name__}>"


def main():
    s = get_session()
    print(f"{'Aviso':<15} {'Estado (ASTXT)':<25} {'Orden vinc.':<15} {'Titulo'}")
    print("-" * 100)
    for av in AVISOS:
        try:
            s.StartTransaction("IW22")
            time.sleep(1.2)
            # Descartar popup de "modificaciones no grabadas" si aparece
            try:
                s.findById("wnd[1]").sendVKey(0)
                time.sleep(0.3)
            except Exception:
                pass
            s.findById("wnd[0]/usr/ctxtRIWO00-QMNUM").Text = av
            s.findById("wnd[0]").sendVKey(0)  # Enter
            time.sleep(1.0)

            estado = leer(s, "wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/txtRIWO00-ASTXT")
            orden  = leer(s, "wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/txtVIQMEL-AUFNR")
            titulo = leer(s, "wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/subNOTIF_TYPE:SAPLIQS0:1051/txtVIQMEL-QMTXT")
            print(f"{av:<15} {estado:<25} {orden:<15} {titulo}")
        except Exception as e:
            print(f"{av:<15} ERROR: {e}")

    print("\nFin. SAP queda en la ultima pantalla abierta — no toques nada para no perder el contexto.")


if __name__ == "__main__":
    main()
