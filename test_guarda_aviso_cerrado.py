"""
Simulacro del caso del 13-14/10/2026 sobre las guardas de IW22 de puntuales.

    py test_guarda_aviso_cerrado.py

NO abre SAP: arma una sesión simulada que devuelve lo que SAP mostró ese día.

S01059175/26 (SOLDADO DE LA INDEPENDENCIA 750) estaba en dos filas del Sheet, una
aceptada y otra denegada. Se canceló por la denegada (CANC / MEAB), borraron esa
fila y la aceptada quedó en INIC. El flujo le marcó PLAN y VERI, apretó Grabar,
y al crear la orden SAP abrió 'Defecto en insp.status'; el caso murió con un
'control could not be found by id' informado como "ya existe una orden".

Lo que se verifica:
  1. Aviso CANC / MEAB -> `AvisoCerradoEnSap` ANTES de tocar status o Grabar.
  2. El mensaje identifica fila + dirección + aviso y no dice "aviso " + palabra.
  3. Aviso en INIC / PLAN / VERI, o con el status ilegible, no se corta.
  4. Popup inesperado al crear la orden -> `SapRechazaOrden` con título, texto y
     detalle del popup, cerrado con Cancelar (F12) y sin el `repr` de COM.
  5. 'Abrir orden' y la ausencia de popup siguen de largo.
"""
from __future__ import annotations

import re
import sys

import sap_client
from drive_client import Aviso, Posicion

AVISO = "S01059175/26"
DIRECCION = "SOLDADO DE LA INDEPENDENCIA 750"
FILA = 76

ID_GRABAR = "wnd[0]/mbar/menu[0]/menu[7]"


class Campo:
    def __init__(self, text=""):
        self.Text = text
        self.MessageType = ""

    def __getattr__(self, name):
        return lambda *a, **k: None


class Hijos:
    def __init__(self, items):
        self._items = items
        self.Count = len(items)

    def __call__(self, i):
        return self._items[i]


class Control:
    def __init__(self, text="", hijos=(), tipo="GuiLabel"):
        self.Text = text
        self.Type = tipo
        self.Children = Hijos(list(hijos))


class Boton(Control):
    def __init__(self, text, al_apretar):
        super().__init__(text, tipo="GuiButton")
        self._al_apretar = al_apretar

    def Press(self):
        self._al_apretar()


class Popup(Control):
    def __init__(self, titulo, hijos, teclas):
        super().__init__(titulo, hijos, tipo="GuiModalWindow")
        self._teclas = teclas

    def sendVKey(self, k):
        self._teclas.append(k)


def sesion_aviso(estado_usr: str, estado_sis: str, tocados: list):
    class Session:
        def findById(self, ident, *a):
            tocados.append(ident)
            if ident == sap_client.ID_AVISO_ESTADO:
                return Campo(estado_usr)
            if ident == sap_client.ID_AVISO_STATUS_SISTEMA:
                return Campo(estado_sis)
            if ident == sap_client.ID_AVISO_ORDEN:
                return Campo("")
            if ident == "wnd[1]":
                raise Exception("no hay popup")
            return Campo()

        def __getattr__(self, name):
            return lambda *a, **k: None
    return Session()


def aviso() -> Aviso:
    return Aviso(numero=AVISO, posiciones=[Posicion(
        row_index=FILA, aviso=AVISO, especie="PLATANO", altura="27",
        clave_poda="AR-PP01", clave_retiro="AR-RP03", condicion="ACEPTADO.",
        estado="INIC", direccion=DIRECCION)])


class Cortado(Exception):
    """Corta la simulación apenas el flujo pasa las guardas y empieza a escribir."""


def correr_iw22(estado_usr: str, estado_sis: str):
    """Devuelve (excepción, ids_tocados)."""
    tocados: list = []
    sap_client._get_session = lambda: sesion_aviso(estado_usr, estado_sis, tocados)
    sap_client._pausa = lambda *a, **k: None
    # Si pasa las guardas, el primer paso que escribe es el título: ahí se corta.
    original = sap_client._escribir_titulo_con_sufijo

    def cortar(*a, **k):
        raise Cortado()
    sap_client._escribir_titulo_con_sufijo = cortar
    try:
        sap_client.procesar_iw22(aviso())
        return None, tocados
    except Exception as e:
        return e, tocados
    finally:
        sap_client._escribir_titulo_con_sufijo = original


def correr_popup(titulo, textos, con_detalle=True):
    """Devuelve (excepción, teclas)."""
    teclas, abierto = [], {"detalle": False}

    class Session:
        def findById(self, ident, *a):
            if ident == "wnd[2]":
                if not abierto["detalle"]:
                    raise Exception("no hay wnd[2]")
                return Popup("Info detallada",
                             [Control("Asignar orden no se permite (AQU S01059175/26 )")],
                             teclas)
            if ident == "wnd[1]":
                if titulo is None:
                    raise Exception("no hay popup")
                hijos = [Control(t) for t in textos]
                if con_detalle:
                    hijos.append(Boton("Info detallada",
                                       lambda: abierto.__setitem__("detalle", True)))
                return Popup(titulo, hijos, teclas)
            return Campo()

        def __getattr__(self, name):
            return lambda *a, **k: None

    sap_client._pausa = lambda *a, **k: None
    try:
        sap_client._cortar_por_popup_inesperado(Session(), AVISO)
        return None, teclas
    except Exception as e:
        return e, teclas


def chequeo(ok: bool, texto: str) -> int:
    print(f"[{'OK ' if ok else 'FAIL'}] {texto}")
    return 0 if ok else 1


def main() -> int:
    fallos = total = 0

    # 1-2. El caso real: CANC / MEAB.
    exc, tocados = correr_iw22("CANC", "MEAB MEAB")
    total += 4
    fallos += chequeo(isinstance(exc, sap_client.AvisoCerradoEnSap),
                      f"CANC / MEAB corta con AvisoCerradoEnSap (obtenido: {type(exc).__name__})")
    fallos += chequeo(ID_GRABAR not in tocados and not any("STATUS" in t.upper() for t in tocados),
                      "corta antes de fijar status y de Grabar")
    msg = str(exc)
    print(f"        {msg}")
    fallos += chequeo(f"Fila {FILA} ({DIRECCION} / {AVISO}):" in msg,
                      "identifica fila + dirección + aviso")
    fallos += chequeo(not re.search(r"\baviso [A-Za-z]{3,}", msg),
                      "sin 'aviso ' + palabra (RE_AVISO_INVALIDO)")

    # Variantes que también son cerrado.
    for usr, sis in [("CANC", ""), ("PROG", "MEAB")]:
        exc, _ = correr_iw22(usr, sis)
        total += 1
        fallos += chequeo(isinstance(exc, sap_client.AvisoCerradoEnSap),
                          f"usr={usr!r} sis={sis!r} corta")

    # 3. Abiertos o ilegibles: siguen hasta el primer paso que escribe.
    # `MEAB` es "Mensaje abierto": lo tiene un aviso sano. Del 14 al 16/10/2026
    # frenó todo puntuales por contarlo como cerrado (filas 132, 133, 134...).
    for usr, sis in [("INIC", "MEAB"), ("PLAN", "MEAB"), ("VERI", "MEAB"),
                     ("", ""), ("", "MEAB"), ("INIC", "MEAB MEAB"),
                     ("INIC PLAN", "MEAB ORAS")]:
        exc, _ = correr_iw22(usr, sis)
        total += 1
        fallos += chequeo(isinstance(exc, Cortado),
                          f"usr={usr!r} sis={sis!r} sigue de largo "
                          f"(obtenido: {type(exc).__name__})")

    # 4. Popup inesperado.
    exc, teclas = correr_popup("Defecto en insp.status",
                               ["El aviso tiene un status que no permite crear la orden"])
    msg = str(exc)
    print(f"        {msg}")
    total += 5
    fallos += chequeo(isinstance(exc, sap_client.SapRechazaOrden),
                      f"popup ajeno corta con SapRechazaOrden (obtenido: {type(exc).__name__})")
    fallos += chequeo("Defecto en insp.status" in msg and "no permite crear" in msg,
                      "el motivo trae título y texto del popup")
    fallos += chequeo("Detalle:" in msg and "AQU" in msg,
                      "el motivo trae lo de 'Info detallada'")
    fallos += chequeo("control could not be found" not in msg.lower()
                      and not re.search(r"\baviso [A-Za-z]{3,}", msg),
                      "sin repr de COM y con 'Aviso' neutralizado")
    fallos += chequeo(bool(teclas) and teclas[-1] == sap_client.VKEY_CANCEL,
                      f"cierra con Cancelar/F12 (teclas={teclas})")

    exc, _ = correr_popup("Defecto en insp.status", ["Texto"], con_detalle=False)
    total += 1
    fallos += chequeo(isinstance(exc, sap_client.SapRechazaOrden) and "Detalle:" not in str(exc),
                      "sin 'Info detallada' corta igual, sin inventar detalle")

    # 5. Camino feliz y sin popup.
    for titulo in ("Abrir orden", None):
        exc, teclas = correr_popup(titulo, ["Clase de orden"])
        total += 1
        fallos += chequeo(exc is None and not teclas,
                          f"popup {titulo!r} sigue de largo sin tocar nada")

    print("=" * 72)
    print(f"{total - fallos}/{total} OK")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
