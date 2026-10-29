"""
Simulacro del caso del 19/10/2026 sobre el Grabar del aviso en puntuales.

    py test_guarda_grabado_puntuales.py

NO abre SAP: arma una sesión simulada con lo que SAP mostró ese día.

S01123445/26 (VILLANUEVA 1356): el flujo marcó PLAN y VERI y apretó Grabar,
pero el aviso no persistió (quedó en INIC, sin PPU). Al presionar Crear orden
SAP contestó en la barra [E] 'Antes de crear la orden debe guardar el aviso',
sin popup, y el caso murió con un 'control could not be found by id' informado
por Telegram como "probablemente ya existe una orden". Puntuales no miraba la
barra después del Grabar: el chequeo que extracciones y corte de raíz ya tenían.

Lo que se verifica:
  1. Grabar rechazado (barra E/A) -> `SapRechazaOrden` con el texto de SAP, sin
     presionar Crear orden. Va al PDF de Guido.
  2. Crear orden sin popup y con barra E -> `SapRechazaOrden` con la barra del
     click Y la del Grabar. 'debe guardar' va al PDF; una barra desconocida, a
     Telegram (causa desconocida = nuestra).
  3. Popup 'Abrir orden', o sin popup y sin error en la barra, siguen el camino
     de siempre (`_completar_popup_crear_orden`).
"""
from __future__ import annotations

import sys
from pathlib import Path

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

import sap_client
from drive_client import Aviso, Posicion

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "_alertas"))
from incidencias import extraer, filtrar_tecnicas  # noqa: E402

AVISO = "S01123445/26"
ID_GRABAR = "wnd[0]/mbar/menu[0]/menu[7]"
ID_BTN_ORDEN = "wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/btnXICON_ORDER"

GRABADO_OK = ("S", f"Aviso {AVISO} grabado")
RIESGO = ("E", "El campo Riesgo de la solapa Criticidad es obligatorio")
PIDE_GRABAR = ("E", "Antes de crear la orden debe guardar el aviso")


class Campo:
    def __init__(self, text="", tipo=""):
        self.Text = text
        self.MessageType = tipo

    def __getattr__(self, name):
        return lambda *a, **k: None


class Cortado(Exception):
    """El flujo llegó a completar el popup de crear orden: camino de siempre."""


def correr(barra_grabar, barra_click, popup_click=None):
    """Devuelve (excepción, se_presiono_crear_orden)."""
    estado = {"barra": ("", ""), "popup": None, "click": False}

    class MenuGrabar(Campo):
        def Select(self):
            estado["barra"] = barra_grabar

    class Session:
        def findById(self, ident, *a):
            if ident == ID_GRABAR:
                return MenuGrabar()
            if ident == "wnd[0]/sbar":
                return Campo(estado["barra"][1], estado["barra"][0])
            if ident == "wnd[1]":
                if estado["popup"] is None:
                    raise Exception("no hay popup")
                return Campo(estado["popup"])
            if ident in (sap_client.ID_AVISO_ESTADO,):
                return Campo("INIC")
            return Campo()

        def __getattr__(self, name):
            return lambda *a, **k: None

    def presionar(session, ident):
        if ident == ID_BTN_ORDEN:
            estado["click"] = True
            estado["barra"] = barra_click
            estado["popup"] = popup_click

    def completar(session):
        raise Cortado()

    sesion = Session()
    reemplazos = {
        "_get_session": lambda: sesion,
        "_pausa": lambda *a, **k: None,
        "_enter": lambda *a, **k: None,
        "_reset_a_menu_principal": lambda *a, **k: None,
        "_escribir_titulo_con_sufijo": lambda *a, **k: "VILLANUEVA 1356 PPU",
        "_forzar_grupo_planif_puntual": lambda *a, **k: None,
        "_fijar_status": lambda *a, **k: None,
        "_presionar_boton": presionar,
        "_completar_popup_crear_orden": completar,
    }
    originales = {k: getattr(sap_client, k) for k in reemplazos}
    for k, v in reemplazos.items():
        setattr(sap_client, k, v)
    try:
        sap_client.procesar_iw22(Aviso(numero=AVISO, posiciones=[Posicion(
            row_index=151, aviso=AVISO, especie="FRESNO", altura="10",
            clave_poda="AR-PP01", clave_retiro="", condicion="ACEPTADO.",
            estado="INIC", direccion="VILLANUEVA 1356")]))
        return None, estado["click"]
    except Exception as e:
        return e, estado["click"]
    finally:
        for k, v in originales.items():
            setattr(sap_client, k, v)


def canal(exc) -> str:
    """Canal de la línea que escribe main.py para un `SapRechazaOrden`."""
    linea = f"2026-10-19 15:05:05,271 [ERROR] Aviso {AVISO}: {exc}"
    incs = extraer(linea)
    if not incs:
        return "ninguno"
    return "telegram" if filtrar_tecnicas(incs, "arbolado") else "pdf"


def chequeo(ok: bool, texto: str) -> int:
    print(f"[{'OK ' if ok else 'FAIL'}] {texto}")
    return 0 if ok else 1


def main() -> int:
    fallos = total = 0

    # 1. Grabar rechazado: se corta ahí, sin tocar Crear orden.
    exc, click = correr(RIESGO, PIDE_GRABAR)
    total += 4
    fallos += chequeo(isinstance(exc, sap_client.SapRechazaOrden),
                      f"Grabar con barra E corta con SapRechazaOrden ({type(exc).__name__})")
    fallos += chequeo(not click, "no se presiona Crear orden")
    fallos += chequeo("Riesgo" in str(exc), f"el motivo lleva el texto de SAP: {exc}")
    fallos += chequeo(canal(exc) == "pdf", f"va al PDF de Guido ({canal(exc)})")
    print()

    # 2. El caso del 19/10: el Grabar no dijo nada, el click pide grabar.
    for barra_grabar, nombre in ((("", ""), "barra vacía"), (GRABADO_OK, "barra OK")):
        exc, click = correr(barra_grabar, PIDE_GRABAR)
        total += 5
        fallos += chequeo(isinstance(exc, sap_client.SapRechazaOrden),
                          f"[{nombre}] 'debe guardar' sin popup corta con "
                          f"SapRechazaOrden ({type(exc).__name__})")
        fallos += chequeo("debe guardar" in str(exc), f"lleva la barra del click: {exc}")
        fallos += chequeo("Tras grabar" in str(exc), "lleva la barra del Grabar")
        fallos += chequeo("ya exista una orden" not in str(exc),
                          "ya no adivina 'ya existe una orden'")
        fallos += chequeo(canal(exc) == "pdf", f"va al PDF de Guido ({canal(exc)})")
        print()

    # 2b. Barra desconocida sin popup: causa desconocida, sigue siendo nuestra.
    exc, _ = correr(GRABADO_OK, ("E", "Error de comunicación con el servidor"))
    total += 2
    fallos += chequeo(isinstance(exc, sap_client.SapRechazaOrden),
                      f"barra E desconocida corta con SapRechazaOrden ({type(exc).__name__})")
    fallos += chequeo(canal(exc) == "telegram", f"va a Telegram ({canal(exc)})")
    print()

    # 3. Caminos de siempre.
    exc, click = correr(GRABADO_OK, ("", ""), popup_click="Abrir orden")
    total += 1
    fallos += chequeo(isinstance(exc, Cortado),
                      f"popup 'Abrir orden' sigue al popup de clase ({type(exc).__name__})")
    exc, click = correr(GRABADO_OK, ("", ""))
    total += 1
    fallos += chequeo(isinstance(exc, Cortado),
                      f"sin popup y sin error sigue el camino de siempre ({type(exc).__name__})")

    print("=" * 72)
    print(f"{total - fallos}/{total} OK")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
