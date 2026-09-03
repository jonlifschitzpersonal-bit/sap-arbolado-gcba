"""
Reparación puntual del 03/09/2026 — fila 274, orden 408369962 (S00964153/26,
DEL LIBERTADOR AV. 2677): la orden ARRE quedó sin su ARME.

    py _reparar_arme_2026-09-03.py [--dry-run]

Qué pasó. En la corrida de las 15:00, IW36 abrió la pantalla de acceso pero nunca
llegó a la cabecera del ARME (fallaron KTEXT, ILART, INGPR, VAPLZ, la pestaña
tabpIHKZ, el status y la liberación, todos con error 619). Como la barra de estado
no se limpia sola, `_extraer_numero_orden` leyó ahí el mensaje de la ARRE recién
creada y devolvió el nº de la MADRE. El Sheet quedó con C=D=408369962 y la corrida
cerró con "3/3 avisos procesados correctamente".

Verificado en IW33: 408369961 es una Orden de Medición (un ARME real, del aviso que
sí funcionó) y 408369963 es una Orden de Replanteo de una extracción ajena. O sea
que el ARME de 408369962 NO existe.

Por qué un script propio y no `_reparar_avisos.py`: ese busca el aviso entre los
INIC del Drive, así que obligaría a poner la col E en INIC primero — y con la col C
ya cargada el flujo omite el caso entero (`drive_client.msg_orden_ya_cargada`),
dejando un renglón innecesario en el PDF de Guido. Acá no hace falta tocar la col E:
la orden existe y lo único mal es la col D.

Seguridad: si IW36 vuelve a fallar, `procesar_iw36` ahora devuelve string vacío
(la guarda que se agregó en la sesión 57) y esto aborta SIN tocar el Drive.
"""
from __future__ import annotations

import sys
import time

sys.path.insert(0, r"C:\Users\GCBA\Desktop\claude\_alertas")

import entorno
import drive_client as dc
import sap_client as sc

FILA = 274
AVISO = "S00964153/26"
DIRECCION = "DEL LIBERTADOR AV. 2677"
ORDEN = "408369962"
ARME_FANTASMA = "408369962"   # lo que quedó mal escrito en la col D

KOPF = ("wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1100"
        "/subSUB_KOPF:SAPLCOIH:1102")

# Transacciones que se pueden pisar: sólo miran, no editan. El propio script deja
# IW33 abierta al leer el título de la orden, así que sin esto una segunda corrida
# aborta por culpa de la primera.
TX_VISUALIZACION = {"", "S000", "IW33", "IW39", "IW29"}


def leer_titulo_orden(session, nro: str) -> str:
    """Lee el título de la orden en IW33 (visualizar). No modifica nada."""
    session.StartTransaction("IW33")
    time.sleep(1.5)
    sc._descartar_popup_cambios(session)
    session.findById("wnd[0]/usr/ctxtCAUFVD-AUFNR").Text = nro
    session.findById("wnd[0]").sendVKey(0)
    time.sleep(1.5)
    return session.findById(f"{KOPF}/txtCAUFVD-KTEXT").Text.strip()


def main() -> int:
    dry = "--dry-run" in sys.argv

    # 1. Semáforo: hay UNA sola sesión de SAP para los tres proyectos.
    sem = entorno.se_puede_tocar_sap()
    if not sem.libre:
        print(f"ABORTO: el semáforo está en rojo ({sem.motivo}). No se toca SAP.")
        return 1
    est = entorno.estado_sap()
    if est.estado not in entorno.SAP_UTILIZABLE:
        print(f"ABORTO: SAP no está sano -> {est}")
        return 1
    # `OCUPADO` solo no alcanza para frenar: el semáforo ya garantizó que no hay
    # corridas, y lo que suele quedar abierto es la IW33 de este mismo script. Pero
    # si hay una transacción de EDICIÓN, es alguien trabajando: no se le pisa.
    tx = (est.transaccion or "").upper()
    if tx not in TX_VISUALIZACION:
        print(f"ABORTO: hay una transacción abierta que no es de visualización "
              f"('{tx}'). Cerrarla antes de correr esto.")
        return 1
    print(f"semáforo : {sem.motivo}")
    print(f"SAP      : {est.detalle}")

    # 2. Verificar la fila por contenido, nunca por nº de fila solo.
    sheet = dc._get_sheet()
    problemas = dc.verificar_estructura(sheet)
    if problemas:
        print(f"ABORTO: los headers del Sheet cambiaron -> {problemas}")
        return 1

    fila = sheet.get_all_values()[FILA - 1]
    aviso = fila[dc.COL_B].strip()
    direccion = fila[dc.COL_A].strip()
    orden_sheet = fila[dc.COL_C].strip()
    arme_sheet = fila[dc.COL_D].strip()

    print(f"fila {FILA} : aviso='{aviso}' dir='{direccion}' "
          f"C='{orden_sheet}' D='{arme_sheet}'")

    if aviso != AVISO or direccion != DIRECCION:
        print(f"ABORTO: la fila {FILA} ya no es {AVISO} / {DIRECCION}.")
        return 1
    if orden_sheet != ORDEN:
        print(f"ABORTO: la col C dice '{orden_sheet}' y esperaba '{ORDEN}'.")
        return 1
    if arme_sheet != ARME_FANTASMA:
        print(f"ABORTO: la col D dice '{arme_sheet}', que ya no es el fantasma "
              f"'{ARME_FANTASMA}' — alguien la tocó. No piso nada.")
        return 1

    # Todo lo que toca SAP va acá adentro, para devolver la sesión al menú pase lo
    # que pase: si queda una transacción abierta, el keep-alive deja de pingear y
    # la corrida siguiente arranca sobre una pantalla que no espera.
    session = sc._get_session()
    try:
        return _crear_arme_y_anotar(session, sheet, dry)
    finally:
        sc._reset_a_menu_principal(session)
        print("SAP devuelto al menú principal.")


def _crear_arme_y_anotar(session, sheet, dry: bool) -> int:
    # 3. Título real de la orden, leído de SAP (no inventado).
    titulo = leer_titulo_orden(session, ORDEN)
    if not titulo:
        print("ABORTO: no pude leer el título de la orden en IW33.")
        return 1
    if not titulo.upper().endswith("PPU"):
        titulo = f"{titulo} PPU"
    print(f"título   : '{titulo}'")

    if dry:
        print("\n[DRY-RUN] acá crearía el ARME en IW36 y escribiría la col D. No hago nada.")
        return 0

    # 4. Crear el ARME. Con la guarda de la sesión 57, si IW36 no abre devuelve "".
    arme = sc.procesar_iw36(ORDEN, titulo)
    if not arme or arme == ORDEN:
        print(f"ABORTO: IW36 no devolvió un ARME válido (valor='{arme}'). "
              "El Drive queda intacto. Revisar arbolado.log.")
        return 1
    print(f"ARME creado: {arme}")

    # 5. Escribir SOLO la col D. La C y la E ya están bien.
    sheet.batch_update([{"range": f"D{FILA}", "values": [[arme]]}])
    sheet.format(f"C{FILA}:D{FILA}", {"textFormat": {"bold": True}})

    # 6. Verificar releyendo: el "OK" del log no es evidencia.
    rele = sheet.get_all_values()[FILA - 1]
    print(f"RELECTURA fila {FILA}: aviso='{rele[dc.COL_B].strip()}' "
          f"dir='{rele[dc.COL_A].strip()}' C='{rele[dc.COL_C].strip()}' "
          f"D='{rele[dc.COL_D].strip()}' E='{rele[dc.COL_E].strip()}'")

    ok = rele[dc.COL_D].strip() == arme and rele[dc.COL_C].strip() == ORDEN
    if ok:
        print(f"OK — la orden {ORDEN} ya tiene su ARME {arme} y el Sheet lo refleja.")
        print(f"Verificar aparte en IW33 que {arme} sea 'Orden de Medición'.")
    else:
        print(f"*** La relectura no coincide. El ARME {arme} EXISTE en SAP: "
              f"anotarlo a mano en D{FILA}. ***")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
