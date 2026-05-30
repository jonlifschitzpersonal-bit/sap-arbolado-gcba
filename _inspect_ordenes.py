"""
Read-only: para cada orden ARRE, abre IW33 e intenta averiguar si tiene
suborden ARME vinculada. Usa IW39 con filtro 'orden superior + clase ARME'
como método principal (el más limpio).

No modifica nada.
"""
import time
import win32com.client

ORDENES = ["408327222", "408312817", "408322185"]


def get_session():
    sap = win32com.client.GetObject("SAPGUI")
    app = sap.GetScriptingEngine
    conn = app.Children(0)
    return conn.Children(0)


def leer(s, id_):
    try:
        return s.findById(id_).Text
    except Exception:
        return None


def descartar_popup(s, intentos: int = 3):
    """Cierra cualquier popup wnd[1] o wnd[2] con Enter. Repite por si encadenan."""
    for _ in range(intentos):
        cerro = False
        for w in ("wnd[2]", "wnd[1]"):
            try:
                s.findById(w).sendVKey(0)
                time.sleep(0.3)
                cerro = True
            except Exception:
                pass
        if not cerro:
            return


def info_orden(s, nro):
    """Abre IW33 con el número y devuelve (titulo, status, aviso_vinc)."""
    s.StartTransaction("IW33")
    time.sleep(1.0)
    descartar_popup(s)
    try:
        s.findById("wnd[0]/usr/ctxtCAUFVD-AUFNR").Text = nro
    except Exception:
        # otra variante de pantalla de acceso
        s.findById("wnd[0]/usr/ctxtRC27X-AUFNR").Text = nro
    s.findById("wnd[0]").sendVKey(0)
    time.sleep(1.2)

    # Leer cabecera (mismos IDs que la orden ARRE en IW32)
    KOPF = ("wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1100"
            "/subSUB_KOPF:SAPLCOIH:1102")
    titulo = leer(s, f"{KOPF}/txtCAUFVD-KTEXT") or ""
    status = leer(s, f"{KOPF}/txtCAUFVD-ASTTX") or ""
    clase  = leer(s, f"{KOPF}/ctxtCAUFVD-AUART") or ""
    return titulo.strip(), status.strip(), clase.strip()


def buscar_arme_via_iw39(s, orden_super):
    """Lista órdenes con orden superior = orden_super y clase = ARME."""
    s.StartTransaction("IW39")
    time.sleep(1.2)
    descartar_popup(s)
    # Variante: limpiar y completar campos de selección
    try:
        # Clase de orden
        for id_ in ("wnd[0]/usr/ctxtRIWO00-AUFART-LOW",
                    "wnd[0]/usr/ctxtAUFK-AUART-LOW"):
            try:
                s.findById(id_).Text = "ARME"
                break
            except Exception:
                continue
        # Orden superior
        for id_ in ("wnd[0]/usr/ctxtAUFK-MAUFNR-LOW",
                    "wnd[0]/usr/ctxtCAUFVD-MAUFNR-LOW"):
            try:
                s.findById(id_).Text = orden_super
                break
            except Exception:
                continue
        # Status del aviso vacío → no filtrar
        # Ejecutar (F8)
        s.findById("wnd[0]").sendVKey(8)
        time.sleep(1.5)
        descartar_popup(s)

        # Leer la grid de resultados (puede ser ALV control)
        # Intentar la grid:
        try:
            grid = s.findById("wnd[0]/usr/cntlGRID1/shellcont/shell/shellcont[1]/shell")
            cnt = grid.RowCount
            if cnt == 0:
                return None
            # tomar primera fila, columna AUFNR
            try:
                return grid.GetCellValue(0, "AUFNR")
            except Exception:
                # listar columnas para ver qué hay
                cols = list(grid.ColumnOrder)
                # probar otras columnas conocidas
                for c in ("MAUFNR", "AUFNR", "AUFNR_TEXT"):
                    if c in cols:
                        try:
                            return grid.GetCellValue(0, c)
                        except Exception:
                            pass
                return f"<grid {cnt} filas, cols={list(cols)[:10]}>"
        except Exception as e:
            return f"<no-grid: {e.__class__.__name__}>"
    except Exception as e:
        return f"<err iw39: {e}>"


def main():
    s = get_session()
    print(f"{'Orden ARRE':<13} {'Clase':<6} {'Status':<10} {'Titulo':<40} {'ARME hijo'}")
    print("-" * 110)
    resultados = []
    for nro in ORDENES:
        try:
            titulo, status, clase = info_orden(s, nro)
            arme = buscar_arme_via_iw39(s, nro)
            arme_str = arme if arme else "<sin ARME>"
            print(f"{nro:<13} {clase:<6} {status:<10} {titulo[:40]:<40} {arme_str}")
            resultados.append((nro, clase, status, titulo, arme_str))
        except Exception as e:
            print(f"{nro:<13} ERROR: {e}")

    print("\nFin. SAP queda en la ultima pantalla abierta.")


if __name__ == "__main__":
    main()
