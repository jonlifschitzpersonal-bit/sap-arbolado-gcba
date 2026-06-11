"""
Audita en SAP (READ-ONLY) las filas del Drive marcadas col E=CANC.

Motivo (11/06/2026): se detectó que `_cancelar_denegados.py` marcaba CANC en el
Drive sin verificar que SAP realmente hubiera quedado cancelado (falso positivo
reportado por Guido en S00673094/26 y S00673617/26). El criterio de éxito
"33/33 OK" de la sesión 9 y todas las corridas posteriores usaron ese mismo
camino no verificado → puede haber MÁS avisos con Drive=CANC pero SAP≠CANC.

Este script abre cada aviso CANC en IW22 (sin grabar), lee el estado de usuario
real (ASTXT) y lista los que NO están cancelados en SAP — esos son los que hay
que re-cancelar.

NO modifica nada: sólo navega y lee. Igual conviene correrlo con SAP libre
(navega a IW22, así que no lo corras si hay alguien con una carga a medias).

Uso:
    py _audit_cancelados_sap.py
    py _audit_cancelados_sap.py --limit 10
    py _audit_cancelados_sap.py --solapa PUNTUALES   # default
"""

import argparse
import time
import win32com.client

from drive_client import _get_sheet, COL_B, COL_E

ID_CAMPO_AVISO = "wnd[0]/usr/ctxtRIWO00-QMNUM"
ID_ESTADO_AVISO = "wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/txtRIWO00-ASTXT"


def get_session():
    sap = win32com.client.GetObject("SAPGUI")
    return sap.GetScriptingEngine.Children(0).Children(0)


def leer(session, id_):
    try:
        return session.findById(id_).Text
    except Exception:
        return ""


def main():
    parser = argparse.ArgumentParser(description="Audita en SAP las filas CANC del Drive")
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()

    sheet = _get_sheet()
    all_rows = sheet.get_all_values()

    # Filas con col E == CANC (mantenemos la fila para reportar)
    cancelados = []
    for i, row in enumerate(all_rows[1:], start=2):
        estado = row[COL_E].strip() if COL_E < len(row) else ""
        aviso = row[COL_B].strip() if COL_B < len(row) else ""
        if estado == "CANC" and aviso:
            cancelados.append((i, aviso))

    if args.limit:
        cancelados = cancelados[: args.limit]

    print(f"Filas CANC en el Drive a verificar en SAP: {len(cancelados)}\n")
    print(f"{'fila':>5} | {'aviso':<16} | {'estado SAP (ASTXT)':<28} | veredicto")
    print("-" * 90)

    session = get_session()
    ok_en_sap = []
    falsos_positivos = []
    no_leidos = []

    for fila, aviso in cancelados:
        try:
            session.StartTransaction("IW22")
            time.sleep(1.0)
            # Descartar popup "modificaciones no grabadas" si aparece
            try:
                session.findById("wnd[1]").sendVKey(0)
                time.sleep(0.3)
            except Exception:
                pass
            session.findById(ID_CAMPO_AVISO).Text = aviso
            session.findById("wnd[0]").sendVKey(0)  # Enter
            time.sleep(0.9)
            estado = leer(session, ID_ESTADO_AVISO).strip()
        except Exception as e:
            estado = f"<error: {e.__class__.__name__}>"

        if not estado:
            veredicto = "?? no se pudo leer"
            no_leidos.append((fila, aviso))
        elif "CANC" in estado.upper():
            veredicto = "OK (cancelado en SAP)"
            ok_en_sap.append((fila, aviso))
        else:
            veredicto = "** FALSO POSITIVO - re-cancelar **"
            falsos_positivos.append((fila, aviso, estado))

        print(f"{fila:>5} | {aviso:<16} | {estado:<28} | {veredicto}")

    print("\n" + "=" * 60)
    print(f"Total verificados      : {len(cancelados)}")
    print(f"  OK (CANC en SAP)     : {len(ok_en_sap)}")
    print(f"  FALSOS POSITIVOS     : {len(falsos_positivos)}")
    print(f"  No leídos (revisar)  : {len(no_leidos)}")

    if falsos_positivos:
        print("\nFALSOS POSITIVOS (Drive=CANC pero SAP!=CANC) - re-cancelar:")
        for fila, aviso, estado in falsos_positivos:
            print(f"  fila {fila} | {aviso} | estado SAP = {estado!r}")
        # Lista lista para pegar al script de cancelación si hace falta
        print("\n  avisos:", ", ".join(a for _, a, _ in falsos_positivos))

    if no_leidos:
        print("\nNo leídos (verificar a mano):")
        for fila, aviso in no_leidos:
            print(f"  fila {fila} | {aviso}")

    print("\nFin. SAP queda en la última pantalla abierta (read-only, nada grabado).")


if __name__ == "__main__":
    main()
