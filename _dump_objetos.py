"""
Dumpea la pestaña **Objetos** de una orden PM para calibrar la vinculación de
avisos (Guido 21/08/2026: dos o más avisos se vinculan pegándolos en la lista
de objetos de la orden).

READ-ONLY: abre la orden, selecciona la pestaña y vuelca IDs. No escribe ningún
campo, no graba y sale con /n para no dejar la orden bloqueada.

Uso:
    py _dump_objetos.py <nro_orden> [IW33|IW32]

Por defecto IW33 (visualizar), que ni siquiera toma el bloqueo. IW32 sirve para
ver los IDs *editables* de la tabla (ctxt... en vez de txt...).

Salida: _objetos_dump_<TCODE>.txt
"""
import sys
import time

import win32com.client

ORDEN = sys.argv[1] if len(sys.argv) > 1 else ""
TCODE = (sys.argv[2] if len(sys.argv) > 2 else "IW33").upper()
OUT = f"_objetos_dump_{TCODE}.txt"

_lineas = []


def emit(txt: str) -> None:
    _lineas.append(txt)
    try:
        print(txt)
    except Exception:
        pass


def dump_id(obj, depth=0, max_depth=14) -> None:
    if depth > max_depth:
        return
    try:
        tid = obj.Id
    except Exception:
        return
    try:
        ttype = obj.Type
    except Exception:
        ttype = "?"
    try:
        ttext = (obj.Text or "")[:80]
    except Exception:
        ttext = ""
    try:
        tname = obj.Name
    except Exception:
        tname = ""
    emit(f"{'  '*depth}[{ttype}] {tid}  name={tname!r}  text={ttext!r}")
    # Las tablas (GuiTableControl) traen las columnas por separado
    try:
        if ttype == "GuiTableControl":
            emit(f"{'  '*(depth+1)}  >> filas visibles={obj.VisibleRowCount} "
                 f"cols={obj.Columns.Count} filas totales={obj.RowCount}")
            for i in range(obj.Columns.Count):
                col = obj.Columns(i)
                try:
                    emit(f"{'  '*(depth+1)}  >> col[{i}] name={col.Name!r} "
                         f"title={col.Title!r}")
                except Exception as e:
                    emit(f"{'  '*(depth+1)}  >> col[{i}] <error: {e}>")
    except Exception as e:
        emit(f"{'  '*(depth+1)}  <error columnas: {e}>")
    try:
        for i in range(obj.Children.Count):
            dump_id(obj.Children(i), depth + 1, max_depth)
    except Exception:
        pass


def buscar_tabs(obj, encontrados, depth=0, max_depth=14):
    """Junta todos los GuiTab del árbol con su texto, para ubicar 'Objetos'."""
    if depth > max_depth:
        return
    try:
        ttype = obj.Type
        tid = obj.Id
        ttext = obj.Text or ""
    except Exception:
        return
    if ttype == "GuiTab":
        encontrados.append((tid, ttext))
    try:
        for i in range(obj.Children.Count):
            buscar_tabs(obj.Children(i), encontrados, depth + 1, max_depth)
    except Exception:
        pass



def sondear_celdas(session) -> None:
    """Los Children de un GuiTableControl no siempre se enumeran: el ID real de
    cada celda se saca con GetCell(fila, col). Sondeamos las primeras filas para
    conocer el patrón exacto del campo de la columna Aviso."""
    tabla = None
    def buscar(obj, depth=0):
        nonlocal tabla
        if tabla is not None or depth > 14:
            return
        try:
            if obj.Type == "GuiTableControl" and "OBJK" in (obj.Name or ""):
                tabla = obj
                return
            for i in range(obj.Children.Count):
                buscar(obj.Children(i), depth + 1)
        except Exception:
            pass
    buscar(session.findById("wnd[0]/usr"))
    if tabla is None:
        emit("!! no encontré la tabla de objetos para sondear celdas")
        return

    emit("")
    emit(f"--- sondeo de celdas de {tabla.Id} ---")
    emit(f"    VisibleRowCount={tabla.VisibleRowCount} RowCount={tabla.RowCount} "
         f"Columns={tabla.Columns.Count}")
    for fila in range(min(4, tabla.VisibleRowCount)):
        for col in range(tabla.Columns.Count):
            try:
                celda = tabla.GetCell(fila, col)
            except Exception as e:
                emit(f"    [f{fila} c{col}] <error: {e}>")
                continue
            try:
                changeable = celda.Changeable
            except Exception:
                changeable = "?"
            try:
                texto = celda.Text
            except Exception:
                texto = "?"
            if col in (7, 8, 9, 10) or texto:
                emit(f"    [f{fila} c{col}] {celda.Type} id={celda.Id.split('/usr/')[-1]} "
                     f"text={texto!r} editable={changeable}")

def main() -> int:
    if not ORDEN:
        print("Falta el nro de orden. Uso: py _dump_objetos.py <nro_orden> [IW33|IW32]")
        return 2

    sap = win32com.client.GetObject("SAPGUI")
    session = sap.GetScriptingEngine.Children(0).Children(0)

    emit(f"=== {TCODE} orden {ORDEN} — dump de la pestaña Objetos ===")
    emit(f"pantalla inicial: {session.Info.Transaction}")

    session.findById("wnd[0]/tbar[0]/okcd").Text = f"/n{TCODE}"
    session.findById("wnd[0]").sendVKey(0)
    time.sleep(1.2)

    # Campo de la orden en la pantalla de acceso — probamos los candidatos
    candidatos = [
        "wnd[0]/usr/ctxtCAUFVD-AUFNR",
        "wnd[0]/usr/txtCAUFVD-AUFNR",
        "wnd[0]/usr/ctxtRC62C-REFNR",
    ]
    escrito = False
    for cid in candidatos:
        try:
            session.findById(cid).Text = ORDEN
            emit(f"campo de acceso OK: {cid}")
            escrito = True
            break
        except Exception:
            continue
    if not escrito:
        emit("!! no encontré el campo de la orden. Dump de la pantalla de acceso:")
        dump_id(session.findById("wnd[0]/usr"))
        return 1

    session.findById("wnd[0]").sendVKey(0)
    time.sleep(1.5)

    # Popups eventuales: los reportamos, no los apretamos a ciegas
    try:
        if session.Children.Count > 1:
            emit(f"!! hay popup abierto: {session.findById('wnd[1]').Text!r}")
            dump_id(session.findById("wnd[1]"))
    except Exception:
        pass

    emit(f"\n--- pestañas disponibles ---")
    tabs = []
    buscar_tabs(session.findById("wnd[0]/usr"), tabs)
    for tid, ttext in tabs:
        emit(f"  {tid}   text={ttext!r}")

    objetivo = None
    for tid, ttext in tabs:
        if "bjeto" in ttext:
            objetivo = tid
            break
    if not objetivo:
        emit("!! no encontré una pestaña con 'Objeto' en el texto. Abortando.")
        return 1

    emit(f"\n--- selecciono {objetivo} ---")
    session.findById(objetivo).Select()
    time.sleep(1.5)

    emit(f"\n--- árbol completo de wnd[0]/usr con Objetos activa ---")
    dump_id(session.findById("wnd[0]/usr"))

    sondear_celdas(session)

    emit(f"\nbarra de estado: {session.findById('wnd[0]/sbar').Text!r}")
    return 0


rc = 1
try:
    rc = main()
finally:
    # Salir SIEMPRE de la transacción: en IW32 dejarla abierta bloquea la orden
    # ("Se está tratando") para las corridas programadas.
    try:
        s = win32com.client.GetObject("SAPGUI").GetScriptingEngine.Children(0).Children(0)
        s.findById("wnd[0]/tbar[0]/okcd").Text = "/n"
        s.findById("wnd[0]").sendVKey(0)
        time.sleep(1.0)
        emit(f"\nsalida: transacción actual = {s.Info.Transaction}")
    except Exception as e:
        emit(f"\n!! no pude volver al menú principal: {e}")
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write("\n".join(_lineas))
    print(f"\n[dump escrito en {OUT}]")

sys.exit(rc)
