r"""
Corrige dos órdenes de CONVENCION 1939 (aviso S01376806/26). OK de Jonathan, 29/12/2026.

Con SAP muy lento, puntuales no pudo escribir la cabecera y grabó igual:
  ARRE 408413896: clase de actividad vacía (va PPU) y fechas 25/12-03/01 (van 01/12-31/12)
  ARME 408413897: fechas ídem

Sólo toca esos campos, y sólo si la orden está como se leyó hoy en IW33. Ante cualquier
cartel que no conoce, sale SIN grabar. Verifica releyendo en IW33.
"""
import sys
import time

import sap_client as s
from sap_aceptar_plantaciones import _buscar_control, _leer_status_usuario

BIEN = {"ctxtCAUFVD-ILART": "PPU", "ctxtCAUFVD-GSTRP": "01.12.2026", "ctxtCAUFVD-GLTRP": "31.12.2026"}
MAL = {"ctxtCAUFVD-GSTRP": "25.12.2026", "ctxtCAUFVD-GLTRP": "03.01.2027"}
ORDENES = {"408413896": ("ARRE", {**MAL, "ctxtCAUFVD-ILART": ""}),
           "408413897": ("ARME", {**MAL, "ctxtCAUFVD-ILART": "PPU"})}
ses = s._get_session()


def txt(nombre):
    c = _buscar_control(ses, nombre)
    if c is None:
        raise RuntimeError(f"no encuentro el campo {nombre}")
    return c.Text.strip()


def sin_carteles(cuando):
    if ses.Children.Count > 1:
        raise RuntimeError(f"cartel inesperado {cuando}: '{ses.findById('wnd[1]').Text}' {s._texto_popup(ses)}")


def abrir(tx, orden):
    s._reset_a_menu_principal(ses)
    s._ir_a_transaccion(ses, tx)
    ses.findById("wnd[0]/usr/ctxtCAUFVD-AUFNR").Text = orden
    s._enter(ses, 1)
    s._pausa(s.PAUSA_L)
    sin_carteles(f"al abrir {orden} en {tx}")
    s._seleccionar_tab(ses, "tabpIHKZ")
    s._pausa(s.PAUSA)
    if txt("txtCAUFVD-AUFNR").lstrip("0") != orden:
        raise RuntimeError(f"{tx} no abrió {orden}: {s._barra_estado(ses)}")


def valores():
    return {c: txt(c) for c in BIEN}


fallo = False
for orden, (clase, mal) in ORDENES.items():
    try:
        abrir("IW32", orden)
        hay = valores()
        if hay == BIEN:
            print(f"{orden}: ya estaba bien, no la toco", flush=True)
            continue
        ident = (txt("ctxtCAUFVD-AUART"), txt("txtCAUFVD-KTEXT"), _leer_status_usuario(ses))
        if hay != mal or ident != (clase, "CONVENCION 1939 PPU", "EJEC"):
            raise RuntimeError(f"no está como la leí hoy, no la toco: {ident} {hay}")
        for campo, valor in BIEN.items():
            if hay[campo] != valor:
                _buscar_control(ses, campo).Text = valor
                s._pausa(0.2)
        s._enter(ses, 1)
        s._pausa(s.PAUSA_L)
        s._confirmar_advertencias(ses)
        sin_carteles("al validar")
        if s._tipo_barra(ses) in ("E", "A") or valores() != BIEN:
            raise RuntimeError(f"SAP no tomó los valores: {valores()} barra '{s._barra_estado(ses)}'")
        s._guardar(ses)
        # Al grabar, SAP advierte de la fecha pasada y del día no laborable, y no graba hasta el Enter.
        for _ in range(6):
            barra = s._barra_estado(ses).lower()
            if s._tipo_barra(ses) != "W" or not ("en el pasado" in barra or "laborable" in barra):
                break
            print(f"{orden}: confirmo '{barra}'", flush=True)
            s._enter(ses, 1)
            s._pausa(s.PAUSA_L)
        print(f"{orden}: tras grabar, barra [{s._tipo_barra(ses)}] '{s._barra_estado(ses)}'", flush=True)
        sin_carteles("al grabar")
        abrir("IW33", orden)
        quedo = valores()
        print(f"{orden}: relectura {'OK' if quedo == BIEN else 'MAL'} {quedo} "
              f"{_leer_status_usuario(ses)}", flush=True)
        fallo |= quedo != BIEN
    except Exception as e:
        fallo = True
        print(f"{orden}: ERROR {e}", flush=True)
        import sap_aceptar_extracciones as ext
        ext.salir_sin_grabar(ses)
s._reset_a_menu_principal(ses)
sys.exit(1 if fallo else 0)
