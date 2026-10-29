"""Verifica la guarda de _entrar_orden_via_aviso (extracciones) contra el
escenario real del 04/09/2026 (fila 98, aviso S01312752/13, HUMBOLDT 1420), con
una sesion SAP simulada. NO abre SAP.

Reproduce lo que paso ese dia: el aviso abre, se lleva a VERI, se le setea la
criticidad y graba sin mensaje en la barra; al presionar el icono 'Crear orden'
SAP abre OTRO popup en vez del de siempre ('Abrir orden'). El bot escribia a
ciegas en los campos del popup esperado y la fila moria con un 'control could
not be found by id' que no nombra la causa, mientras el titulo de lo que SAP
habia abierto no quedaba ni en el log.

Es el mismo incidente que corte de raiz tuvo el 01/09/2026 (fila 295,
S00702747/26, popup 'Defecto en insp.status'). Aquel arreglo quedo solo en
..\\corte-raiz\\sap_client.py; esto fija el equivalente para extracciones.

Lo que se verifica:
  1. La funcion devuelve "error" y corta ANTES de escribir en el popup ajeno.
  2. ultimo_error() trae el titulo Y el texto del popup, no la excepcion de COM.
  3. El motivo identifica el aviso con los dos puntos pegados al numero, que es
     lo que hace que ..\\_alertas\\incidencias.py no lo deje "sin identificar"
     duplicando la linea buena (el '2 caso/s tecnico/s' de una sola fila).
  4. El popup se cierra con Cancelar (F12), nunca con Enter ni 'Si': sobre un
     aviso a medio cargar el 'Si' graba.
  5. _texto_popup escribe 'Aviso' en mayuscula: el texto lo redacta SAP y un
     'aviso ' en minuscula seguido de palabra manda el caso al PDF de Guido
     pidiendole corregir un dato correcto (RE_AVISO_INVALIDO).
  6. El camino feliz ('Abrir orden') NO se corta por la guarda nueva.
"""
import re
import sys

sys.path.insert(0, r"C:\Users\GCBA\Desktop\claude\arbolado")

import sap_extracciones

AVISO = "S01312752/13"
CRITICIDAD = "bajo"
TITULO_POPUP = "Defecto en insp.status"
# Texto con 'aviso' en minuscula a proposito: es lo que hay que neutralizar.
TEXTO_POPUP = ["El aviso tiene un status que no permite crear la orden", "Continuar"]
# Lo que SAP muestra detras del boton 'Info detallada': el status que prohibe la
# operacion. Es el unico dato con el que alguien puede corregir el aviso.
TEXTO_DETALLE = ["Status MSPT: existe medida pendiente", "Operacion no permitida"]


class Campo:
    def __init__(self, text="", key=""):
        self.Text = text
        self.Key = key

    def __getattr__(self, name):
        return lambda *a, **k: None


class Sbar:
    Text = ""
    MessageType = ""

    def __getattr__(self, name):
        return lambda *a, **k: None


class Hijos:
    def __init__(self, items):
        self._items = items
        self.Count = len(items)

    def __call__(self, i):
        return self._items[i]


class Control:
    """Un control del arbol del popup: texto propio + hijos."""
    def __init__(self, text="", hijos=()):
        self.Text = text
        self.Type = "GuiLabel"
        self.Id = "wnd[1]/usr/lbl"
        self.Children = Hijos(list(hijos))


class Boton(Control):
    def __init__(self, text, al_apretar):
        super().__init__(text)
        self.Type = "GuiButton"
        self._al_apretar = al_apretar

    def Press(self):
        self._al_apretar()


class Popup(Control):
    def __init__(self, titulo, hijos, teclas):
        super().__init__(titulo, hijos)
        self.Type = "GuiModalWindow"
        self.Id = "wnd[1]"
        self._teclas = teclas

    def sendVKey(self, k):
        self._teclas.append(k)


def correr(titulo_popup, textos_popup, detalle_disponible=True):
    """Devuelve (resultado, motivo, teclas_mandadas_al_popup, ids_tocados)."""
    teclas, tocados, abierto = [], [], {"detalle": False}

    class Session:
        def findById(self, ident, *a):
            tocados.append(ident)
            if ident.endswith("/sbar"):
                return Sbar()
            if ident == "wnd[2]":
                # Solo existe DESPUES de apretar 'Info detallada'.
                if not abierto["detalle"]:
                    raise Exception("no hay wnd[2]")
                w = Popup("Info detallada", [Control(t) for t in TEXTO_DETALLE], teclas)
                w.Id = "wnd[2]"
                return w
            if ident == "wnd[1]":
                if titulo_popup is None:
                    raise Exception("no hay popup")
                hijos = [Control(t) for t in textos_popup]
                if detalle_disponible:
                    def abrir():
                        abierto["detalle"] = True
                    hijos.append(Boton("Info detallada", abrir))
                return Popup(titulo_popup, hijos, teclas)
            if ident == sap_extracciones.ID_IW22_ESTADO:
                return Campo("VERI")
            if ident == sap_extracciones.ID_CRITICIDAD_CAMPO:
                # Ya seteada: _setear_criticidad sale por el camino idempotente
                # sin escribir nada. Lo que se prueba aca es el popup, no ella.
                return Campo("Riesgo Bajo", key="Riesgo Bajo")
            return Campo()

        def __getattr__(self, name):
            return lambda *a, **k: None

    sap_extracciones._pausa = lambda *a, **k: None
    resultado = sap_extracciones._entrar_orden_via_aviso(Session(), AVISO, CRITICIDAD)
    return resultado, sap_extracciones.ultimo_error(), teclas, tocados


print()
fallos = 0

resultado, motivo, teclas, tocados = correr(TITULO_POPUP, TEXTO_POPUP)

ok = resultado == "error"
print(f"[{'OK ' if ok else 'FAIL'}] devuelve 'error' (obtenido: {resultado!r})")
fallos += 0 if ok else 1

ok = TITULO_POPUP in motivo
print(f"[{'OK ' if ok else 'FAIL'}] el motivo trae el TITULO del popup")
print(f"        {motivo}")
fallos += 0 if ok else 1

ok = "status que no permite" in motivo
print(f"[{'OK ' if ok else 'FAIL'}] el motivo trae el TEXTO del popup, no solo el titulo")
fallos += 0 if ok else 1

ok = f"Aviso {AVISO}:" in motivo
print(f"[{'OK ' if ok else 'FAIL'}] identifica el aviso con los dos puntos pegados")
fallos += 0 if ok else 1

ok = "control could not be found" not in motivo.lower()
print(f"[{'OK ' if ok else 'FAIL'}] el motivo NO es la excepcion de COM")
fallos += 0 if ok else 1

# El 'aviso ' en minuscula del texto de SAP tiene que llegar capitalizado.
ok = not re.search(r"\baviso [A-Za-z]{3,}", motivo)
print(f"[{'OK ' if ok else 'FAIL'}] 'aviso ' + palabra queda capitalizado "
      f"(no dispara RE_AVISO_INVALIDO)")
fallos += 0 if ok else 1

# La sesion simulada deja wnd[1] siempre presente, asi que los helpers de popups
# lo ven en pasos donde SAP real no lo tendria. Lo que importa es la ULTIMA
# tecla: la del cierre tras el corte, que tiene que ser Cancelar y no 'Si'.
ok = bool(teclas) and teclas[-1] == sap_extracciones.VKEY_CANCEL
print(f"[{'OK ' if ok else 'FAIL'}] cierra el popup con Cancelar/F12, no con Enter "
      f"(ultima tecla={teclas[-1] if teclas else None})")
fallos += 0 if ok else 1

# Si la guarda corta a tiempo, nunca se piden los campos del popup ajeno.
ok = sap_extracciones.ID_POPUP_CO_AUART not in tocados
print(f"[{'OK ' if ok else 'FAIL'}] corta antes de escribir en el popup ajeno")
fallos += 0 if ok else 1

# El popup de primer nivel dice QUE funcion se rechazo, no POR QUE. El por que
# esta detras de 'Info detallada' y es lo unico con lo que alguien puede corregir
# el aviso: sin eso el informe diria que paso, no que hay que arreglar.
ok = "Detalle:" in motivo and "MSPT" in motivo
print(f"[{'OK ' if ok else 'FAIL'}] el motivo trae lo que hay detras de 'Info detallada'")
fallos += 0 if ok else 1

# Y si ese boton no esta, el flujo corta igual con lo que tenga: el detalle es un
# extra, no un requisito.
resultado_sd, motivo_sd, _, _ = correr(TITULO_POPUP, TEXTO_POPUP,
                                       detalle_disponible=False)
ok = resultado_sd == "error" and "Detalle:" not in motivo_sd and TITULO_POPUP in motivo_sd
print(f"[{'OK ' if ok else 'FAIL'}] sin boton 'Info detallada' corta igual, sin inventar "
      f"detalle")
fallos += 0 if ok else 1

# Camino feliz: el titulo real del popup bueno es 'Abrir orden'.
resultado_ok, _, _, tocados_ok = correr("Abrir orden", ["Clase de orden"])
ok = resultado_ok == "ok" and sap_extracciones.ID_POPUP_CO_AUART in tocados_ok
print(f"[{'OK ' if ok else 'FAIL'}] 'Abrir orden' sigue de largo "
      f"(obtenido: {resultado_ok!r})")
fallos += 0 if ok else 1

print()
print("=" * 70)
print(f"{11 - fallos}/11 OK")
sys.exit(1 if fallos else 0)
