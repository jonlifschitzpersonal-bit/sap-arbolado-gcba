"""
Read-only (IW23, visualización): calibración del flujo "Problemas de intervención".

Lee del Sheet una muestra de avisos de la solapa 'Problemas de intervención de
arbolado' por cada valor de la col G (Estado) —los ya resueltos a mano por Alexis
(col E = DERIVADO / CANC)— más los que todavía no se tocaron (col E vacía), y por
cada uno abre IW23 y vuelca: status de usuario, grupo planificador (VIQMEL-INGRP),
prestación (MNCOD/TXTCDSM de la pestaña Prestaciones) y título.

Para qué: saber con evidencia qué grupo planificador queda en cada prestación
destino (6.06 sólo vale con ARP; poda lineal va con AR1) y en qué status y con qué
prestación llegan los avisos nuevos. NO graba nada: IW23 no permite modificar.

Uso:
    py _calibrar_intervencion.py                # 3 por cada valor de G + 4 sin tocar
    py _calibrar_intervencion.py --por-valor 5
    py _calibrar_intervencion.py --aviso S00XXXXXX/26 [--aviso ...]

Se niega a correr si el semáforo de SAP no está en verde (salvo --forzar).
"""

import argparse
import sys
import time
import unicodedata
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "_alertas"))

ID_AVISO = "wnd[0]/usr/ctxtRIWO00-QMNUM"
ID_ESTADO = "wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/txtRIWO00-ASTXT"
ID_STATUS_SIS = "wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/txtRIWO00-STTXT"
ID_TITULO = ("wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/subNOTIF_TYPE:SAPLIQS0:1051"
             "/txtVIQMEL-QMTXT")
IDS_INGRP = (
    "wnd[0]/usr/tabsTAB_GROUP_10/tabp10\\TAB01/ssubSUB_GROUP_10:SAPLIQS0:7235"
    "/subCUSTOM_SCREEN:SAPLIQS0:7212/subSUBSCREEN_2:SAPLIQS0:7326/ctxtVIQMEL-INGRP",
    "wnd[0]/usr/ctxtVIQMEL-INGRP",
)
TAB_PRESTACIONES = "wnd[0]/usr/tabsTAB_GROUP_10/tabp10\\TAB11"
TBL = (TAB_PRESTACIONES +
       "/ssubSUB_GROUP_10:SAPLIQS0:7120/tblSAPLIQS0MASSNAHMEN_VIEWER")


def _norm(s) -> str:
    s = unicodedata.normalize("NFKD", str(s or ""))
    return " ".join("".join(c for c in s if not unicodedata.combining(c)).lower().split())


def _leer(s, path) -> str:
    try:
        return (s.findById(path).Text or "").strip()
    except Exception:
        return "<no existe>"


def _muestra_del_sheet(por_valor: int) -> list[tuple[str, str, str, str]]:
    from dotenv import load_dotenv
    load_dotenv()
    from drive_client import _get_spreadsheet
    ss = _get_spreadsheet()
    ws = next(w for w in ss.worksheets()
              if _norm(w.title).startswith("problemas de interv"))
    filas = ws.get_all_values()
    hdr = [_norm(h) for h in filas[0]]
    i_av, i_dir = hdr.index("aviso"), hdr.index("direccion")
    i_e, i_g = hdr.index("estado en sap"), hdr.index("estado")
    grupos = defaultdict(list)
    for f in filas[1:]:
        f = f + [""] * (len(hdr) - len(f))
        if not f[i_av].strip():
            continue
        clave = f[i_g].strip() or "(G vacía)"
        if not f[i_e].strip():
            clave = "(sin tocar) " + clave
        grupos[clave].append((f[i_av].strip(), f[i_dir].strip(), f[i_e].strip(), f[i_g].strip()))
    out = []
    for clave, lst in sorted(grupos.items()):
        out.extend(lst[-por_valor:] if not clave.startswith("(sin tocar)") else lst[-4:])
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--por-valor", type=int, default=3)
    ap.add_argument("--aviso", action="append", default=[])
    ap.add_argument("--forzar", action="store_true")
    args = ap.parse_args()

    if not args.forzar:
        import entorno
        sem = entorno.se_puede_tocar_sap()
        if not sem.libre:
            print(f"SAP no está libre: {sem.motivo}. No se corre.")
            return 2

    casos = ([(a, "", "", "") for a in args.aviso] if args.aviso
             else _muestra_del_sheet(args.por_valor))

    import win32com.client
    s = win32com.client.GetObject("SAPGUI").GetScriptingEngine.Children(0).Children(0)

    def nav(tx):
        s.findById("wnd[0]/tbar[0]/okcd").Text = tx
        s.findById("wnd[0]").sendVKey(0)
        time.sleep(0.8)

    print("aviso | E | G || status | INGRP | prestaciones | título")
    for aviso, _dir, e, g in casos:
        try:
            nav("/nIW23")
            s.findById(ID_AVISO).Text = aviso
            s.findById("wnd[0]").sendVKey(0)
            time.sleep(1.2)
            est = _leer(s, ID_ESTADO) + " / sis " + _leer(s, ID_STATUS_SIS)
            tit = _leer(s, ID_TITULO)
            ingrp = "<no existe>"
            for p in IDS_INGRP:
                ingrp = _leer(s, p)
                if ingrp != "<no existe>":
                    break
            prest = []
            try:
                s.findById(TAB_PRESTACIONES).Select()
                time.sleep(0.8)
                for fila in range(4):
                    cod = _leer(s, f"{TBL}/ctxtVIQMSM-MNCOD[2,{fila}]")
                    if cod in ("", "<no existe>"):
                        break
                    grp = _leer(s, f"{TBL}/ctxtVIQMSM-MNGRP[1,{fila}]")
                    txt = _leer(s, f"{TBL}/ctxtRIWO00-TXTCDSM[3,{fila}]")
                    prest.append(f"{grp}/{cod} {txt}")
            except Exception as ex:
                prest.append(f"<tab Prestaciones: {type(ex).__name__}>")
            print(f"{aviso} | {e} | {g} || {est} | {ingrp} | {'; '.join(prest)} | {tit}")
        except Exception as ex:
            print(f"{aviso} | {e} | {g} || ERROR {type(ex).__name__}: {ex}")
    nav("/n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
