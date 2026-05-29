"""
Helper de calibración: navega IW22 hasta un checkpoint y vuelca los IDs en pantalla.
Uso:  py sap_calibrar.py <checkpoint>
Checkpoints:
  popup_orden   -> abre Orden>Crear>Directo y vuelca wnd[1]
  pantalla_orden-> idem + cierra popup (Enter) y vuelca wnd[0] (pantalla de la orden)
"""
import sys
import time
import win32com.client

AVISO = "S00449390/26"


def get_session():
    sap = win32com.client.GetObject("SAPGUI")
    return sap.GetScriptingEngine.Children(0).Children(0)


def dump(obj, n=0):
    try:
        try:
            texto = obj.Text
        except Exception:
            texto = ""
        print("  " * n + f"[{obj.Type}] {obj.Id!r}  texto={texto!r}")
        for i in range(obj.Children.Count):
            dump(obj.Children(i), n + 1)
    except Exception:
        pass


def find_by_type(obj, tipo):
    """Busca recursivamente el primer control de un tipo dado bajo obj."""
    try:
        if obj.Type == tipo:
            return obj
        for i in range(obj.Children.Count):
            r = find_by_type(obj.Children(i), tipo)
            if r:
                return r
    except Exception:
        pass
    return None


def select_tab(s, suffix):
    """Selecciona la pestaña del tabstrip cuyo id termina en suffix (ej: 'tabpVGUE')."""
    ts = find_by_type(s.findById("wnd[0]/usr"), "GuiTabStrip")
    for i in range(ts.Children.Count):
        tab = ts.Children(i)
        if tab.Id.endswith(suffix):
            tab.Select()
            return tab.Id
    return None


def dump_inputs(obj, n=0):
    """Vuelca solo campos editables (no labels, no tablas gigantes), para dumps chicos."""
    try:
        t = obj.Type
        if t in ("GuiCTextField", "GuiTextField", "GuiComboBox"):
            try:
                txt = obj.Text
            except Exception:
                txt = ""
            print(f"[{t}] {obj.Id!r}  texto={txt!r}")
        # no recursar dentro de tablas enormes
        if t == "GuiTableControl":
            return
        for i in range(obj.Children.Count):
            dump_inputs(obj.Children(i), n + 1)
    except Exception:
        pass


def navegar_hasta_orden(s):
    s.StartTransaction("IW22")
    time.sleep(1.2)
    s.findById("wnd[0]/usr/ctxtRIWO00-QMNUM").Text = AVISO
    s.findById("wnd[0]").sendVKey(0)  # un solo Enter entra al detalle
    time.sleep(0.8)
    # Grabar via menú
    s.findById("wnd[0]/mbar/menu[0]/menu[7]").Select()
    time.sleep(1.2)
    # Reabrir detalle (un solo Enter)
    s.findById("wnd[0]").sendVKey(0)
    time.sleep(0.8)
    # Crear orden con el ÍCONO al lado del campo Orden
    s.findById("wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/btnXICON_ORDER").Press()
    time.sleep(1.2)


def main():
    checkpoint = sys.argv[1] if len(sys.argv) > 1 else "popup_orden"
    s = get_session()

    if checkpoint == "popup_orden":
        navegar_hasta_orden(s)
        print("=== wnd[1] (popup Crear orden) ===")
        try:
            dump(s.findById("wnd[1]"))
        except Exception:
            print("No hay wnd[1]; volcando wnd[0]:")
            dump(s.findById("wnd[0]"))

    elif checkpoint == "amp_actual":
        # Opera sobre la orden YA abierta en pestaña Oper. (sin reiniciar).
        # Carga claves U/V, selecciona fila U y abre Ampliación.
        clave_u = sys.argv[2] if len(sys.argv) > 2 else "AR-PP01"
        clave_v = sys.argv[3] if len(sys.argv) > 3 else "AR-RP02"
        tabla = find_by_type(s.findById("wnd[0]/usr"), "GuiTableControl")
        tid = tabla.Id
        print("Tabla:", tid)
        s.findById(f"{tid}/ctxtAFVGD-KTSCH[5,0]").Text = clave_u
        s.findById(f"{tid}/txtAFVGD-ARBEI[10,0]").Text = "1"
        s.findById(f"{tid}/ctxtAFVGD-KTSCH[5,1]").Text = clave_v
        s.findById(f"{tid}/txtAFVGD-ARBEI[10,1]").Text = "1"
        s.findById("wnd[0]").sendVKey(0)
        time.sleep(1.0)
        print("=== tras cargar claves: filas de la tabla ===")
        tabla2 = find_by_type(s.findById("wnd[0]/usr"), "GuiTableControl")
        for r in range(3):
            try:
                k = s.findById(f"{tabla2.Id}/ctxtAFVGD-KTSCH[5,{r}]").Text
                t = s.findById(f"{tabla2.Id}/txtAFVGD-LTXA1[7,{r}]").Text
                print(f"  fila {r}: clave={k!r} texto={t!r}")
            except Exception as e:
                print(f"  fila {r}: <error {e}>")
        # seleccionar operación U (fila 0) y abrir Ampliación con la pestaña
        try:
            s.findById(f"{tabla2.Id}/ctxtAFVGD-KTSCH[5,0]").setFocus()
        except Exception:
            pass
        time.sleep(0.3)
        sel = select_tab(s, "tabp+CUK")
        print("Pestaña Ampliación:", sel)
        time.sleep(1.0)
        print("=== campos editables tras activar Ampliación ===")
        dump_inputs(s.findById("wnd[0]/usr"))

    elif checkpoint == "ampliacion":
        # Recrea la orden de cero (no se guarda), carga claves U/V en Oper,
        # selecciona fila U, activa Ampliación y vuelca campos editables.
        clave_u = sys.argv[2] if len(sys.argv) > 2 else "AR-PP01"
        clave_v = sys.argv[3] if len(sys.argv) > 3 else "AR-RP02"
        navegar_hasta_orden(s)
        # completar popup clase de orden
        s.findById("wnd[1]/usr/ctxtRIWO00-AUART").Text = "ARRE"
        s.findById("wnd[1]/usr/ctxtRIWO00-GEWRK").Text = "C14-0001"
        s.findById("wnd[1]").sendVKey(0)
        time.sleep(1.0)
        try:
            s.findById("wnd[0]").sendVKey(0)
            time.sleep(1.0)
        except Exception:
            pass
        # ir a Oper (tabstrip dinámico, sin hardcodear nivel)
        select_tab(s, "tabpVGUE")
        time.sleep(1.0)
        tabla = find_by_type(s.findById("wnd[0]/usr"), "GuiTableControl")
        tid = tabla.Id
        s.findById(f"{tid}/ctxtAFVGD-KTSCH[5,0]").Text = clave_u
        s.findById(f"{tid}/txtAFVGD-ARBEI[10,0]").Text = "1"
        s.findById(f"{tid}/ctxtAFVGD-KTSCH[5,1]").Text = clave_v
        s.findById(f"{tid}/txtAFVGD-ARBEI[10,1]").Text = "1"
        s.findById("wnd[0]").sendVKey(0)
        time.sleep(1.0)
        # seleccionar fila U (operación 0) y activar Ampliación
        try:
            s.findById(f"{tid}/txtAFVGD-VORNR[0,0]").setFocus()
        except Exception:
            pass
        time.sleep(0.3)
        print("Tabla operaciones:", tid)
        sel = select_tab(s, "tabp+CUK")
        print("Pestaña Ampliación seleccionada:", sel)
        time.sleep(1.0)
        print("=== campos editables tras activar Ampliación ===")
        dump_inputs(s.findById("wnd[0]/usr"))

    elif checkpoint == "tab":
        # Opera sobre la orden YA abierta en pantalla: activa una pestaña y vuelca.
        # Uso: py sap_calibrar.py tab <tabpXXXX>
        tab_id = sys.argv[2] if len(sys.argv) > 2 else "tabpVGUE"
        base = "wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1100/tabsTS_1100"
        s.findById(f"{base}/{tab_id}").Select()
        time.sleep(1.0)
        print(f"=== pestaña {tab_id} ===")
        dump(s.findById(f"{base}/{tab_id}"))

    elif checkpoint == "pantalla_orden":
        navegar_hasta_orden(s)
        # completar popup "Abrir orden": clase ARRE + puesto C14-0001
        s.findById("wnd[1]/usr/ctxtRIWO00-AUART").Text = "ARRE"
        s.findById("wnd[1]/usr/ctxtRIWO00-GEWRK").Text = "C14-0001"
        s.findById("wnd[1]").sendVKey(0)
        time.sleep(1.2)
        # puede pedir Enter adicional para entrar a la orden
        try:
            s.findById("wnd[0]").sendVKey(0)
            time.sleep(1.2)
        except Exception:
            pass
        print("=== wnd[0] (pantalla de la orden) ===")
        dump(s.findById("wnd[0]"))


if __name__ == "__main__":
    main()
