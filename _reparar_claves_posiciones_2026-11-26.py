r"""
Reparación puntual (26/11/2026): claves de 2ª/3ª posición cargadas con la regla vieja.

Hasta el 26/11 la U/V vacía se completaba con U=AR-PP01 ("poda primer árbol") en
toda posición y la V por condición. Ellos cargan la 2ª/3ª con AR-PP02 y la V por
altura (`docs/decisiones.md`, 26/11/2026). Guido: corregir las órdenes cuya ARME
no esté aceptada.

Tres pasos, cada uno a pedido — el único que escribe en SAP es el último:

    py _reparar_claves_posiciones_2026-11-26.py --casos      # log + Sheet, sin SAP
    py _reparar_claves_posiciones_2026-11-26.py --relevar    # IW33, sólo visualizar
    py _reparar_claves_posiciones_2026-11-26.py --corregir --orden 408397462
    py _reparar_claves_posiciones_2026-11-26.py --corregir   # todas las corregibles

Qué se corrige: SÓLO la operación de una posición que el robot autocompletó
(sale del log de la carga), y SÓLO si el Sheet hoy tiene esa clave cargada y es
otra. La posición de la operación se deduce del orden de carga (todas las U por
posición, después todas las V) y se exige que SAP muestre en esa fila
exactamente la clave que el robot escribió: si no coincide, el caso se informa y
no se toca. Se corrigen la ARRE y la ARME (la ARME copia las operaciones de la
ARRE al crearse). ARME en `ACEP` ⇒ no se toca ninguna de las dos.
"""
from __future__ import annotations

import argparse
import json
import logging
import re
import sys
import time
from pathlib import Path

import win32com.client

from drive_client import (
    _get_sheet, _parsear_avisos_col_b, _normalizar, condicion_canonica,
    COL_A, COL_B, COL_O, COL_U, COL_V,
)
from sap_client import (
    _ir_a_transaccion, _confirmar_advertencias, _ir_a_pestana_oper,
    _tabla_oper_disponible, _manejar_popup_texto_estandar, _seleccionar_tab,
    _guardar, _barra_estado, _tipo_barra, _reset_a_menu_principal,
    TABLA_OPER, VKEY_ENTER, PAUSA_L,
)

BASE = Path(__file__).resolve().parent
LOG = BASE / "arbolado.log"
CASOS = BASE / "reportes" / "reparar_claves_casos_2026-11-26.json"
RELEVAMIENTO = BASE / "reportes" / "reparar_claves_relevamiento_2026-11-26.json"
RESULTADO = BASE / "reportes" / "reparar_claves_resultado_2026-11-26.json"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(),
              logging.FileHandler(BASE / "reparar_claves_2026-11-26.log", encoding="utf-8")],
)
logger = logging.getLogger("reparar_claves")

RE_INICIO = re.compile(r"Inicio del agente")
RE_SUMA = re.compile(r"\[INFO\] Fila (\d+) \((.*) / (S\d+/\d\d)\): col E vacía y col O = '([^']*)' — se suma")
RE_AUTO = re.compile(r"\[INFO\] Fila (\d+) \((S\d+/\d\d)\): ([UV]) vacia -> auto-rellenada con (AR-\w+)")
RE_PROC = re.compile(r"--- Procesando aviso (S\d+/\d\d) \((\d+) posición/es\) ---")
RE_DRIVE = re.compile(r"Drive actualizado: orden=(\d+) ARME=(\d+) en fila\(s\) \[([\d, ]+)\]")
RE_OK = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d).*\] Aviso (S\d+/\d\d): OK — orden=(\d+) ARME=(\d+)")

HASTA = "2026-11-26 11:40"   # la regla nueva entró en vigor después


# ---------------------------------------------------------------- 1. casos

def _casos_del_log() -> list[dict]:
    """Cargas OK con alguna 2ª/3ª posición autocompletada, en el orden de carga."""
    casos, suma, auto, filas_drive, n_pos = [], {}, {}, {}, {}
    for line in LOG.open(encoding="utf-8", errors="replace"):
        if RE_INICIO.search(line):
            suma, auto, filas_drive, n_pos = {}, {}, {}, {}
            continue
        m = RE_PROC.search(line)
        if m:
            n_pos[m.group(1)] = int(m.group(2))
            continue
        m = RE_SUMA.search(line)
        if m:
            fila, d, av, cond = m.groups()
            suma[(av, int(fila))] = (d, cond)
            continue
        m = RE_AUTO.search(line)
        if m:
            fila, av, k, val = m.groups()
            auto.setdefault((av, int(fila)), {})[k] = val
            continue
        m = RE_DRIVE.search(line)
        if m:
            filas_drive[m.group(1)] = [int(x) for x in m.group(3).split(",")]
            continue
        m = RE_OK.search(line)
        if not m or m.group(1) >= HASTA:
            continue
        ts, av, orden, arme = m.groups()
        filas = filas_drive.get(orden)
        n = n_pos.get(av) or (len(filas) if filas else 0)
        sumadas = sorted(f for (a, f) in suma if a == av)
        if not n or not sumadas:
            continue
        # Orden de carga = orden de fila. Si el Drive se reubicó en la corrida, el
        # renglón "Drive actualizado" trae las filas ya corridas: entonces la k sale
        # del rango (las filas que se suman van después de las que estaban en INIC).
        # La relectura de SAP confirma igual que en esa operación esté lo del robot.
        if filas and all(f in filas for f in sumadas):
            orden_k = {f: k for k, f in enumerate(filas)}
            inferido = False
        else:
            orden_k = {f: n - len(sumadas) + r for r, f in enumerate(sumadas)}
            inferido = True
        posiciones = []
        for f, k in sorted(orden_k.items(), key=lambda x: x[1]):
            d, cond = suma.get((av, f), ("", ""))
            posiciones.append({"k": k, "fila_carga": f, "direccion": d, "condicion": cond,
                               "auto": auto.get((av, f), {}), "k_inferido": inferido})
        afectadas = [p for p in posiciones if p["condicion"] and p["auto"]]
        if afectadas:
            casos.append({"cargado": ts, "aviso": av, "arre": orden, "arme": arme,
                          "n": n, "posiciones": posiciones})
    # Si un aviso se cargó dos veces, vale la última.
    por_aviso = {}
    for c in casos:
        por_aviso[c["aviso"]] = c
    return list(por_aviso.values())


def armar_casos() -> list[dict]:
    casos = _casos_del_log()
    rows = _get_sheet().get_all_values()[1:]

    def col(r, i):
        return r[i].strip() if i < len(r) else ""

    for c in casos:
        filas_sheet = [(i + 2, r) for i, r in enumerate(rows)
                       if c["aviso"] in _parsear_avisos_col_b(col(r, COL_B))]
        for p in c["posiciones"]:
            p["correcciones"] = []
            if not p["condicion"]:
                continue
            cond = condicion_canonica(_normalizar(p["condicion"]))
            match = [(i, r) for i, r in filas_sheet
                     if col(r, COL_A) == p["direccion"]
                     and condicion_canonica(_normalizar(col(r, COL_O))) == cond]
            if len(match) != 1:
                p["problema"] = (f"no se encontró una única fila en el Sheet con "
                                 f"'{p['direccion']}' / '{p['condicion']}' ({len(match)})")
                continue
            fila_hoy, r = match[0]
            p["fila_hoy"] = fila_hoy
            p["sheet_hoy"] = {"U": col(r, COL_U), "V": col(r, COL_V)}
            for k, robot in p["auto"].items():
                hoy = p["sheet_hoy"][k]
                if not hoy:
                    p.setdefault("sin_dato", []).append(k)
                elif hoy != robot:
                    idx = p["k"] if k == "U" else c["n"] + p["k"]
                    p["correcciones"].append({"col": k, "op_idx": idx, "de": robot, "a": hoy})
    CASOS.write_text(json.dumps(casos, ensure_ascii=False, indent=1), encoding="utf-8")
    return casos


# ---------------------------------------------------------------- SAP

def _session():
    return win32com.client.GetObject("SAPGUI").GetScriptingEngine.Children(0).Children(0)


_KOPF = ("wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:{lvl}"
         "/subSUB_KOPF:SAPLCOIH:1102/{campo}")


def _cabecera(s, campo: str) -> str:
    for lvl in ("1107", "1100"):
        try:
            return s.findById(_KOPF.format(lvl=lvl, campo=campo)).Text.strip()
        except Exception:
            continue
    return ""


def _abrir(s, tcode: str, orden: str) -> None:
    _ir_a_transaccion(s, tcode)
    s.findById("wnd[0]/usr/ctxtCAUFVD-AUFNR").Text = orden
    s.findById("wnd[0]").sendVKey(VKEY_ENTER)
    time.sleep(PAUSA_L)
    if _tipo_barra(s) in ("E", "A"):
        raise RuntimeError(f"{tcode} {orden}: SAP dice '{_barra_estado(s)}'")
    _confirmar_advertencias(s)


def _celda(s, campo: str, col: int, fila: int) -> str | None:
    for pref in ("ctxt", "txt"):
        try:
            return s.findById(f"{TABLA_OPER}/{pref}{campo}[{col},{fila}]").Text.strip()
        except Exception:
            continue
    return None


def _leer_oper(s) -> list[dict]:
    _ir_a_pestana_oper(s)
    if not _tabla_oper_disponible(s):
        raise RuntimeError("no se pudo activar la pestaña Oper.")
    ops, vacias = [], 0
    for i in range(30):
        clave = _celda(s, "AFVGD-KTSCH", 5, i)
        if clave is None:
            break
        clave = clave.strip("_ ")          # IW33 muestra las filas vacías como '_______'
        if not clave:
            vacias += 1
            if vacias >= 2:
                break
            continue
        vacias = 0
        ops.append({"fila": i, "op": _celda(s, "AFVGD-VORNR", 0, i) or "",
                    "clave": clave, "texto": _celda(s, "AFVGD-LTXA1", 7, i) or ""})
    return ops


def leer_orden(s, orden: str) -> dict:
    """IW33: status y operaciones. No bloquea la orden."""
    _abrir(s, "IW33", orden)
    datos = {"orden": orden, "status_usuario": _cabecera(s, "txtCAUFVD-ASTTX"),
             "status_sistema": _cabecera(s, "txtCAUFVD-STTXT"),
             "titulo": _cabecera(s, "txtCAUFVD-KTEXT"), "ops": _leer_oper(s)}
    _reset_a_menu_principal(s)
    return datos


def relevar(casos: list[dict], todos: bool = False, destino: Path = RELEVAMIENTO) -> list[dict]:
    s = _session()
    out = []
    for c in casos:
        con_corr = any(p["correcciones"] for p in c["posiciones"])
        if con_corr == todos:      # --todos: releva justo los que NO tienen corrección
            continue
        r = {"aviso": c["aviso"]}
        for tipo in ("arre", "arme"):
            try:
                r[tipo] = leer_orden(s, c[tipo])
            except Exception as e:
                r[tipo] = {"orden": c[tipo], "error": str(e)}
                _reset_a_menu_principal(s)
        logger.info(f"{c['aviso']}: ARRE {c['arre']} "
                    f"{r['arre'].get('status_usuario', '?')} "
                    f"{[o['clave'] for o in r['arre'].get('ops', [])]} | ARME {c['arme']} "
                    f"{r['arme'].get('status_usuario', '?')} "
                    f"{[o['clave'] for o in r['arme'].get('ops', [])]}")
        out.append(r)
    destino.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


# ---------------------------------------------------------------- 3. corregir

def plan(caso: dict, rel: dict) -> tuple[list[dict], str]:
    """(cambios [{orden, fila, de, a}], motivo si NO se corrige)."""
    arme = rel.get("arme", {})
    if "error" in arme or "error" in rel.get("arre", {}):
        return [], f"no se pudo leer: {arme.get('error') or rel['arre'].get('error')}"
    if "ACEP" in arme.get("status_usuario", "").split():
        return [], f"ARME {caso['arme']} aceptada ({arme['status_usuario']}) — Guido: no se corrige"
    cambios = []
    for tipo in ("arre", "arme"):
        ops = [o for o in rel[tipo]["ops"] if o["clave"].strip("_ ")]
        if len(ops) != 2 * caso["n"]:
            return [], (f"{tipo.upper()} {caso[tipo]} tiene {len(ops)} operaciones y la carga "
                        f"fue de {2 * caso['n']} — no se deduce cuál corregir, va a mano")
        for p in caso["posiciones"]:
            for corr in p["correcciones"]:
                op = ops[corr["op_idx"]]
                if op["clave"] == corr["a"]:
                    continue                    # ya está bien (lo corrigieron a mano)
                if op["clave"] != corr["de"]:
                    return [], (f"{tipo.upper()} {caso[tipo]} op {op['op']}: SAP tiene "
                                f"'{op['clave']}', se esperaba '{corr['de']}' — no se toca")
                cambios.append({"tipo": tipo, "orden": caso[tipo], "fila": op["fila"],
                                "op": op["op"], "de": corr["de"], "a": corr["a"]})
    return cambios, ""


def corregir_orden(s, orden: str, cambios: list[dict]) -> None:
    logger.info(f"IW32 {orden}: " + ", ".join(f"op {c['op']} {c['de']} -> {c['a']}" for c in cambios))
    _abrir(s, "IW32", orden)
    _ir_a_pestana_oper(s)
    if not _tabla_oper_disponible(s):
        raise RuntimeError(f"{orden}: no se pudo activar Oper. en IW32")
    for c in cambios:
        actual = _celda(s, "AFVGD-KTSCH", 5, c["fila"])
        if actual != c["de"]:
            raise RuntimeError(f"{orden} op {c['op']}: en IW32 dice '{actual}', no '{c['de']}'")
        s.findById(f"{TABLA_OPER}/ctxtAFVGD-KTSCH[5,{c['fila']}]").Text = c["a"]
        time.sleep(0.2)
    s.findById("wnd[0]").sendVKey(VKEY_ENTER)
    time.sleep(PAUSA_L)
    _manejar_popup_texto_estandar(s)
    _confirmar_advertencias(s)
    if _tipo_barra(s) in ("E", "A"):
        texto = _barra_estado(s)
        _reset_a_menu_principal(s)
        raise RuntimeError(f"{orden}: SAP rechazó la clave: '{texto}' (no se grabó)")
    _seleccionar_tab(s, "tabpIHKZ")
    _guardar(s)
    barra = _barra_estado(s)
    logger.info(f"IW32 {orden}: tras grabar -> [{_tipo_barra(s)}] '{barra}'")
    _reset_a_menu_principal(s)


def corregir(casos, relevamiento, solo: set[str] | None) -> None:
    s = _session()
    rel_por_aviso = {r["aviso"]: r for r in relevamiento}
    resultado = []
    for c in casos:
        if solo and c["arre"] not in solo and c["arme"] not in solo:
            continue
        rel = rel_por_aviso.get(c["aviso"])
        if not rel:
            continue
        cambios, motivo = plan(c, rel)
        if motivo:
            logger.warning(f"{c['aviso']}: NO se corrige — {motivo}")
            resultado.append({"aviso": c["aviso"], "estado": "omitido", "motivo": motivo})
            continue
        if not cambios:
            resultado.append({"aviso": c["aviso"], "estado": "ya estaba bien"})
            continue
        try:
            for tipo in ("arre", "arme"):
                mios = [x for x in cambios if x["tipo"] == tipo]
                if mios:
                    corregir_orden(s, c[tipo], mios)
            # Verificar releyendo: el OK del log no es evidencia.
            mal = []
            for tipo in ("arre", "arme"):
                ops = leer_orden(s, c[tipo])["ops"]
                for x in [x for x in cambios if x["tipo"] == tipo]:
                    if ops[x["fila"]]["clave"] != x["a"]:
                        mal.append(f"{c[tipo]} op {x['op']} quedó '{ops[x['fila']]['clave']}'")
            if mal:
                raise RuntimeError("la relectura no da lo corregido: " + "; ".join(mal))
            logger.info(f"OK {c['aviso']}: {len(cambios)} operación(es) corregidas y releídas")
            resultado.append({"aviso": c["aviso"], "estado": "corregido", "cambios": cambios})
        except Exception as e:
            logger.error(f"ERROR {c['aviso']}: {e}")
            resultado.append({"aviso": c["aviso"], "estado": "error", "motivo": str(e)})
            try:
                _reset_a_menu_principal(s)
            except Exception:
                pass
    previo = json.loads(RESULTADO.read_text(encoding="utf-8")) if RESULTADO.exists() else []
    RESULTADO.write_text(json.dumps(previo + resultado, ensure_ascii=False, indent=1),
                         encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--casos", action="store_true")
    g.add_argument("--relevar", action="store_true")
    g.add_argument("--corregir", action="store_true")
    ap.add_argument("--orden", action="append", help="sólo esta ARRE o ARME (repetible)")
    ap.add_argument("--sin-correccion", action="store_true",
                    help="con --relevar: releva los casos que NO tienen corrección posible")
    a = ap.parse_args()
    if a.casos:
        casos = armar_casos()
        for c in casos:
            for p in c["posiciones"]:
                if not p["condicion"]:
                    continue
                print(f"{c['cargado']} {c['aviso']} {c['arre']}/{c['arme']} n={c['n']} | "
                      f"{p['direccion'][:28]:28} | {p['condicion'][:16]:16} | robot {p['auto']} | "
                      f"hoy {p.get('sheet_hoy', '-')} | {p.get('problema', '')} "
                      f"corr={[(x['col'], x['op_idx'], x['de'], x['a']) for x in p['correcciones']]} "
                      f"sin_dato={p.get('sin_dato', [])}")
        print(f"casos: {len(casos)} | con corrección: "
              f"{sum(1 for c in casos if any(p['correcciones'] for p in c['posiciones']))}")
        return 0
    casos = json.loads(CASOS.read_text(encoding="utf-8"))
    if a.relevar:
        if a.sin_correccion:
            relevar(casos, todos=True,
                    destino=RELEVAMIENTO.with_name(RELEVAMIENTO.stem + "_sin_correccion.json"))
        else:
            relevar(casos)
        return 0
    relevamiento = json.loads(RELEVAMIENTO.read_text(encoding="utf-8"))
    corregir(casos, relevamiento, set(a.orden) if a.orden else None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
